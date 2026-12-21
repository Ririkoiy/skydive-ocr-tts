"""Bubble detection and stable-frame deduplication."""

import os

import cv2
import numpy as np

from .incremental import Tracker

__all__ = ["Reader", "Tracker", "bubbles"]


def bubbles(frame):
    dark = cv2.inRange(frame, (0, 0, 0), (14, 14, 14))
    white = cv2.inRange(frame, (166, 166, 166), (255, 255, 255))
    contours, _ = cv2.findContours(dark, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if w < 48 or h < 28 or w > 1700 or h > 820:
            continue
        if x == 0 or y == 0 or x + w >= frame.shape[1] or y + h >= frame.shape[0]:
            continue
        if cv2.contourArea(contour) < 0.70 * w * h:
            continue
        patch = dark[y : y + h, x : x + w]
        if cv2.countNonZero(patch) < 0.51 * w * h:
            continue
        # Overlay corner radii do not grow as lines are appended.
        k = min(10, max(3, min(w, h) // 14))
        if (
            sum(
                c.mean() < 125
                for c in (
                    patch[:k, :k],
                    patch[:k, -k:],
                    patch[-k:, :k],
                    patch[-k:, -k:],
                )
            )
            < 3
        ):
            continue
        ink = white[y : y + h, x : x + w].copy()
        mask = np.zeros_like(ink)
        cv2.drawContours(mask, [contour - (x, y)], -1, 255, -1)
        ink[mask == 0] = 0
        if 0.004 < cv2.countNonZero(ink) / (w * h) < 0.42:
            yield (x, y, w, h), ink


class Reader:
    def __init__(self, intra_op_num_threads=2, inter_op_num_threads=1):
        from rapidocr_onnxruntime import RapidOCR

        self.engine = RapidOCR(
            intra_op_num_threads=min(intra_op_num_threads, os.cpu_count() or 1),
            inter_op_num_threads=inter_op_num_threads,
        )
        self._lines = {}

    def __call__(self, ink):
        rows = np.flatnonzero(ink.any(axis=1))
        if not len(rows):
            return ""
        bands = np.split(rows, np.flatnonzero(np.diff(rows) > 3) + 1)
        if len(bands) == 1:
            return self._line(ink) or self.full_page(ink)
        if not all(10 <= band[-1] - band[0] + 1 <= 64 for band in bands):
            return self.full_page(ink)
        result = []
        for band in bands:
            strip = ink[band[0] : band[-1] + 1]
            x, _, w, _ = cv2.boundingRect(strip)
            line = strip[:, x : x + w]
            # Only keep exact masks of completed rows in this listener.
            key = (line.shape, np.packbits(line).tobytes())
            text = self._lines.get(key)
            if not text:
                text = self._line(line)
                if not text:
                    return self.full_page(ink)
                if len(result) < len(bands) - 1:
                    if len(self._lines) >= 48:
                        self._lines.pop(next(iter(self._lines)))
                    self._lines[key] = text
            result.append(text)
        return "\n".join(result)

    def _line(self, ink):
        x, y, w, h = cv2.boundingRect(ink)
        line = ink[y : y + h, x : x + w]
        if 10 <= h <= 64 and 0.75 * h <= w <= 40 * h and np.all(line.any(axis=1)):
            pad = max(2, round(h * 0.16))
            crop = cv2.copyMakeBorder(
                255 - line, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=255
            )
            words, _ = self.engine.text_rec(cv2.cvtColor(crop, cv2.COLOR_GRAY2BGR))
            threshold = 0.98 if w < 2 * h else 0.90
            if (
                words
                and words[0][1] >= threshold
                and any(c.isalnum() for c in words[0][0])
            ):
                return words[0][0]
        return None

    def full_page(self, ink):
        if ink.shape[0] < 190:
            ink = cv2.resize(ink, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        page = cv2.copyMakeBorder(
            255 - ink, 16, 16, 16, 16, cv2.BORDER_CONSTANT, value=255
        )
        lines, _ = self.engine(cv2.cvtColor(page, cv2.COLOR_GRAY2BGR))
        return "\n".join(line[1] for line in (lines or []))
