"""Validate plain TOML mappings without resolving secrets into persisted data."""

import math
import os
import sys
import tempfile
import tomllib
from copy import deepcopy
from pathlib import Path

import tomli_w

from .speech import BACKENDS

ROOT = (
    Path(sys.executable).parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parents[1]
)
DEFAULT_PATH = ROOT / "config.local.toml"


def validate(config):
    if not isinstance(config, dict):
        raise TypeError("配置必须为 TOML 表")
    c = deepcopy(config)
    backend = c.setdefault("backend", "sapi")
    if not isinstance(backend, str) or backend not in BACKENDS:
        raise ValueError("未知 backend")
    for key in ("sapi", "edge", "openai", "custom", "local", "ocr", "gui"):
        if not isinstance(c.get(key, {}), dict):
            raise TypeError(f"{key} 必须为 TOML 表")

    def number(name, value, low, high, integer=True):
        valid = type(value) is int or (
            not integer and type(value) is float and math.isfinite(value)
        )
        if not valid or not low <= value <= high:
            raise ValueError(
                f"{name} 需要在 {low} 到 {high} 范围内"
                + ("且为整数" if integer else "")
            )

    number("timeout", c.get("timeout", 0.65), 0, float("inf"), False)
    number("dedup_seconds", c.get("dedup_seconds", 10), 0, 600, False)
    if type(c.get("gui", {}).get("start_hidden", False)) is not bool:
        raise ValueError("gui.start_hidden 必须为布尔值")
    number("queue_limit", c.get("queue_limit", 16), 1, 1000)
    for key, value in c.get("ocr", {}).items():
        if key not in ("intra_op_num_threads", "inter_op_num_threads"):
            raise ValueError(f"未知 OCR 参数 {key}")
        number(f"ocr.{key}", value, 1, os.cpu_count() or 1)
    number("port", c.get("local", {}).get("port", c.get("port", 19881)), 1, 65535)
    if type(c.get("interrupt", False)) is not bool:
        raise ValueError("interrupt 必须为布尔值")
    sapi = c.get("sapi", {})
    number("sapi.rate", sapi.get("rate", 0), -10, 10)
    number("sapi.volume", sapi.get("volume", 100), 0, 100)
    for key in ("sapi", "edge", "openai", "custom"):
        section = c.get(key, {})
        for field in (
            "voice",
            "device",
            "model",
            "api_key",
            "base_url",
            "url",
            "method",
            "response",
            "field",
            "format",
        ):
            if field in section and not isinstance(section[field], str):
                raise ValueError(f"{key}.{field} 必须为字符串")
        if key in ("openai", "custom"):
            number(f"{key}.timeout", section.get("timeout", 60), 0.01, 3600, False)
            number(
                f"{key}.sample_rate", section.get("sample_rate", 24000), 8000, 384000
            )
    custom = c.get("custom", {})
    headers = custom.get("headers", {})
    if not isinstance(headers, dict) or not all(
        isinstance(v, str) and not ("\r" in v or "\n" in v) for v in headers.values()
    ):
        raise ValueError("custom.headers 必须是单行字符串表")
    if not isinstance(custom.get("body", {}), (dict, str, list)) or (
        custom.get("method", "POST").upper() == "GET"
        and not isinstance(custom.get("body", {}), dict)
    ):
        raise ValueError("custom.body 类型错误，GET 需要参数表")
    if not isinstance(c.get("openai", {}).get("extra_body", {}), dict):
        raise TypeError("openai.extra_body 必须是表")
    # Reuse adapter validation. Construction does not contact a remote service.
    if backend in ("edge", "openai", "custom"):
        try:
            BACKENDS[backend](c.get(backend, {}))
        except (TypeError, AttributeError) as exc:
            raise ValueError(f"{backend} 配置类型错误") from exc
    return c


def read_config(path=DEFAULT_PATH):
    path = Path(path)
    return tomllib.loads(path.read_text("utf-8-sig")) if path.exists() else {}


def load_config(path=DEFAULT_PATH):
    return validate(read_config(path))


def save_config(config, path=DEFAULT_PATH):
    path = Path(path)
    data = tomli_w.dumps(validate(config))
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as tmp:
            temp_path = Path(tmp.name)
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(temp_path, path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def factory_for(config):
    name = config["backend"]
    opts = config.get(name, {})
    if name in ("http", "local"):
        opts = {"port": config.get("local", {}).get("port", config.get("port", 19881))}
    return lambda: BACKENDS[name](opts)
