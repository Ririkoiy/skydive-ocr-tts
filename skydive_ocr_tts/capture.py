"""Window-only Windows Graphics Capture. Never request a monitor capture item."""

import asyncio
import logging
import time
from contextlib import ExitStack
from datetime import timedelta
from functools import cache
from threading import Event

import cv2
import numpy as np

log = logging.getLogger(__name__)


class CaptureError(RuntimeError):
    pass


def error_detail(exc):
    code = getattr(exc, "winerror", None)
    suffix = f" (0x{code & 0xFFFFFFFF:08X})" if code is not None else ""
    return f"{type(exc).__name__}: {exc}{suffix}"


async def request_borderless():
    """Ask Windows directly, including on unpackaged Win32 hosts."""
    try:
        from winrt.windows.graphics.capture import (
            GraphicsCaptureAccess,
            GraphicsCaptureAccessKind,
        )
        from winrt.windows.security.authorization.appcapabilityaccess import (
            AppCapabilityAccessStatus,
        )

        operation = GraphicsCaptureAccess.request_access_async(
            GraphicsCaptureAccessKind.BORDERLESS
        )
        status = await asyncio.wait_for(operation, timeout=20)
        reason = f"{status.name} ({int(status)})"
        if status == AppCapabilityAccessStatus.ALLOWED:
            log.info(f"WGC RequestAccessAsync(Borderless) -> {reason}")
            return True
    except (
        ImportError,
        AttributeError,
        OSError,
        RuntimeError,
        ValueError,
        TypeError,
    ) as exc:
        reason = error_detail(exc)
    log.info(
        f"WGC RequestAccessAsync(Borderless) -> {reason}，保留系统默认边框。",
    )
    return False


def start_session(session, borderless):
    session.is_cursor_capture_enabled = False
    try:
        session.min_update_interval = timedelta(milliseconds=100)
        log.info("WGC 请求最小帧间隔 100 ms，读回 %s", session.min_update_interval)
    except (AttributeError, OSError, RuntimeError, ValueError, TypeError):
        log.info("WGC 帧间隔设置不可用，保留系统默认值")
    if borderless:
        try:
            session.is_border_required = False
        except (AttributeError, OSError, RuntimeError, ValueError, TypeError) as exc:
            log.info(
                f"WGC：无边框设置失败（{error_detail(exc)}），保留系统默认边框。",
            )
        else:
            log.info("WGC：已提交 IsBorderRequired=False。")
    session.start_capture()
    if borderless:
        try:
            log.info(
                f"WGC 启动后读回 IsBorderRequired={session.is_border_required}",
            )
        except (AttributeError, OSError, RuntimeError, ValueError, TypeError) as exc:
            log.info(f"WGC：边框状态读取失败（{error_detail(exc)}）")


def overlay_rgb(bgra):
    # WGC supplies premultiplied BGRA. Unpremultiply before testing ink colours.
    # Neutral grey cannot be selected as either dark background or white ink.
    alpha = bgra[:, :, 3]
    if alpha.min() == 255:
        raise CaptureError(
            f"{bgra.shape[1]}x{bgra.shape[0]} alpha=255..255，帧完全不透明，无法确认 Overlay 透明通道"
        )
    straight = cv2.cvtColor(bgra, cv2.COLOR_mRGBA2RGBA)
    rgb = cv2.cvtColor(straight, cv2.COLOR_BGRA2RGB)
    rgb[alpha == 0] = 128
    return rgb


async def copy_surface(surface):
    from winrt.windows.graphics.imaging import BitmapAlphaMode, SoftwareBitmap

    operation = SoftwareBitmap.create_copy_from_surface_async(
        surface, BitmapAlphaMode.PREMULTIPLIED
    )
    with await asyncio.wait_for(operation, 3) as bitmap:
        pixels = np.empty((bitmap.pixel_height, bitmap.pixel_width, 4), np.uint8)
        bitmap.copy_to_buffer(pixels.reshape(-1))
        return pixels


class WindowCapture:
    def __init__(self, device, key, borderless=False):
        from winrt.windows.graphics.capture import Direct3D11CaptureFramePool
        from winrt.windows.graphics.capture.interop import create_for_window
        from winrt.windows.graphics.directx import DirectXPixelFormat

        from . import windows

        self.item = create_for_window(key[1])
        # Check ownership again after binding, before starting any capture.
        if key not in windows.overlays(windows.skydive_pids()):
            raise CaptureError("Overlay 已消失或句柄归属发生变化")
        size = self.item.size
        self.size = size.width, size.height
        self.received = False
        with ExitStack() as stack:
            closed = Event()
            self.closed = closed
            token = self.item.add_closed(lambda *_: closed.set())
            stack.callback(self.item.remove_closed, token)
            self.pool = stack.enter_context(
                Direct3D11CaptureFramePool.create_free_threaded(
                    device, DirectXPixelFormat.B8_G8_R8_A8_UINT_NORMALIZED, 2, size
                )
            )
            session = stack.enter_context(self.pool.create_capture_session(self.item))
            start_session(session, borderless)
            self.resources = stack.pop_all()

    def close(self):
        self.resources.close()

    def read(self, runner, stop=None):
        if self.closed.is_set():
            raise CaptureError("窗口捕获会话已关闭")
        deadline = time.monotonic() + 2
        frame = self.pool.try_get_next_frame()
        # WGC may publish nothing while the surface remains unchanged.
        if frame is None and self.received:
            return None
        while frame is None:
            if time.monotonic() >= deadline:
                raise CaptureError("等待窗口帧超时")
            if stop is None:
                time.sleep(0.015)
            elif stop.wait(0.015):
                return None
            frame = self.pool.try_get_next_frame()
        # Prefer the newest of the two buffered frames.
        with frame:
            newer = self.pool.try_get_next_frame()
            if newer is None:
                return self._copy(frame, runner)
        with newer:
            return self._copy(newer, runner)

    def _copy(self, frame, runner):
        size = frame.content_size
        if (size.width, size.height) != self.size:
            raise CaptureError("捕获过程中窗口尺寸发生变化")
        pixels = runner.run(copy_surface(frame.surface))
        self.received = True
        return pixels


@cache
def ensure_supported():
    # Repeated queries build up temporary ALPC ports on this Windows build.
    # Cache only success. Access decisions still belong to each listener.
    from winrt.windows.graphics.capture import GraphicsCaptureSession

    if not GraphicsCaptureSession.is_supported():
        raise CaptureError("系统不支持 Windows Graphics Capture")


class Captures:
    """Keep one pool per live (PID, HWND), and release it on resize or disconnect."""

    def __init__(self, stop=None):
        self.stop = stop
        self.active = {}
        self.stack = ExitStack()
        self.borderless = None

    def __enter__(self):
        try:
            from winrt.windows.graphics.directx.direct3d11.interop import (
                D3dDriverType,
                create_direct3d11_device,
            )

            ensure_supported()
            # On the tested hardware path, even an unstarted frame pool retained
            # a named section/mutex pair per new device. WARP avoids that path.
            self.device = self.stack.enter_context(
                create_direct3d11_device(driver_type=D3dDriverType.WARP)
            )
            log.info("WGC D3D11 device: WARP")
            self.runner = self.stack.enter_context(asyncio.Runner())
            self.stack.callback(self.sync, {})
            return self
        except (ImportError, OSError, RuntimeError, AttributeError, TypeError) as exc:
            self.stack.close()
            raise CaptureError(f"WGC 初始化失败，禁止桌面回退：{exc}") from exc

    def __exit__(self, *args):
        self.stack.close()

    def sync(self, targets):
        for key in self.active.keys() - targets.keys():
            self.active.pop(key).close()

    async def _permission(self):
        task = asyncio.create_task(request_borderless())
        try:
            while not task.done():
                if self.stop is not None and self.stop.is_set():
                    return False
                await asyncio.wait([task], timeout=0.1)
            return task.result()
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    def grab(self, key, rect):
        left, top, right, bottom = rect
        size = right - left, bottom - top
        try:
            if key in self.active and self.active[key].size != size:
                self.active.pop(key).close()
            if key not in self.active:
                if self.borderless is None:
                    self.borderless = self.runner.run(self._permission())
                if self.stop is not None and self.stop.is_set():
                    return None
                self.active[key] = WindowCapture(self.device, key, self.borderless)
            capture = self.active[key]
            if capture.size != size:
                raise CaptureError(f"窗口物理尺寸 {size} 与 WGC {capture.size} 不一致")
            pixels = capture.read(self.runner, self.stop)
            if pixels is not None and pixels.shape != (size[1], size[0], 4):
                raise CaptureError("纹理尺寸与窗口不一致")
            return pixels
        except (
            OSError,
            RuntimeError,
            ImportError,
            ValueError,
            AttributeError,
            TypeError,
        ) as exc:
            if key in self.active:
                self.active.pop(key).close()
            raise CaptureError(f"独立捕获失败：{exc}") from exc
