"""Adapters that produce audio. Server-side playback belongs in speech.py."""

import base64
import json
import os
import re
from urllib.parse import urlsplit

from .playback import play


def expand(value):
    def lookup(match):
        name = match[1]
        if not os.getenv(name):
            raise ValueError(f"缺少环境变量 {name}")
        return os.environ[name]

    return re.sub(r"\$\{(\w+)\}", lookup, value)


class AudioBackend:
    def __init__(self, config):
        self.config = config
        self.fmt = config.get("format", "mp3")
        if self.fmt not in ("mp3", "wav", "aac", "flac", "ogg", "opus", "pcm", "auto"):
            raise ValueError("不支持的音频格式")
        if self.fmt == "pcm" and config.get("sample_rate", 24000) <= 0:
            raise ValueError("PCM sample_rate 必须大于零")

    def speak(self, text, interrupt=False, *, cancel):
        play(
            self.chunks(text),
            self.fmt,
            cancel,
            self.config.get("sample_rate", 24000),
            self.config.get("device", ""),
        )
        return {"status": "played"}

    def stop(self):
        # Playback observes the worker's cancellation event.
        pass


class Edge(AudioBackend):
    def __init__(self, config):
        super().__init__(config)
        self.fmt = "mp3"
        self.communicate("test")

    def communicate(self, text):
        import edge_tts

        c = self.config
        return edge_tts.Communicate(
            text,
            voice=c.get("voice", "zh-CN-XiaoxiaoNeural"),
            rate=c.get("rate", "+0%"),
            volume=c.get("volume", "+0%"),
            pitch=c.get("pitch", "+0Hz"),
        )

    async def chunks(self, text):
        async for item in self.communicate(text).stream():
            if item["type"] == "audio":
                yield item["data"]


class CustomHTTP(AudioBackend):
    def __init__(self, config):
        super().__init__(config)
        self.fmt = config.get("format", "auto")
        self.url = config.get("url", "")
        parsed = urlsplit(self.url)
        if (
            parsed.scheme not in ("https", "http")
            or not parsed.hostname
            or parsed.port == 0
            or any(ch.isspace() for ch in self.url)
        ):
            raise ValueError("请配置 HTTP(S) URL")
        self.headers = {k: expand(v) for k, v in config.get("headers", {}).items()}
        self.method = config.get("method", "POST").upper()
        if not re.fullmatch(r"[A-Z][A-Z0-9_-]*", self.method):
            raise ValueError("无效的 custom.method")
        self.response = config.get("response", "binary")
        if self.response not in ("binary", "base64", "hex"):
            raise ValueError("无效的 response")
        self.template = config.get("body", {"text": "{text}"})

    def body(self, text):
        def render(value):
            if isinstance(value, dict):
                return {k: render(v) for k, v in value.items()}
            if isinstance(value, list):
                return [render(v) for v in value]
            if isinstance(value, str):
                return value.replace("{text}", text)
            return value

        return render(self.template)

    def decode(self, data):
        field = self.config.get("field", "audio")
        if field:
            data = json.loads(data)
            for key in field.split("."):
                data = data[int(key)] if isinstance(data, list) else data[key]
        if isinstance(data, bytes):
            data = data.decode("ascii")
        if self.response == "hex":
            return bytes.fromhex(data)
        return base64.b64decode(data.split(",")[-1].strip(), validate=True)

    async def chunks(self, text):
        import aiohttp

        body = self.body(text)
        if self.method == "GET":
            args = {"params": body}
        elif isinstance(body, str):
            args = {"data": body.encode()}
        else:
            args = {"json": body}
        timeout = aiohttp.ClientTimeout(total=self.config.get("timeout", 60))
        async with (
            aiohttp.ClientSession(timeout=timeout) as session,
            session.request(
                self.method,
                self.url,
                headers=self.headers,
                allow_redirects=False,
                **args,
            ) as response,
        ):
            if not 200 <= response.status < 300:
                raise RuntimeError(f"TTS HTTP {response.status}")
            if self.response == "binary":
                async for chunk in response.content.iter_chunked(4096):
                    yield chunk
            else:
                yield self.decode(await response.read())


class OpenAI(CustomHTTP):
    def __init__(self, config):
        base = config.get("base_url", "https://api.openai.com/v1").rstrip("/")
        key = expand(config.get("api_key", "${OPENAI_API_KEY}"))
        super().__init__(
            {
                "url": base + "/audio/speech",
                "format": config.get("format", "mp3"),
                "sample_rate": config.get("sample_rate", 24000),
            }
        )
        if key:
            self.headers["Authorization"] = "Bearer " + key
        self.config = config

    def body(self, text):
        c = self.config
        return {
            **c.get("extra_body", {}),
            "input": text,
            "model": c.get("model", "tts-1"),
            "voice": c.get("voice", "alloy"),
            "response_format": self.fmt,
        }
