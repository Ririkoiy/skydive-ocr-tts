<div align="center">

# Skydive OCR TTS

[简体中文](README.md) · **English**

Give OpenAI Skydive a voice. Read replies aloud as they appear.

[![Release](https://img.shields.io/github/v/release/Ririkoiy/skydive-ocr-tts?color=3659cf)](https://github.com/Ririkoiy/skydive-ocr-tts/releases/latest)
![Windows 11 x64](https://img.shields.io/badge/Windows_11-x64-0078D4)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB)
![PySide6](https://img.shields.io/badge/GUI-PySide6-16836c)
[![MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-596478)](LICENSE)

[![Download for Windows 11 x64](https://img.shields.io/badge/Download-Windows_x64_ZIP-3158D4?style=for-the-badge)](https://github.com/Ririkoiy/skydive-ocr-tts/releases/latest/download/Skydive-OCR-TTS-win-x64.zip)

Portable build · No Python installation required · [Release notes](https://github.com/Ririkoiy/skydive-ocr-tts/releases/latest)

</div>

## Quick start

1. Extract the entire ZIP to a writable folder. Keep `_internal` next to `Skydive-OCR-TTS.exe`.
2. Run `Skydive-OCR-TTS.exe`. Click the blue play button to preview the default offline Windows SAPI voice.
3. Ask Skydive a question and keep the reply bubble visible. The app starts listening automatically and reads complete sentences as they appear. It tracks earlier text to avoid repeating it as the reply grows.

For Xiaoxiao, choose **Edge** in **Voice settings**, preview the voice and click **Save settings**. Close the window to keep listening in the system tray. Choose **Exit** from the tray menu to stop.

> **Privacy** · The app captures only Skydive’s reply overlay. Screenshots and OCR stay on your PC. Online voices send recognized text to the selected service. Use a trusted endpoint. Previews and connection tests may incur charges.

| Voice settings | Advanced settings |
| :---: | :---: |
| [![Voice preview, output device and speed](docs/images/voice.webp)](docs/images/voice.webp) | [![Startup options, OCR threads and listener statistics](docs/images/advanced.webp)](docs/images/advanced.webp) |

The amber message in both screenshots means another copy is listening. Exit that copy from the tray or press **Ctrl+C** in its terminal, then click **Retry**. The UI follows the Windows display language.

## Speech backends

| Backend | How it works |
| --- | --- |
| `sapi` | Windows plays speech offline. Leave `voice` empty for the default or enter part of an installed name such as `Huihui`. Set `rate` from −10 to 10 and `volume` from 0 to 100. |
| `edge` | Streams MP3 through edge-tts. Defaults to `zh-CN-XiaoxiaoNeural`. Use signed percentages for rate and volume, and signed Hz for pitch. |
| `openai` | Appends `/audio/speech` to `base_url` and sends `model`, `voice`, `input` and `response_format`. Standard fields take precedence over top-level additions from `extra_body`. |
| `custom` | Sends a configurable HTTP request and plays the returned audio on this PC. |
| `local` | A loopback service handles playback. Legacy `backend = "http"` and the top-level `port` still work. |
| `console` | Prints recognized text to the terminal for debugging. No speech requests. |

The OpenAI-compatible backend reads `OPENAI_API_KEY` by default. Set `api_key` to `${MY_API_KEY}` for another environment variable, a local string, or an empty string for a service without authentication. Custom headers also accept `${TTS_API_KEY}`. Git ignores `config.local.toml`. Keep real keys out of commits.

<details>
<summary>Custom HTTP example, audio formats and Local HTTP protocol</summary>

### Custom HTTP

```toml
[custom]
url = "https://example.com/tts"
method = "POST"
headers = { Authorization = "Bearer ${TTS_API_KEY}" }
body = { input = { text = "{text}" }, voice = "demo" }
response = "base64"
field = "data.audio"
format = "mp3"
timeout = 60
```

- For a TOML table, the app replaces `{text}` recursively in string values before JSON encoding. GET uses a flat table of query parameters. Other methods also accept a raw UTF-8 string body. Set `Content-Type` as needed. Requests do not follow redirects.
- `binary` streams audio directly. `base64` and `hex` wait for the full response. Set `field` to a JSON path such as `data.0.audio` or leave it empty for a raw encoded response. Disable server-side playback to avoid hearing speech twice.
- Edge, OpenAI and Custom share PyAV decoding and sounddevice playback. Formats include MP3, WAV, FLAC, AAC, Ogg, Opus in Ogg and signed 16-bit little-endian mono PCM (`sample_rate` defaults to 24000). Custom supports `auto` for container formats. Server chunking, decoder buffering and the device affect latency. Each backend’s `timeout` sets its HTTP timeout in seconds.

### Local HTTP

The service uses plain HTTP over `127.0.0.1` on port `19881` by default. Startup polls `GET /health` until the JSON `status` is `ready`. `POST /speak` accepts `{"text":"Hello","interrupt":false}`. Interruptions set `interrupt` to `true`. Ctrl+C sends `{}` to `/stop` and leaves the service running. In-flight synchronous requests may need to finish or time out.

If the service can also start OCR, launch this app first and wait for readiness to avoid duplicate listeners.

</details>

## User guide

<details>
<summary>Desktop settings, previews, saving and the system tray</summary>

The UI uses Simplified Chinese for Chinese Windows display languages and English otherwise. The window and tray update on a system language notification without losing unsaved edits. If Windows requires sign-out, relaunch after signing in. Changing the UI language leaves voices and recognized text unchanged.

- **Voice settings** · Adjust speed and volume for SAPI and Edge, plus pitch for Edge. You can type a voice name. Refreshing Edge voices requires a connection. Configure HTTP services in Advanced settings. Preview uses unsaved values and can be stopped. Console output needs a visible terminal.
- **Reading** · Punctuation submits complete sentences. Unfinished text waits 0.65 seconds by default. `dedup_seconds` suppresses repeats across bubbles for 10 seconds by default. The range is 0–600 seconds, with 0 disabling suppression. Reset each option separately and save to apply.
- **Advanced settings** · Statistics reflect the running listener. Changing OCR threads recreates the recognizer on the next inference. Each service tab tests its form. The general tab tests the selected backend. SAPI initializes, Local HTTP checks health, and Edge, OpenAI and Custom send “Hello” or “你好” and decode the first audio frame silently. Tests, previews and validation may incur charges. Use double quotes in JSON. Keys and headers are masked by default. Prefer environment variables.
- **Saving** · The app asks before validating a new or changed online backend. If validation, device initialization or writing fails, the old queue and file remain intact. Saving reformats TOML and removes comments. Voice or queue size changes clear the queue. Reading, OCR and UI changes alone preserve playback.
- **Tray** · Click to restore the window. Right-click to pause, resume, switch saved backends or exit. Exit cancels previews and waits for workers to release resources. Without a tray, closing the window exits. Start at sign-in is off by default. Saving manages `Skydive OCR TTS` under `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`. Disable it and save before moving the folder. Set `start_hidden` under `[gui]` separately to start in the tray.

</details>

<details>
<summary>Run from source, CLI options, voices and devices</summary>

### Start from source

Place the source in a writable folder. Double-click [start-gui.bat](start-gui.bat) for settings via pythonw or [start.bat](start.bat) for the CLI. The first run downloads dependencies and starts listening. To keep a terminal open with the GUI, run `.\start.bat --gui` or `uv run --locked python -m skydive_ocr_tts --gui`. Both modes share `config.local.toml` and a Windows mutex for the listener.

- With uv, the launcher follows `uv.lock` for Python and dependencies. If uv fails, the launcher reports the error and stops.
- Without uv, it tries `py -3.12`, `python` and `python3` in order for CPython 3.12 x64. It creates `.venv-pip` with [requirements.txt](requirements.txt) and reuses it until requirements change or installation fails.
- If neither is available, install Python 3.12 x64 with the Python launcher or PATH enabled. If `.venv-pip` is invalid, close the app, rename that folder and relaunch.

Use [start-sapi.bat](start-sapi.bat) to force Windows speech. Run these PowerShell examples individually from the project root.

```powershell
.\start.bat
.\start.bat --backend console
.\start.bat --backend edge
.\start.bat --backend local --port 19881
.\start.bat --backend sapi --check
```

Copy [config.example.toml](config.example.toml) to `config.local.toml` alongside it and edit your chosen backend. CLI flags override the file. Restart the CLI after editing. Ctrl+C cancels playback and pending speech and exits.

- `--check` initializes the backend without capture or speech. Only Local HTTP requests a health check. For other backends, `ready` does not verify remote credentials, connectivity or audio hardware.
- `--once` reads complete bubbles from one frame without tracking and drains the local queue. External playback waits only for the response.
- `--box L T R B` filters by desktop coordinates, including negative values on multi-monitor setups.

### Voices, previews and devices

```powershell
.\start.bat --backend sapi --list-voices
.\start.bat --backend edge --list-voices
.\start.bat --backend sapi --list-devices
.\start.bat --backend edge --list-devices
.\start.bat --backend sapi --voice Huihui --preview "Hello, this is a preview."
.\start.bat --backend edge --device "Full device name" --preview
```

Previews skip OCR. Online previews send text to the selected service. SAPI lists installed voices and devices locally. Edge needs a connection for voice discovery. Use `--voice` for an OpenAI-compatible provider or set the voice in the Custom HTTP body. HTTP services have no common voice listing protocol.

An empty `device` selects the default. Edge, OpenAI and Custom share PortAudio names including the host API. SAPI has its own list. An unknown device raises an error. Local HTTP uses the server’s device.

The top-level `queue_limit` defaults to 16 waiting sentences. A full queue drops the oldest pending item while keeping current playback and new text. Increase speed or enable interruptions if speech falls behind. See [Listener architecture](ARCHITECTURE.md) (Chinese) for calls, callbacks and saving.

</details>

<details>
<summary>Window capture, the yellow border and diagnostics</summary>

### Window capture

Windows Graphics Capture (WGC) opens a separate session per visible `OpenAI.Skydive.Overlay` window owned by `Skydive.exe`, using its HWND. The app rechecks ownership after binding. It excludes the desktop, monitor and mouse pointer, reverses premultiplied alpha and fills fully transparent pixels with neutral gray. Frames stay in memory. The WARP software D3D11 device can use more CPU when content changes rapidly.

The control bar and reply canvas may share a window class. Before capture, all four edges must approximately match either the monitor or its work area in physical pixels, within 2% on each axis with a two-pixel minimum tolerance. The app waits if only the control bar is visible. A future Skydive layout with smaller reply windows could evade this filter.

### Why is there a yellow border?

Python, PyInstaller onedir and packaged builds request [borderless capture](https://learn.microsoft.com/en-us/uwp/api/windows.graphics.capture.graphicscaptureaccess.requestaccessasync) on first capture. Package identity is logged for diagnostics. Packaged apps still need `graphicsCaptureWithoutBorder` in the manifest. See [Microsoft’s Win32 discussion](https://github.com/microsoft/Windows.UI.Composition-Win32-Samples/issues/97) and [OBS session setup](https://github.com/obsproject/obs-studio/blob/master/libobs-winrt/winrt-capture.cpp).

The console reports the permission name and value or exception details and available Windows error codes. Only `ALLOWED` sets `IsBorderRequired=False` before capture. The app reads the property back after startup and reuses the authorization result for reconnects during that run. Windows permissions and policy determine the visible border. The property alone cannot confirm the result. On denial, unsupported APIs or failure, capture continues with the default border and leaves system policy unchanged.

### Check the capture target

With a reply visible, run either command alongside the listener. Diagnostics exit after one frame without loading OCR, printing recognized text or starting speech.

```powershell
.\start.bat --diagnose
.\start.bat --diagnose --box 0 0 1920 1080
```

- The report lists skipped windows and border access. Each capture includes PID, HWND, physical bounds, frame size, alpha range, transparent fraction and candidate rectangles in window coordinates (x, y, width, height). Transparent parts of a monitor-sized overlay contain no underlying desktop pixels.
- Compare candidate counts with only another app’s bubbles visible and again with a Skydive reply. Candidates indicate matching shapes only. Fully transparent frames mean no visible content. No visible window, missing permissions, frame timeout, size mismatch or a fully opaque frame produces a nonzero diagnostic exit code.
- Initialization failures stop the app. During listening, a failed window is reported and skipped while others continue. Check capture permissions, window visibility and graphics support. There is no full-screen fallback.
- Per-monitor DPI awareness provides physical coordinates. Only bubbles entirely inside `--box` qualify. Resizing rebuilds capture resources. A disappearing window or restarted process clears stale state. Tracking is per window with shared short-term text deduplication.

</details>

<details>
<summary>Incremental reading, duplicate suppression, interruptions and OCR threads</summary>

### Reading streaming replies

For example, when a bubble says “Hello! Today” the app reads “Hello!” immediately. If the bubble grows to “Hello! Today is sunny!” before the timeout, only “Today is sunny!” is added.

The listener polls about every 120 ms after new WGC frames and slows to about 350 ms after roughly 600 ms of inactivity. OCR runs separately and keeps only the newest pending text mask per bubble. When text grows at the end of the last line or below, the app checks earlier pixels to accept confirmed sentences while awaiting the latest ending. Rewrites, obstructions or disappearance invalidate mismatched results. Stationary bubbles keep their timers. A fully transparent frame clears the window’s bubbles. Brief replies may disappear before recognition.

Clear horizontal text uses line recognition with reuse of unchanged lines. Low confidence or ambiguous layouts trigger full detection. Tracking matches by position and tolerates resizing around aligned edges or centers. Text alignment ignores whitespace and line breaks and tolerates small errors in the spoken prefix. Sentence punctuation, semicolons and Chinese ellipses trigger speech. A stable fragment waits for `timeout` (default 0.65 seconds).

Disappearing bubbles lose any unsubmitted tail. `dedup_seconds` also suppresses intentional repeats within the window of time. A PID change resets tracking. Large movements, overlapping bubbles or major OCR errors can cause missed or repeated speech.

Playback follows submission order. With `interrupt = true`, a new frame with readable speech cancels the previous batch and clears older queued items. Sentences within that frame stay ordered. Leave interruptions off for streaming replies. Failed items report the error type and are skipped to avoid replaying partial audio.

### ONNX Runtime threads

These defaults apply even without the table in `config.local.toml`. Each value accepts integers from 1 through the logical processor count. Use 1 for both on single-core machines. Limits apply per inference session. Capture and audio use additional threads.

```toml
[ocr]
intra_op_num_threads = 2
inter_op_num_threads = 1
```

</details>

<details>
<summary>Add a backend or build the Windows desktop app</summary>

### Extend speech support

Run `.\start.bat --check` to check initialization. For a backend that handles playback, implement `Backend` from `speech.py`. For returned audio, subclass `providers.AudioBackend` and implement async `chunks`. Register the backend in `BACKENDS`. One queue worker creates and uses adapters. The OCR thread submits text only.

### Build for Windows x64

Use Python 3.12 x64 and uv in the project root. The commands install PyInstaller in a separate build directory. See [desktop.py](desktop.py) and [Skydive.spec](Skydive.spec).

```powershell
uv sync --locked
uv pip install --python .venv\Scripts\python.exe --target build\tools pyinstaller==6.22.3 pyinstaller-hooks-contrib==2026.11
$env:PYTHONPATH = (Resolve-Path build\tools).Path
.venv\Scripts\python.exe -m PyInstaller Skydive.spec
Remove-Item Env:PYTHONPATH
```

Distribute the entire `dist\Skydive-OCR-TTS` folder including `_internal`. Extract to a writable folder. The executable reads and writes `config.local.toml` next to itself. The build bundles the example configuration and excludes personal settings, secrets and external speech models. Back up personal configuration in the output folder before rebuilding.

</details>

## License

Source is available under [MIT + NO CLAUDE (MITNC-1.0)](LICENSE). Restrictions apply to Anthropic and related parties specified in the license. Read the full terms before use or redistribution. Third-party dependencies retain their own licenses.
