"""Speech queue and adapters with their own playback."""

import asyncio
import json
import logging
import threading
from collections import deque
from concurrent.futures import Future
from contextlib import contextmanager
from http.client import HTTPConnection, HTTPException
from typing import Protocol

from .providers import CustomHTTP, Edge, OpenAI


class LocalSpeech:
    def __init__(self, port=19881):
        self.port = port

    def _call(self, path, payload=None):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            body = None if payload is None else json.dumps(payload).encode()
            conn.request(
                "GET" if body is None else "POST",
                path,
                body,
                {"Content-Type": "application/json"},
            )
            response = conn.getresponse()
            data = json.loads(response.read())
            if response.status >= 400 or not isinstance(data, dict):
                raise RuntimeError(f"Local TTS HTTP {response.status}")
            return data
        except (OSError, HTTPException, ValueError) as exc:
            raise RuntimeError(f"Cannot reach local TTS on port {self.port}") from exc
        finally:
            conn.close()

    def health(self):
        return self._call("/health")

    def speak(self, text, interrupt=False, *, cancel=None):
        return self._call("/speak", {"text": text, "interrupt": interrupt})

    def stop(self):
        return self._call("/stop", {})


class SystemSpeech:
    def __init__(self, config):
        from comtypes.client import CreateObject

        self.voice = CreateObject("SAPI.SpVoice", dynamic=True)
        name = config.get("voice", "").casefold()
        if name:
            voices = self.voice.GetVoices()
            for index in range(voices.Count):
                token = voices.Item(index)
                if name in token.GetDescription().casefold():
                    self.voice.Voice = token
                    break
            else:
                raise ValueError("未找到配置的 SAPI 音色")
        if device := config.get("device"):
            outputs = self.voice.GetAudioOutputs()
            for index in range(outputs.Count):
                token = outputs.Item(index)
                if token.GetDescription() == device:
                    self.voice.AudioOutput = token
                    break
            else:
                raise ValueError("未找到 SAPI 输出设备")
        rate, volume = config.get("rate", 0), config.get("volume", 100)
        if not -10 <= rate <= 10 or not 0 <= volume <= 100:
            raise ValueError("SAPI rate 或 volume 超出范围")
        self.voice.Rate, self.voice.Volume = rate, volume

    def speak(self, text, interrupt=False, *, cancel):
        self.voice.Speak(text, 17 | (2 if interrupt else 0))
        while not self.voice.WaitUntilDone(50):
            if cancel.is_set():
                self.stop()
                break
        return {"status": "spoken"}

    def stop(self):
        self.voice.Speak("", 3)


class Console:
    def speak(self, text, interrupt=False, *, cancel=None):
        print(text, flush=True)
        return {"status": "printed"}

    def stop(self):
        pass


class Backend(Protocol):
    def speak(
        self, text: str, interrupt: bool = False, *, cancel: threading.Event
    ) -> dict: ...
    def stop(self): ...


BACKENDS = {
    "sapi": SystemSpeech,
    "edge": Edge,
    "openai": OpenAI,
    "custom": CustomHTTP,
    "console": lambda _: Console(),
    "local": lambda c: LocalSpeech(c.get("port", 19881)),
}
BACKENDS["http"] = BACKENDS["local"]


@contextmanager
def com_apartment():
    import comtypes

    comtypes.CoInitialize()
    try:
        yield
    finally:
        comtypes.CoUninitialize()


def sapi_names(voices):
    from comtypes.client import CreateObject

    voice = CreateObject("SAPI.SpVoice", dynamic=True)
    tokens = voice.GetVoices() if voices else voice.GetAudioOutputs()
    return [tokens.Item(i).GetDescription() for i in range(tokens.Count)]


def list_voices(backend):
    """Blocking discovery. No universal list exists for arbitrary HTTP services."""
    if backend == "sapi":
        with com_apartment():
            return sapi_names(True)
    if backend == "edge":
        import edge_tts

        async def fetch():
            return await asyncio.wait_for(edge_tts.list_voices(), 20)

        return sorted(v["ShortName"] for v in asyncio.run(fetch()))
    return []


def list_devices(backend):
    if backend == "sapi":
        with com_apartment():
            return sapi_names(False)
    if backend in ("edge", "custom", "openai"):
        from .playback import audio_devices

        return list(audio_devices())
    return []


def notify(callback, value):
    if callback:
        try:
            callback(value)
        except Exception:  # noqa: BLE001 - an observer must not terminate the worker
            logging.getLogger(__name__).warning("回调执行失败")


class SpeechQueue:
    """Single COM owner, bounded FIFO. Never wait for audio on the OCR thread."""

    def __init__(self, factory, limit=16, on_error=None, gate=None):
        self.gate = gate
        self.stop_pending = False
        if type(limit) is not int or limit < 1:
            raise ValueError("队列长度必须为正整数")
        self.pending = deque(maxlen=limit)
        self.dropped = 0
        self.busy = False
        self.on_error = on_error
        self.condition = threading.Condition()
        self.cancel = threading.Event()
        self.closing = False
        self.failed = False  # Only a worker failure makes this queue unusable.
        self.playback_failures = 0
        self.ready = Future()
        self.thread = threading.Thread(
            target=self._run, args=(factory,), name="skydive-speech", daemon=True
        )
        self.thread.start()
        self.ready.result()

    def stats(self):
        with self.condition:
            return {
                "pending": len(self.pending),
                "busy": self.busy,
                "dropped": self.dropped,
                "playback_failures": self.playback_failures,
            }

    def speak(self, text, interrupt=False):
        with self.condition:
            if self.closing:
                raise RuntimeError("语音队列已关闭")
            if interrupt:
                self.cancel.set()
                self.pending.clear()
            full = len(self.pending) == self.pending.maxlen
            if full:
                self.dropped += 1
            self.pending.append((text, interrupt))
            self.condition.notify()
        if full:
            notify(self.on_error, "语音队列已满，已丢弃最早等待的一条")
        return {"status": "queued"}

    def interrupt(self):
        with self.condition:
            self.cancel.set()
            self.pending.clear()
            self.stop_pending = True
            self.condition.notify()

    def request_close(self, drain=False):
        with self.condition:
            self.closing = True
            if not drain:
                self.cancel.set()
                self.pending.clear()
            self.condition.notify()

    def close(self, drain=False):
        self.request_close(drain)
        if threading.current_thread() is not self.thread:
            self.thread.join()

    def _run(self, factory):
        try:
            with com_apartment():
                self._serve(factory)
        except Exception as exc:  # noqa: BLE001 - propagate factory failures to the caller
            if not self.ready.done():
                self.ready.set_exception(exc)
            else:
                with self.condition:
                    self.failed = self.closing = True
                    self.pending.clear()
                notify(self.on_error, f"语音线程异常：{type(exc).__name__}")

    def _serve(self, factory):
        output: Backend = factory()
        self.ready.set_result(None)
        if self.gate is not None:
            self.gate.wait()
        used = False
        while True:
            with self.condition:
                self.condition.wait_for(
                    lambda: self.pending or self.closing or self.stop_pending
                )
                stop = self.stop_pending
                self.stop_pending = False
                if not stop:
                    if not self.pending:
                        break
                    text, interrupt = self.pending.popleft()
                    self.cancel = cancel = threading.Event()
                    self.busy = True
            if stop:
                if used:
                    self._stop(output)
                    used = False
                continue
            try:
                used = True
                output.speak(text, interrupt, cancel=cancel)
            except Exception as exc:  # noqa: BLE001 - isolate vendor errors without leaking secrets
                if not cancel.is_set():
                    with self.condition:
                        self.playback_failures += 1
                    notify(self.on_error, f"朗读失败：{type(exc).__name__}")
            finally:
                with self.condition:
                    self.busy = False
                del text
        if used and self.cancel.is_set():
            self._stop(output)

    def _stop(self, output):
        try:
            output.stop()
        except Exception as exc:  # noqa: BLE001 - release worker even if external stop fails
            notify(self.on_error, f"停止朗读失败：{type(exc).__name__}")
