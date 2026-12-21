"""Thread-safe entry points shared by command-line and desktop hosts."""

import ctypes
import threading
from contextlib import ExitStack
from copy import deepcopy

from . import monitor, windows
from .config import factory_for, validate
from .speech import SpeechQueue, list_devices, notify


def make_audio(config, on_error=None, gate=None):
    name = config["backend"]
    device = config.get(name, {}).get("device")
    if (
        device
        and name in ("edge", "custom", "openai")
        and device not in list_devices(name)
    ):
        raise ValueError("找不到音频输出设备")
    return SpeechQueue(
        factory_for(config), config.get("queue_limit", 16), on_error, gate
    )


def check(config):
    c = validate(config)
    if c["backend"] in ("local", "http"):
        return factory_for(c)().health()
    make_audio(c).close(drain=True)
    return {"status": "ready"}


def preview(config, text="你好，这是语音试听。", on_error=None):
    """Standalone sample, no OCR. The returned queue exits after playback."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("试听文本不能为空")
    c = validate(config)
    if c["backend"] in ("local", "http") and check(c).get("status") != "ready":
        raise RuntimeError("本机语音服务未就绪")
    q = make_audio(c, on_error)
    q.speak(text)
    q.request_close(drain=True)
    return q


class Listener:
    def __init__(self, config=None, *, on_state=None, on_error=None):
        self._config = validate({} if config is None else config)
        self.on_state = on_state
        self.on_error = on_error
        self._lock = threading.RLock()
        self._switch = threading.RLock()
        self._thread = None
        self._audio = None
        self.stop_event = threading.Event()
        self.paused = threading.Event()
        self.pause_generation = 0
        self.stale_ocr = 0
        self.prefix_ocr = 0
        self.state = "stopped"
        self.last_error = None
        self._dropped = self._playback_failures = 0
        self.failed = False
        self.polls = self.frames = self.ocr_calls = 0

    @property
    def config(self):
        with self._lock:
            return deepcopy(self._config)

    def reading_options(self, ocr=None):
        with self._lock:
            c = self._config
            return (
                c.get("timeout", 0.65),
                c.get("dedup_seconds", 10),
                c.get("interrupt", False),
                c.get("ocr", ocr),
            )

    def snapshot(self):
        with self._lock:
            stats = (
                self._audio.stats()
                if self._audio
                else {"pending": 0, "busy": False, "dropped": 0}
            )
            stats["dropped"] += self._dropped
            stats["playback_failures"] = self._playback_failures + stats.get(
                "playback_failures", 0
            )
            return dict(
                state=self.state,
                backend=self._config["backend"],
                error=self.last_error,
                polls=self.polls,
                frames=self.frames,
                ocr_calls=self.ocr_calls,
                stale_ocr=self.stale_ocr,
                prefix_ocr=self.prefix_ocr,
                **stats,
            )

    def status(self, value):
        with self._lock:
            if self.state == value or (
                self.stop_event.is_set()
                and value not in ("stopping", "stopped", "failed")
            ):
                return
            self.state = value
        notify(self.on_state, value)

    def error(self, message):
        with self._lock:
            self.last_error = message
            if self._audio and self._audio.failed:
                self.failed = True
                self.stop_event.set()
        notify(self.on_error, message)

    def start(self, *, once=False, box=None):
        if box is not None and (
            len(box) != 4
            or not all(type(n) is int for n in box)
            or box[2] <= box[0]
            or box[3] <= box[1]
        ):
            raise ValueError("无效的识别区域")
        with self._lock:
            if self._thread and self._thread.is_alive():
                return False
            self.stop_event.clear()
            self.paused.clear()
            self.failed = False
            self.last_error = None
            self._dropped = self._playback_failures = 0
            self.polls = self.frames = self.ocr_calls = 0
            self.stale_ocr = 0
            self.prefix_ocr = 0
            self.state = "starting"
            self._thread = threading.Thread(
                target=self._run,
                args=(once, tuple(box) if box else None),
                name="skydive-listener",
            )
            self._thread.start()
            return True

    def pause(self):
        with self._lock:
            self.pause_generation += 1
            self.paused.set()
            if self._audio:
                self._audio.interrupt()

    def resume(self):
        self.paused.clear()

    def stop(self):
        with self._lock:
            if self.state in ("stopped", "failed", "stopping"):
                return
            self.stop_event.set()
            if self._audio:
                self._audio.request_close()
            self.state = "stopping"
        notify(self.on_state, "stopping")

    def join(self, timeout=None):
        thread = self._thread
        if thread and thread is not threading.current_thread():
            thread.join(timeout)
        return not thread or not thread.is_alive()

    def speak(self, text, interrupt=False):
        with self._lock:
            if (
                not self.stop_event.is_set()
                and not self.paused.is_set()
                and self._audio
            ):
                return self._audio.speak(text, interrupt)
        return {"status": "skipped"}

    def preview(self, text="你好，这是语音试听。"):
        if not isinstance(text, str) or not text.strip():
            raise ValueError("试听文本不能为空")
        with self._lock:
            if (
                not self._audio
                or self.stop_event.is_set()
                or self.state == "waiting_service"
            ):
                raise RuntimeError("监听器语音后端尚未就绪")
            return self._audio.speak(text, True)

    def switch_backend(self, backend, options=None):
        with self._switch:
            c = self.config
            c["backend"] = backend
            if options is not None:
                c["local" if backend == "http" else backend] = options
            self.reconfigure(c)

    def reconfigure(self, config, commit=None):
        """Prepare first. A failed commit leaves the running queue untouched."""
        with self._switch:
            if not self._audio or self.stop_event.is_set():
                raise RuntimeError("监听器未运行")
            c = validate(config)
            backend = c["backend"]
            old_config = self._config
            if commit and all(
                c.get(k) == old_config.get(k)
                for k in ("backend", backend, "port", "queue_limit")
            ):
                # Behavior and UI changes shouldn't interrupt ongoing speech.
                commit(c)
                with self._lock:
                    self._config = c
                return
            if backend in ("http", "local") and check(c).get("status") != "ready":
                raise RuntimeError("本机语音服务未就绪")
            gate = threading.Event()
            new = make_audio(c, self.error, gate)
            try:
                if self.stop_event.is_set():
                    raise RuntimeError("监听器未运行")
                # _switch pins the old worker through commit. Do not block
                # snapshot(), pause() or stop() on filesystem IO.
                if commit:
                    commit(c)
                with self._lock:
                    old = self._audio
                    self._dropped += old.dropped
                    self._config, self._audio = c, new
                old.close()
                with self._lock:
                    self._playback_failures += old.playback_failures
            finally:
                gate.set()
                if self._audio is not new:
                    new.close()

    def _listen(self, once, box):
        from winrt.runtime import ApartmentType, init_apartment, uninit_apartment

        with ExitStack() as resources:
            handle = windows.acquire_reader()
            if handle is None:
                self.status("already_running")
                return
            resources.callback(
                ctypes.windll.kernel32.CloseHandle, ctypes.c_void_p(handle)
            )
            init_apartment(ApartmentType.MULTI_THREADED)
            resources.callback(uninit_apartment)
            c = self._config
            q = make_audio(c, self.error)
            with self._lock:
                self._audio = q
            resources.callback(self._close_audio, once)
            if c["backend"] in ("local", "http"):
                self.status("waiting_service")
                client = factory_for(c)()
                while not self.stop_event.is_set() and self._audio is q:
                    try:
                        if client.health().get("status") == "ready":
                            break
                    except RuntimeError:
                        if once:
                            raise
                    if once:
                        raise RuntimeError("本机语音服务未就绪")
                    if self.last_error != "本机语音服务未就绪，正在重试":
                        self.error("本机语音服务未就绪，正在重试")
                    self.stop_event.wait(1)
            if not self.stop_event.is_set():
                monitor.run(
                    self,
                    box,
                    once,
                    c.get("timeout", 0.65),
                    c.get("interrupt", False),
                    control=self,
                    ocr=c.get("ocr"),
                )

    def _run(self, once, box):
        if not self.stop_event.is_set():
            notify(self.on_state, "starting")
        try:
            if not self.stop_event.is_set():
                self._listen(once, box)
        except Exception as exc:  # noqa: BLE001 - expose failures to the host
            self.failed = True
            self.error(
                str(exc)
                if isinstance(exc, (ValueError, RuntimeError, OSError))
                else type(exc).__name__
            )
        finally:
            self.status("failed" if self.failed else "stopped")

    def _close_audio(self, once):
        with self._switch:
            audio = self._audio
            if audio:
                audio.close(drain=once and not self.stop_event.is_set())
                self.failed |= audio.failed
                with self._lock:
                    self._dropped += audio.dropped
                    self._playback_failures += audio.playback_failures
                    self._audio = None
