"""Blocking operations for the desktop host. No QWidget access."""

import json
import subprocess
import sys
import threading
import winreg
from pathlib import Path

from .. import config, listener, speech
from ..playback import play
from .i18n import tr

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "Skydive OCR TTS"
REMOTE = ("edge", "custom", "openai")


def startup_command():
    exe = Path(sys.executable)
    args = (
        [exe]
        if getattr(sys, "frozen", False)
        else [exe.with_name("pythonw.exe"), config.ROOT / "desktop.py"]
    )
    return subprocess.list2cmdline(args)


def startup_value():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as key:
            return winreg.QueryValueEx(key, NAME)[0]
    except FileNotFoundError:
        return None


def set_startup(command):
    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_SET_VALUE
    ) as key:
        if command is None:
            try:
                winreg.DeleteValue(key, NAME)
            except FileNotFoundError:
                pass
        else:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, command)


def persist(c, path, autorun):
    previous = startup_value()
    change = bool(previous) != autorun
    if change:
        set_startup(startup_command() if autorun else None)
    try:
        config.save_config(c, path)
    except Exception:
        if change:
            set_startup(previous)
        raise


def probe(c, cancel):
    c = config.validate(c)
    if listener.check(c).get("status") != "ready":
        raise RuntimeError("本机语音服务未就绪")
    name = c["backend"]
    if name in REMOTE:
        service = config.factory_for(c)()
        try:
            play(
                service.chunks(tr("你好")),
                service.fmt,
                cancel,
                service.config.get("sample_rate", 24000),
                probe=True,
            )
        except Exception as exc:  # noqa: BLE001 - redact vendor/network messages
            raise RuntimeError(f"合成或解码失败 · {type(exc).__name__}") from None
    if cancel.is_set():
        raise RuntimeError("操作已取消")


def sample(c, cancel):
    errors = []
    queue = listener.preview(c, text=tr("你好，这是语音试听。"), on_error=errors.append)
    while queue.thread.is_alive():
        if cancel.wait(0.04):
            queue.close()
            return
    if errors:
        raise RuntimeError(errors[0])


def validate_draft(c):
    c = config.validate(c)
    # The CLI validates only the active adapter. Check dormant Edge slider
    # values too, before binding them to integer Qt controls.
    edge = c.get("edge", {})
    if edge:
        speech.Edge(edge)
        for key in ("rate", "volume", "pitch"):
            if abs(int(edge.get(key, "0").rstrip("%Hz"))) > 2**30:
                raise ValueError("Edge 参数超出可编辑范围")
    for section, key in (("openai", "extra_body"), ("custom", "body")):
        json.dumps(c.get(section, {}).get(key, {}), allow_nan=False)
    return c


def read(path):
    raw = config.read_config(path)
    try:
        return validate_draft(raw), None
    except ValueError as exc:
        # Missing environment variables should not prevent editing the key.
        if raw.get("backend") not in REMOTE:
            raise
        validated = validate_draft({**raw, "backend": "sapi"})
        validated["backend"] = raw["backend"]
        return validated, str(exc)


def initialize(path):
    c, error = read(path)
    reader = None if error else listener.Listener(c)
    return c, error, reader, bool(startup_value())


def apply(reader, draft, path, autorun, cancel, verify):
    c = validate_draft(draft)
    if verify:
        probe(c, cancel)

    def commit(value):
        if cancel.is_set():
            raise RuntimeError("操作已取消")
        persist(value, path, autorun)

    if reader and not reader.join(0):
        reader.reconfigure(c, commit)
        return reader
    candidate = listener.Listener(c)
    if not verify and listener.check(c).get("status") != "ready":
        raise RuntimeError("本机语音服务未就绪")
    commit(c)
    return candidate


class Tasks:
    """Track finite operations until all native resources are released."""

    def __init__(self, done):
        from concurrent.futures import ThreadPoolExecutor

        self.pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="desktop")
        self.done = done
        self.cancel = threading.Event()
        self.pending = set()

    def submit(self, key, fn, *args):
        if key in self.pending:
            return
        self.pending.add(key)

        def run():
            try:
                value = fn(*args)
            except Exception as exc:  # noqa: BLE001 - always notify the Qt host
                # Never include raw network/library responses or credentials.
                error = (
                    str(exc)
                    if isinstance(exc, (ValueError, RuntimeError, TypeError))
                    else type(exc).__name__
                )
                self.done.emit(key, None, error)
            else:
                self.done.emit(key, value, "")

        self.pool.submit(run)
