"""Track screen positions separately from committed speech offsets."""

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from os.path import commonprefix

import cv2
import numpy as np

# Match URLs before punctuation so query strings and path parameters stay intact.
BOUNDARY = re.compile(
    r"(?P<url>(?:https?://|www\.|(?<![\w-])[\w-]+(?:\.[\w-]+)+[/?])"
    r"""[^\s<>"“”，。！？；…]*[^\s<>"“”，。！？；….!?;])"""
    r"""|[。！？!?；;….]+[”’」』"']*""",
    re.IGNORECASE,
)
ABBREVIATION = re.compile(
    r"(?<![a-z])(?:mr|mrs|ms|dr|prof|sr|jr|st|vs|etc|fig|no|inc|ltd|approx|"
    r"dept|e\.g|i\.e|(?:[a-z]\.)+[a-z])\.$",
    re.IGNORECASE | re.ASCII,
)


def sentence_ends(text):
    for match in BOUNDARY.finditer(text):
        if match.lastgroup == "url":
            continue
        i, end = match.span()
        if match[0] == ".":
            left, right = text[max(0, i - 1) : i], text[end : end + 1]
            if (
                right
                and (right.isalnum() or right == "_")
                and (not left or left.isalnum() or left.isspace() or left in "_-/\\(")
            ):
                continue
            if ABBREVIATION.search(text[max(0, end - 20) : end]):
                continue
        yield end


def compact(text):
    return "".join(text.split())


def prefix_end(spoken, text):
    """Map the committed cursor across OCR insertions, deletions and line wraps."""
    if not spoken:
        return 0
    if text.startswith(spoken):
        return len(spoken)
    if spoken.startswith(text):
        return None  # Temporary truncation. Keep the longer cursor.
    # Compare the changed sentence without borrowing a tolerance budget
    # from earlier, unchanged sentences.
    common = commonprefix((spoken, text))
    boundary = max(common.rfind(ch) for ch in "。！？!?；;…") + 1
    return boundary + align_suffix(spoken[boundary:], text[boundary:])


def align_suffix(spoken, text):
    n = len(spoken)
    # An earlier short answer may also change before a long unchanged tail.
    first = re.search(r"[。！？!?；;…]", spoken[:4])
    if first and not text.startswith(spoken[: first.start()]):
        return 0
    if n < 8:
        # A dropped terminator alone does not invalidate a word-for-word prefix.
        if spoken[-1] in "。！？!?；;…." and text.startswith(spoken[:-1]):
            return n - 1
        # Only tolerate a short OCR substitution with an aligned terminator
        # and additional text confirming that the bubble is still growing.
        if (
            n < 5
            or len(text) <= n
            or spoken[-1] not in "。！？!?；;…."
            or text[n - 1] != spoken[-1]
        ):
            return 0
        return n if sum(a != b for a, b in zip(spoken, text)) == 1 else 0
    tolerance = min(6, max(1, n // 10))
    matcher = SequenceMatcher(None, spoken, text[: n + tolerance], autojunk=False)
    blocks = matcher.get_matching_blocks()[:-1]
    if sum(b.size for b in blocks) < n - tolerance:
        return 0
    last = blocks[-1]
    end = last.b + last.size
    # Do not consume a new word if the OCR dropped a sentence terminator.
    for ch in spoken[last.a + last.size :]:
        if end >= len(text) or (not ch.isalnum() and text[end].isalnum()):
            break
        end += 1
    return min(len(text), end) if abs(end - n) <= tolerance else 0


def distance(a, b):
    # Bubbles can grow from either edge or stay centred.
    x, y, w, h = a
    u, v, s, t = b
    dx = min(abs(x - u + k * (w - s)) for k in (0, 0.5, 1))
    dy = min(abs(y - v + k * (h - t)) for k in (0, 0.5, 1))
    if (
        dx > 24
        or dy > 20
        or min(x + w, u + s) <= max(x, u)
        or min(y + h, v + t) <= max(y, v)
    ):
        return float("inf")
    return dx + dy + 0.01 * (abs(w - s) + abs(h - t))


@dataclass
class Bubble:
    ink: np.ndarray
    changed: float
    scanned: bool = False
    spoken: str = ""
    text: str = ""
    since: float = 0
    partial: bool = False
    occurrences: dict[str, list[int]] = field(default_factory=dict)

    def observe(self, ink, now):
        if ink.shape != self.ink.shape or (
            ink is not self.ink and cv2.countNonZero(cv2.absdiff(ink, self.ink)) > 5
        ):
            self.ink, self.changed, self.scanned = ink, now, False
            self.partial = False

    def accept_prefix(self, previous, text):
        # Accept only punctuated text backed by unchanged pixels. The new
        # frame may extend the last row to the right or add rows below it.
        if next(sentence_ends(text), None) is None:
            return False
        old_rows = np.flatnonzero(previous.any(axis=1))
        if not len(old_rows):
            return False
        bottom = old_rows[-1] + 1
        if self.ink.shape[0] < bottom or previous.shape[1] != self.ink.shape[1]:
            return False
        gaps = np.flatnonzero(np.diff(old_rows) > 3)
        top = old_rows[gaps[-1]] + 4 if gaps.size else 0
        if not np.array_equal(previous[:top], self.ink[:top]):
            return False
        right = np.flatnonzero(previous[top:bottom].any(axis=0))[-1] + 1
        if not np.array_equal(
            previous[top:bottom, :right], self.ink[top:bottom, :right]
        ):
            return False
        if self.ink[bottom : bottom + 3, :right].any():
            return False
        if not (self.ink[top:bottom, right:].any() or self.ink[bottom + 3 :].any()):
            return False
        self.text = text.strip()
        self.partial = True
        return True

    def accept(self, text):
        msg = text.strip()
        if self.partial or compact(msg) != compact(self.text):
            self.since = self.changed
        self.scanned = True
        self.partial = False
        self.text = msg

    def messages(self, now, timeout):
        if not (self.scanned or self.partial) or not self.text:
            return
        token = compact(self.text)
        start = prefix_end(self.spoken, token)
        if start is None:
            return
        if start < len(self.spoken) and self.spoken.startswith(token[:start]):
            # An edit rewound the cursor. Reuse the original occurrence numbers
            # for any unchanged sentences after the edit.
            self.spoken = token[:start]
            for word, ends in list(self.occurrences.items()):
                while ends and ends[-1] > start:
                    ends.pop()
                if not ends:
                    del self.occurrences[word]
        offsets = [i + 1 for i, ch in enumerate(self.text) if not ch.isspace()]
        tail = self.text[offsets[start - 1] if start else 0 :]
        cut = 0
        for end in sentence_ends(tail):
            part = tail[cut:end].strip()
            cut = end
            start += len(compact(part))
            self.spoken = token[:start]
            if any(c.isalnum() for c in part):
                yield part
        if self.scanned and now - self.since >= timeout:
            self.spoken = token
            part = tail[cut:].strip()
            if any(c.isalnum() for c in part):
                yield part


class Tracker:
    def __init__(self, timeout=0.65, dedup_seconds=10):
        self.timeout = timeout
        self.dedup_seconds = dedup_seconds
        self.items = {}
        self.recent = {}

    def update(self, candidates, now, read):
        self.observe(candidates, now)
        for state in self.items.values():
            if not state.scanned:
                state.accept(read(state.ink))
        return self.flush(now)

    def observe(self, candidates, now):
        current = {}
        candidates = list(candidates)
        # Reserve exact matches before assigning resized neighbours.
        free = self.items.keys() - {box for box, _ in candidates}
        for box, ink in candidates:
            state = self.items.get(box)
            if state is None:
                key = min(free, key=lambda k: distance(k, box), default=None)
                if key is not None and distance(key, box) < float("inf"):
                    free.remove(key)
                    state = self.items[key]
                else:
                    state = Bubble(ink, now)
            current[box] = state
            state.observe(ink, now)
        self.items = current

    def flush(self, now):
        messages = []
        for box, state in self.items.items():
            for msg in state.messages(now, self.timeout):
                token = compact(msg)
                # A new occurrence in the same reply is intentional. A rebuilt
                # tracker seeing the same occurrences should stay silent.
                ends = state.occurrences.setdefault(token, [])
                ends.append(len(state.spoken))
                key = (token, len(ends))
                if (
                    not self.dedup_seconds
                    or now - self.recent.get(key, -float("inf")) > self.dedup_seconds
                ):
                    messages.append((box, msg))
                    self.recent[key] = now
        for key, stamp in list(self.recent.items()):
            if now - stamp > self.dedup_seconds:
                del self.recent[key]
        return messages
