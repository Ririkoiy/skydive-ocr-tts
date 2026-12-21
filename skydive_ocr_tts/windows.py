"""Windows process discovery, DPI-aware overlay geometry, and singleton."""

import ctypes as C
from ctypes import wintypes as W

import psutil


def windows(pids):
    u = C.WinDLL("user32", use_last_error=True)
    # Restrict enumeration in user32 instead of calling Python for every desktop window.
    find = u.FindWindowExW
    find.argtypes = [W.HWND, W.HWND, W.LPCWSTR, W.LPCWSTR]
    find.restype = W.HWND
    cls = "OpenAI.Skydive.Overlay"
    found = []
    seen = set()
    hwnd = None
    while hwnd := find(None, hwnd, cls, None):
        if hwnd in seen:
            break
        seen.add(hwnd)
        pid = W.DWORD()
        u.GetWindowThreadProcessId(W.HWND(hwnd), C.byref(pid))
        if pid.value in pids:
            found.append((pid.value, hwnd, bool(u.IsWindowVisible(W.HWND(hwnd))), cls))
    return found


def skydive_pids():
    return {
        proc.pid
        for proc in psutil.process_iter(["name"])
        if (proc.info["name"] or "").casefold() == "skydive.exe"
    }


def acquire_reader():
    kernel = C.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = C.c_void_p
    handle = kernel.CreateMutexW(None, False, "Local\\SkydiveBubbleOCR")
    if not handle:
        raise C.WinError(C.get_last_error())
    if C.get_last_error() == 183:
        kernel.CloseHandle(C.c_void_p(handle))
        return None
    return handle


def enable_dpi():
    user = C.WinDLL("user32", use_last_error=True)
    user.SetThreadDpiAwarenessContext.restype = C.c_void_p
    if not user.SetThreadDpiAwarenessContext(C.c_void_p(-4)):
        raise C.WinError(C.get_last_error())


def has_package_identity():
    # The length query returns ERROR_INSUFFICIENT_BUFFER for a packaged process.
    length = W.DWORD()
    result = C.windll.kernel32.GetCurrentPackageFullName(C.byref(length), None)
    if result == 15700:  # APPMODEL_ERROR_NO_PACKAGE
        return False
    if result != 122:
        raise C.WinError(result)
    return True


class MonitorInfo(C.Structure):
    _fields_ = [
        ("size", W.DWORD),
        ("screen", W.RECT),
        ("work", W.RECT),
        ("flags", W.DWORD),
    ]


def is_reply_canvas(user, hwnd, rect):
    # Skydive uses the same window class for its toolbar and reply surface.
    # Compare physical edges, allowing a small inset, on the HWND's own monitor.
    user.MonitorFromWindow.restype = W.HANDLE
    monitor = user.MonitorFromWindow(W.HWND(hwnd), 0)
    info = MonitorInfo(size=C.sizeof(MonitorInfo))
    if not monitor or not user.GetMonitorInfoW(W.HANDLE(monitor), C.byref(info)):
        return False
    for area in (info.screen, info.work):
        dx = max(2, (area.right - area.left) // 50)
        dy = max(2, (area.bottom - area.top) // 50)
        if (
            abs(rect.left - area.left) <= dx
            and abs(rect.right - area.right) <= dx
            and abs(rect.top - area.top) <= dy
            and abs(rect.bottom - area.bottom) <= dy
        ):
            return True
    return False


def overlays(pids, *, diagnose=False):
    user = C.WinDLL("user32", use_last_error=True)
    targets = {}
    for pid, hwnd, visible, cls in windows(pids):
        if visible and cls == "OpenAI.Skydive.Overlay":
            r = W.RECT()
            if (
                user.GetWindowRect(W.HWND(hwnd), C.byref(r))
                and r.right > r.left
                and r.bottom > r.top
            ):
                rect = (r.left, r.top, r.right, r.bottom)
                if is_reply_canvas(user, hwnd, r):
                    targets[pid, hwnd] = rect
                elif diagnose:
                    print(
                        f"跳过 HWND={hwnd} rect={rect}，非显示器或工作区大小的回复画布，未捕获。"
                    )
    return targets
