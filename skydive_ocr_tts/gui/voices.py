"""Read display metadata without changing the backend IDs stored in settings."""

import asyncio
import ctypes
import locale
from dataclasses import dataclass

from PySide6.QtCore import QLocale

from ..speech import com_apartment
from .i18n import tr


@dataclass(frozen=True)
class Voice:
    name: str
    language: str = ""
    gender: str = ""

    def details(self):
        language = self.language
        if language:
            loc = QLocale(language)
            if loc.language() != QLocale.C:
                native = {
                    QLocale.Chinese: "中文",
                    QLocale.English: "英语",
                    QLocale.Japanese: "日语",
                    QLocale.Korean: "韩语",
                }
                language = (
                    tr(
                        native.get(
                            loc.language(), QLocale.languageToString(loc.language())
                        )
                    )
                    + " ("
                    + language
                    + ")"
                )
        gender = tr({"Male": "男声", "Female": "女声"}.get(self.gender, ""))
        return [part for part in (language, gender) if part]


def _sapi_voice(token):
    def attribute(key):
        try:
            return token.GetAttribute(key) or ""
        except (ctypes.COMError, AttributeError):
            return ""

    code = attribute("Language").partition(";")[0]
    try:
        language = locale.windows_locale.get(int(code, 16), "").replace("_", "-")
    except ValueError:
        language = ""
    return Voice(
        attribute("Name") or token.GetDescription(), language, attribute("Gender")
    )


def _sapi_catalog():
    from comtypes.client import CreateObject

    speaker = CreateObject("SAPI.SpVoice", dynamic=True)
    tokens = speaker.GetVoices()
    catalog = {}
    for i in range(tokens.Count):
        token = tokens.Item(i)
        catalog[token.GetDescription()] = _sapi_voice(token)
    if speaker.Voice:
        catalog[""] = _sapi_voice(speaker.Voice)
    return catalog


def catalog(backend):
    """One background enumeration per refresh. Return plain values to Qt."""
    if backend == "sapi":
        with com_apartment():
            return _sapi_catalog()
    if backend == "edge":
        import edge_tts

        async def fetch():
            return await asyncio.wait_for(edge_tts.list_voices(), 20)

        records = asyncio.run(fetch())
        return {
            v["ShortName"]: Voice(
                v["ShortName"], v.get("Locale", ""), v.get("Gender", "")
            )
            for v in sorted(records, key=lambda v: v["ShortName"])
        }
    return {}
