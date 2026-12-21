"""Track screen positions separately from committed speech offsets."""

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

import cv2
import numpy as np

END = re.compile(r"""(?:[。！？!?；;…]+|(?<!\d)\.+|\.(?!\d))[。！？!?….”’」』"']*""")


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
    n = len(spoken)
    if n < 3:
        return 0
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

    def observe(self, ink, now):
        if ink.shape != self.ink.shape or (
            ink is not self.ink and cv2.countNonZero(cv2.absdiff(ink, self.ink)) > 5
        ):
            self.ink, self.changed, self.scanned = ink, now, False
            self.partial = False

    def accept_prefix(self, previous, text):
        # Accept only punctuated text backed by unchanged pixels. The new
        # frame may extend the last row to the right or add rows below it.
        if not END.search(text):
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
        if start == 0:
            self.spoken = ""
        offsets = [i + 1 for i, ch in enumerate(self.text) if not ch.isspace()]
        tail = self.text[offsets[start - 1] if start else 0 :]
        cut = 0
        for match in END.finditer(tail):
            part = tail[cut : match.end()].strip()
            cut = match.end()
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
    def __init__(self, timeout=0.65):
        self.timeout = timeout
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
                if now - self.recent.get(token, -100) > 10:
                    messages.append((box, msg))
                    self.recent[token] = now
        for token, stamp in list(self.recent.items()):
            if now - stamp >= 12:
                del self.recent[token]
        return messages
