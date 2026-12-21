"""Monitor Skydive overlays. Never persist captured frames."""

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import wait as wait_for
from contextlib import ExitStack

import cv2
import numpy as np

from . import windows
from .capture import CaptureError, Captures, overlay_rgb
from .vision import Reader, Tracker, bubbles


def in_overlay(pair, areas, left, top):
    (x, y, w, h), ink = pair
    if not any(
        l <= left + x and t <= top + y and left + x + w <= r and top + y + h <= b
        for l, t, r, b in areas
    ):
        return False
    ys, xs = np.nonzero(ink)
    return (
        len(xs) > 0
        and min(xs.min(), w - 1 - xs.max()) >= 4
        and min(ys.min(), h - 1 - ys.max()) >= 3
    )


def candidates_for(pixels, rect, box):
    left, top, right, bottom = rect
    if pixels.shape != (bottom - top, right - left, 4):
        raise CaptureError("帧尺寸与窗口不一致")
    # Ignore empty margins before allocating full RGB, mask and contour buffers.
    x, y, w, h = cv2.boundingRect(cv2.extractChannel(pixels, 3))
    if not w:
        return []
    x0, y0 = max(0, x - 2), max(0, y - 2)
    rgb = overlay_rgb(pixels[y0 : y + h + 2, x0 : x + w + 2])
    result = []
    for (u, v, width, height), ink in bubbles(rgb):
        pair = ((x0 + u, y0 + v, width, height), ink)
        if in_overlay(pair, [box or rect], left, top):
            result.append(pair)
    return sorted(result, key=lambda pair: pair[0][1])


def describe(key, rect, pixels, candidates):
    alpha = pixels[:, :, 3]
    print(
        f"WGC PID={key[0]} HWND={key[1]} rect={rect} "
        f"size={pixels.shape[1]}x{pixels.shape[0]} "
        f"alpha={alpha.min()}..{alpha.max()} 透明={np.mean(alpha == 0):.3%} "
        f"候选={len(candidates)} 局部坐标={[r for r, _ in candidates]}",
        flush=True,
    )


class Inference:
    """Only the capture thread mutates trackers. The worker sees one ink mask."""

    def __init__(self, executor, read, control):
        self.executor = executor
        self.read = read
        self.control = control
        self.future = None
        self.active = None
        self.pending = {}

    def pump(self, trackers):
        live = {id(b): b for t in trackers.values() for b in t.items.values()}
        if self.future is not None and self.future.done():
            state, ink = self.active
            text = self.future.result()
            self.future = self.active = None
            if id(state) in live and state.ink is ink:
                state.accept(text)
            else:
                verified = id(state) in live and state.accept_prefix(ink, text)
                if self.control:
                    if verified:
                        self.control.prefix_ocr += 1
                    else:
                        self.control.stale_ocr += 1

        # Preserve turn order between bubbles, never enqueue frame copies.
        for key in self.pending.keys() - live.keys():
            del self.pending[key]
        for key, state in live.items():
            if not state.scanned and not (
                self.active and self.active[0] is state and self.active[1] is state.ink
            ):
                self.pending[key] = state
        if self.future is None and self.pending:
            state = self.pending.pop(next(iter(self.pending)))
            self.active = state, state.ink
            self.future = self.executor.submit(self.read, state.ink)


def run(
    output=None,
    box=None,
    once=False,
    timeout=0.65,
    interrupt=False,
    diagnose=False,
    *,
    control=None,
    ocr=None,
):
    windows.enable_dpi()
    if diagnose:
        try:
            print(
                f"Windows 包身份={windows.has_package_identity()}（仅供诊断）",
                flush=True,
            )
        except (AttributeError, OSError) as exc:
            print(f"无法查询包身份，继续请求 WGC 授权：{exc}", flush=True)
    once = once or diagnose
    worker = threading.local()

    def read(ink):
        options = ocr or {}
        if getattr(worker, "options", None) != options:
            worker.reader = Reader(**options)
            worker.options = options
        if control:
            control.ocr_calls += 1
        return worker.reader(ink)

    stop = control.stop_event if control else None
    wait = stop.wait if stop else time.sleep
    status = control.status if control else lambda value: None
    error = control.error if control else print
    log = logging.getLogger(__name__)
    previous = None
    trackers = {}
    recent = {}
    errors = {}
    waiting = False
    retry = {}
    next_discovery = 0
    captures = None
    generation = control.pause_generation if control else 0

    def interrupted():
        return control and (
            stop.is_set()
            or control.paused.is_set()
            or generation != control.pause_generation
        )

    def speak(messages):
        nonlocal first
        if messages and not interrupted():
            current = windows.overlays(windows.skydive_pids())
            for key, rect, text in messages:
                if current.get(key) == rect and not interrupted():
                    output.speak(text, interrupt=interrupt and first)
                    first = False
                    log.info("OCR %d chars -> queued", len(text))

    with ExitStack() as resources:
        executor = resources.enter_context(
            ThreadPoolExecutor(max_workers=1, thread_name_prefix="skydive-ocr")
        )
        inference = Inference(executor, read, control)
        active_until = 0
        while not stop or not stop.is_set():
            if control:
                timeout, dedup, interrupt, ocr = control.reading_options(ocr)
                for tracker in trackers.values():
                    tracker.timeout, tracker.dedup_seconds = timeout, dedup
            else:
                dedup = 10
            if interrupted():
                generation = control.pause_generation
                if captures is not None:
                    captures.sync({})
                trackers.clear()
                inference.pump(trackers)
                errors.clear()
                retry.clear()
                next_discovery = 0
                if control.paused.is_set():
                    status("paused")
                    wait(0.1)
                continue
            if control and previous and time.monotonic() < next_discovery:
                pids = previous
            else:
                pids = windows.skydive_pids()
                if control:
                    next_discovery = time.monotonic() + 1
            if pids != previous:
                if captures is not None:
                    captures.sync({})
                errors.clear()
                retry.clear()
                trackers.clear()
                recent.clear()
                previous = pids
                if pids:
                    log.info("已连接 Skydive.exe，PID %s", sorted(pids))
                elif once:
                    raise CaptureError("未找到 Skydive.exe")
                else:
                    log.info("等待 Skydive.exe 启动，已暂停识别。")
            targets = windows.overlays(pids, diagnose=diagnose) if pids else {}
            if box:
                targets = {
                    key: r
                    for key, r in targets.items()
                    if r[0] < box[2]
                    and r[1] < box[3]
                    and r[2] > box[0]
                    and r[3] > box[1]
                }
            if targets and captures is None:
                captures = resources.enter_context(Captures(stop))
            if captures is not None:
                captures.sync(targets)
            for key in (trackers.keys() | errors.keys()) - targets.keys():
                trackers.pop(key, None)
                errors.pop(key, None)
                retry.pop(key, None)
            if not targets:
                inference.pump(trackers)
                if once:
                    raise CaptureError(
                        "识别范围内没有可见的 Skydive 回复画布，请在气泡显示时重试"
                    )
                if pids and not waiting:
                    log.info("等待可见的 Skydive 回复画布，未捕获桌面。")
                waiting = bool(pids)
                status("waiting_overlay" if pids else "waiting_process")
                wait(0.35 if pids else 1)
                continue
            waiting = False
            poll_start = time.monotonic()
            first = True
            messages = []
            for key, rect in targets.items():
                if key in retry and time.monotonic() < retry[key][0]:
                    continue
                try:
                    pixels = captures.grab(key, rect)
                    if control:
                        control.polls += 1
                        control.frames += int(pixels is not None)
                        if stop.is_set():
                            return
                    if pixels is None:
                        if once:
                            raise CaptureError("未收到窗口首帧")
                        if key not in trackers:
                            continue
                        # No new frame. Advance only pending sentence timers.
                        candidates = [
                            (r, state.ink)
                            for r, state in trackers[key].items.items()
                            if not box or in_overlay((r, state.ink), [box], *rect[:2])
                        ]
                    else:
                        active_until = poll_start + 0.6
                        try:
                            candidates = candidates_for(pixels, rect, box)
                            if diagnose:
                                describe(key, rect, pixels, candidates)
                        finally:
                            del pixels
                except CaptureError as exc:
                    trackers.pop(key, None)
                    if errors.get(key) != str(exc):
                        error(
                            f"WGC PID={key[0]} HWND={key[1]}：{exc}。跳过该窗口，禁止桌面回退。"
                        )
                    errors[key] = str(exc)
                    delay = min(10, retry.get(key, (0, 0.5))[1] * 2)
                    retry[key] = (time.monotonic() + delay, delay)
                    continue
                retry.pop(key, None)
                if errors.pop(key, None):
                    log.info("WGC HWND=%s 已恢复", key[1])
                if diagnose:
                    continue
                if once:
                    parts = [(r, read(ink)) for r, ink in candidates]
                    messages.extend((key, rect, text) for _, text in parts if text)
                else:
                    if key not in trackers:
                        trackers[key] = Tracker(timeout, dedup)
                        trackers[key].recent = recent
                    trackers[key].observe(candidates, time.monotonic())
            status("degraded" if errors else "running")
            if once and errors:
                raise CaptureError("部分窗口独立捕获失败，未朗读")
            if once:
                speak(messages)
                return
            deadline = poll_start + (0.12 if poll_start < active_until else 0.35)
            while not interrupted():
                inference.pump(trackers)
                now = time.monotonic()
                speak(
                    [
                        (key, targets[key], text)
                        for key, tracker in trackers.items()
                        for _, text in tracker.flush(now)
                    ]
                )
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                if inference.future is None:
                    wait(remaining)
                    break
                if not wait_for([inference.future], timeout=remaining).done:
                    break
