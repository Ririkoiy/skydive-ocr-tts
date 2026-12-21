<div align="center">

# Skydive OCR TTS

**简体中文** · [English](README.en.md)

让 OpenAI Skydive 的回复气泡开口说话。

[![Release](https://img.shields.io/github/v/release/Ririkoiy/skydive-ocr-tts?color=3659cf)](https://github.com/Ririkoiy/skydive-ocr-tts/releases/latest)
![Windows 11 x64](https://img.shields.io/badge/Windows_11-x64-0078D4)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB)
![PySide6](https://img.shields.io/badge/GUI-PySide6-16836c)
[![MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-596478)](LICENSE)

[![下载 Windows 11 x64 便携版](https://img.shields.io/badge/%E4%B8%8B%E8%BD%BD-Windows_x64_ZIP-3158D4?style=for-the-badge)](https://github.com/Ririkoiy/skydive-ocr-tts/releases/latest/download/Skydive-OCR-TTS-win-x64.zip)

解压即用，无需安装 Python · [版本说明](https://github.com/Ririkoiy/skydive-ocr-tts/releases/latest)

</div>

## 快速开始

1. 将 ZIP **完整解压**到可写目录，保留与 `Skydive-OCR-TTS.exe` 同级的 `_internal` 文件夹。
2. 双击 `Skydive-OCR-TTS.exe`，点蓝色播放按钮试听。默认使用 Windows SAPI 离线朗读。
3. 向 Skydive 提问，让回复气泡保持可见。程序启动后会自动监听，边出字边按句朗读，并跟踪已读内容，减少重复朗读。

想听晓晓？在「语音设置」里把语音后端切到 **Edge**，试听后点「保存设置」。关闭窗口会留在托盘继续监听，右键托盘图标选择「退出」即可停止。

> **隐私提示** · 程序只捕获 Skydive 的回复画布，截图和 OCR 留在本机。使用在线音色时，识别出的文字会发给所选服务。请确认服务可信，在线试听和连接测试可能产生费用。

| 语音设置 | 高级设置 |
| :---: | :---: |
| [![试听系统音色、选择输出设备和调整语速](docs/images/voice.webp)](docs/images/voice.webp) | [![启动选项、OCR 线程和运行统计](docs/images/advanced.webp)](docs/images/advanced.webp) |

截图底部的黄点表示已有另一个实例在监听。从托盘退出旧实例，或在旧终端按 **Ctrl+C**，再点「重试」即可。

## 语音后端

| backend | 配置与播放方式 |
| --- | --- |
| sapi | Windows SAPI 自行播放。voice 为空用系统默认，也可填已安装音色名片段，如 Huihui。rate 为 -10 至 10，volume 为 0 至 100。 |
| edge | edge-tts 在线合成，默认 zh-CN-XiaoxiaoNeural。rate、volume 使用带符号的百分比，pitch 使用带符号的 Hz。接收 MP3 流。 |
| openai | 向 base_url 后追加 /audio/speech。发送 model、voice、input 和 response_format。extra_body 表中的附加参数在顶层合并，标准字段优先。 |
| custom | 自定义 HTTP 请求，服务返回音频，由本程序播放。 |
| local | 保留原有回环协议，语音由外部服务播放。兼容旧的 backend = "http" 和顶层 port。 |
| console | 调试文字输出，无合成请求。 |

OpenAI Compatible 默认从环境变量 `OPENAI_API_KEY` 读取密钥。可将 api_key 设置为 `${其他变量名}`（使用实际的英文变量名），也可使用本地配置字符串。无需认证的兼容服务可设为空字符串。自定义 headers 同样支持 `${TTS_API_KEY}`。不要提交真实密钥，config.local.toml 已被 Git 忽略。

<details>
<summary>Custom HTTP 请求示例、音频格式与 Local HTTP 协议</summary>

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

- 表格形式的 body 会递归替换字符串中的 `{text}`，然后进行 JSON 编码。GET 使用平坦表作为查询参数。其他方法也可使用字符串 body 发送原始 UTF-8 文本，此时按需指定 Content-Type。请求不跟随重定向。
- `binary` 直接解码音频流。`base64` 和 `hex` 等待完整响应后解码，field 可指定 JSON 路径（如 data.0.audio），空字符串表示响应本身是编码文本。服务应只返回音频，避免服务端也播放。
- Edge、OpenAI 和 Custom 共用 PyAV 解码与 sounddevice 播放。支持 mp3、wav、flac、aac、ogg、opus（Ogg 封装）和 pcm（单声道有符号 16 位小端，sample_rate 默认 24000）。Custom 的 auto 可探测有封装的音频。开始播放时间还取决于服务端分块、解码缓冲和设备。后端表内 timeout 是 HTTP 请求超时秒数。

### Local HTTP

使用明文 IPv4 回环 127.0.0.1，默认端口 19881。启动时轮询 GET /health 直到 JSON status 为 ready。POST /speak 发送 `{"text":"你好","interrupt":false}`，打断时 interrupt 为 true。Ctrl+C 时向 /stop 发送 `{}`，不会关闭外部服务。已发出的同步请求可能需等到返回或超时。

如果外部服务也会启动 OCR，请先运行本程序并等待服务就绪，避免重复监听。

</details>

## 使用指南

<details>
<summary>桌面设置、试听、保存与托盘</summary>

界面跟随 Windows 显示语言。中文环境使用简体中文，其他语言使用英文。收到系统语言更改通知后，窗口和托盘会自动更新，保留当前草稿。若 Windows 要求注销，重新登录启动后生效。语言切换不会更换语音后端、音色或翻译识别出的内容。

- **语音设置**　启动后自动监听。SAPI 可调整语速和音量，Edge 还可调整音调。音色框可以手动输入。刷新 Edge 音色列表需要联网。HTTP 服务的配置入口位于高级设置。试听使用草稿，播放时可点「停止」。Console 仅向终端输出，使用 pythonw 启动时没有可见终端。
- **朗读行为**　完整句按标点提交，未完句等待时间默认 0.65 秒。重建气泡后的重复抑制由 `dedup_seconds` 控制，默认 10 秒，范围 0 到 600 秒，0 关闭。两组参数都能单独恢复默认值，保存后生效。
- **高级设置**　运行统计显示实际监听器的状态。调整 OCR 线程后，下次推理时重新创建识别器。服务页的连接测试使用当前表单。常规页测试语音设置选定的后端。SAPI 检查初始化，Local HTTP 检查健康状态，Edge、OpenAI 和 Custom HTTP 发送「你好」（英文界面发送「Hello」）并尝试解码首帧，不播放声音。在线测试、试听及切换验证可能计费。JSON 字段使用双引号，密钥及请求头默认遮罩，建议使用环境变量。
- **保存与回退**　切换到在线后端或修改当前在线配置时会先询问是否发送验证请求。验证、设备初始化或写入失败时保留旧队列与文件，可修正草稿后重试。保存会重排 TOML 并移除注释。语音参数或队列长度改变会清空原队列。仅修改朗读策略、OCR 或界面选项会保留正在播放的语音。
- **托盘**　关闭窗口后继续运行，点击托盘图标恢复窗口。右键菜单可暂停、恢复、切换已保存的后端或退出。退出会取消试听，等待监听和工作线程释放资源。系统托盘不可用时关闭即退出。「登录时自动启动」默认关闭，保存时管理当前用户 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` 下的 `Skydive OCR TTS`。移动安装目录前请先关闭并保存。启动时隐藏到托盘可单独设置，对应 `[gui]` 下的 `start_hidden`。

</details>

<details>
<summary>从源码启动、命令行参数、音色和输出设备</summary>

双击 [start-gui.bat](start-gui.bat) 准备环境并用 pythonw 打开设置。首次安装需要联网。也可以运行 `uv run --locked python -m skydive_ocr_tts --gui` 或 `.\start.bat --gui` 保留控制台。CLI 和 GUI 共用同一份 `config.local.toml` 和 Windows 监听互斥量。已有实例时先退出旧监听，再点「重试」。

## 命令行启动

将源码放到可写目录后，双击 `start.bat`。首次启动需要联网下载依赖，请等待安装完成，程序会自动开始监听。以后直接双击同一个文件，无需手动创建或激活虚拟环境。

- **已安装 uv** 时，脚本优先使用 uv，按 `uv.lock` 准备 Python 和依赖。若 uv 运行失败，脚本会显示错误并停止。
- **没有 uv** 时，脚本会依次尝试 `py -3.12`、`python`、`python3`，选择 64 位 CPython 3.12（x64），自动创建 `.venv-pip` 并按 [requirements.txt](requirements.txt) 安装依赖。后续启动复用此环境。依赖清单发生变化或上次安装失败时会重新执行安装。
- **两者都没有** 时，请先安装 Python 3.12 x64，安装时启用 Python 启动器或勾选加入 PATH，再双击 `start.bat`。如果提示已有的 `.venv-pip` 无效，请关闭程序，将该文件夹改名后重新启动。

双击 `start-sapi.bat` 可强制使用系统语音，它也会自动选择环境。需要指定其他参数时，可在项目目录打开 PowerShell 运行以下命令。

```powershell
.\start.bat
.\start.bat --backend console
.\start.bat --backend edge
.\start.bat --backend local --port 19881
.\start.bat --backend sapi --check
```

### 启动配置

将 [config.example.toml](config.example.toml) 复制为同目录的 `config.local.toml`，仅修改选用的后端。命令行优先，改配置后重启。Ctrl+C 取消排队和播放并退出。

- `--check` 初始化所选后端，不截图、不朗读。仅 Local HTTP 会请求健康检查。其他后端不会验证远端鉴权、网络或声卡。
- `--once` 读取当前一帧的完整气泡，跳过跨帧跟踪，等待本地队列完成。外部播放服务只等待请求返回。
- `--box L T R B` 限定桌面区域，支持多显示器负坐标。

## 音色、试听和设备

```powershell
.\start.bat --backend sapi --list-voices
.\start.bat --backend edge --list-voices
.\start.bat --backend sapi --list-devices
.\start.bat --backend edge --list-devices
.\start.bat --backend sapi --voice Huihui --preview "你好，这是试听。"
.\start.bat --backend edge --device "替换为设备完整名称" --preview
```

试听不启动 OCR。SAPI 从本机枚举音色及输出设备，Edge 音色清单需要联网。OpenAI 兼容服务可用 `--voice` 指定服务商的音色名称。Custom HTTP 的音色参数写入 body 模板。HTTP 服务没有统一音色枚举协议。在线试听会把试听文字发送给所选服务。

SAPI、Edge、OpenAI、Custom 表中的 `device` 为空时使用默认设备。Edge、OpenAI、Custom 共用 PortAudio 设备列表，名称包括主机 API。SAPI 使用独立列表。指定设备不存在时提示错误。Local HTTP 由服务端决定播放设备。

顶层 `queue_limit` 默认 16，限制等待中的语句数量。满时淘汰最旧的等待项，保留正在播放的内容及新消息。长时间积压可适当提高语速或使用打断。监听器调用、状态回调、配置保存见 [监听器架构](ARCHITECTURE.md)。

</details>

<details>
<summary>窗口捕获、系统黄框与诊断</summary>

## 独立窗口捕获与诊断

只用 Windows Graphics Capture 按 HWND 捕获 Skydive.exe 的可见 OpenAI.Skydive.Overlay。每个窗口单独创建捕获会话，绑定后再次检查归属，不捕获桌面、显示器或鼠标指针。程序还原预乘 Alpha 的颜色，将完全透明的像素置为中性灰，避免将透明区当成黑色背景。截图不写入磁盘。

窗口捕获使用 Windows WARP 软件 D3D11 设备。快速变化的画面可能增加 CPU 开销。

控制栏与回复画布可能使用相同类名。程序在创建 WGC 会话前，按窗口所在显示器的物理边界和工作区筛选，四条边需与其中一组边界接近（横纵各允许 2% 偏差，最少 2 像素）。仅有控制栏时等待回复画布，不尝试捕获小窗口。此规则基于当前版本的窗口布局，如果 Skydive 改用小窗口承载回复，可能漏掉该窗口。

### 系统捕获边框

普通 Python、PyInstaller onedir 和有包身份的应用都在首次捕获回复画布时调用 [RequestAccessAsync(Borderless)](https://learn.microsoft.com/en-us/uwp/api/windows.graphics.capture.graphicscaptureaccess.requestaccessasync)。包身份仅供诊断。已打包应用仍需在包清单声明 `graphicsCaptureWithoutBorder`。参考 [微软开发者对未打包 Win32 应用的说明](https://github.com/microsoft/Windows.UI.Composition-Win32-Samples/issues/97) 和 [OBS 的 WGC 会话初始化](https://github.com/obsproject/obs-studio/blob/master/libobs-winrt/winrt-capture.cpp)。

程序在控制台记录权限名称和数值，异常时报告类型、消息和可用的 Windows 错误码。仅在 ALLOWED 时于启动会话前设置 `IsBorderRequired=False`，启动后读回该属性。同一次监听期间重连复用授权结果。拒绝授权、系统限制、接口不支持或请求失败时保留系统默认边框并继续捕获，不修改系统策略。

无边框效果取决于 Windows 权限和系统策略。属性读回值不能证明屏幕上的实际效果。

### 验证捕获目标

在 Skydive 气泡可见时执行以下命令。诊断模式读取一帧即退出，无需启动语音服务，不加载 OCR、不输出原文。可以与正常监听器并行使用。

```powershell
.\start.bat --diagnose
.\start.bat --diagnose --box 0 0 1920 1080
```

- 诊断列出跳过的窗口、无边框授权情况。每个实际捕获的窗口输出 PID、HWND、物理屏幕矩形、捕获尺寸、Alpha 范围、完全透明比例和候选气泡的窗口内坐标 (x, y, 宽, 高)。窗口可能与整个显示器同大，透明部分不包含下面的桌面画面。
- 可对比只显示其他应用气泡和同时显示 Skydive 气泡时的候选数。候选只表示形状符合检测规则。全透明帧表示当前没有可见内容。没有可见窗口、缺少权限、首帧超时、尺寸不一致或整帧完全不透明时，诊断返回非零退出码。
- 初始化失败会报错退出。持续监听时某个窗口捕获失败会提示并跳过，其他窗口可继续工作。请检查 Windows 捕获权限、应用是否可见及显卡支持。没有全屏回退路径。
- 按每显示器 DPI 感知获取物理坐标。`--box` 使用桌面坐标，只处理完全位于该范围内的气泡。窗口缩放后重建捕获资源，窗口消失或进程重启时丢弃旧状态。各窗口独立跟踪，共享短期文字去重。

</details>

<details>
<summary>增量朗读、去重、打断与 OCR 线程</summary>

## 增量朗读

连续监听时，WGC 收到新帧后按约 120 ms 间隔轮询，连续约 600 ms 没有新帧则恢复到约 350 ms。OCR 独立运行，每个气泡只等待最新的文字掩码。推理期间如果仅在末行右侧或下方追加了内容，程序会核对原有文字区域的像素，提前朗读已确认的完整句。未完句等待最新结果。旧内容被改写、遮挡或消失时丢弃不匹配的结果。静止时保留气泡并继续计时，全透明帧清除该窗口的气泡。短暂出现后消失的内容仍可能来不及识别。

可在 config.local.toml 中设置 ONNX Runtime 的线程数。以下为默认值，省略整个表也生效。每项接受 1 到本机逻辑处理器数之间的整数，单核机器请都填 1。限制按推理会话生效，进程还包含 WGC、音频等其他线程。

```toml
[ocr]
intra_op_num_threads = 2
inter_op_num_threads = 1
```

清晰的水平文字按行识别。多行气泡复用不变的行，置信度不足或排版不明确时回到完整检测流程。

气泡按位置匹配，允许边缘或中心对齐的尺寸变化。图像变化时重新 OCR，忽略空白、换行差异，按已读前缀对齐少量错字和漏字。句号、问号、感叹号、分号、中文省略号等触发提交。未完句保持不变达到顶层 `timeout`（默认 0.65 秒）后提交。例如“你好。今天”会先读“你好。”，若超时前更新为“你好。今天下雨了！”就只追加“今天下雨了！”。

气泡消失即清除其进度、丢弃未提交尾句。跨气泡默认保留 10 秒去重（由 `dedup_seconds` 控制），忽略空白，因此短期内有意重复的相同句子也会被抑制。PID 变化时重建跟踪器。大幅移动、相邻气泡交错或大段识别错误可能导致漏读或重读。

默认按提交顺序播放。顶层 `interrupt = true` 时，新一帧有可读内容就取消前一批播放、清空旧队列，同帧各句仍按顺序播放。流式出字时建议保持默认值。失败的任务会报告错误类型并跳过，避免重试已播放的部分。

</details>

<details>
<summary>扩展语音后端与打包 Windows 桌面版</summary>

## 环境检查与扩展

执行 `.\start.bat --check` 检查当前后端，看到 `ready` 表示初始化成功。

新增自行播放的后端实现 speech.py 的 Backend 接口。返回音频的后端可继承 providers.AudioBackend 并实现异步 chunks，然后在 BACKENDS 注册。队列在单一工作线程中创建和使用适配器，OCR 线程仅提交文字。

## Windows x64 桌面版打包

在项目根目录使用 Python 3.12 x64 和 uv。PyInstaller 安装在单独的构建目录，桌面入口为 [desktop.py](desktop.py)，打包规则见 [Skydive.spec](Skydive.spec)。

```powershell
uv sync --locked
uv pip install --python .venv\Scripts\python.exe --target build\tools pyinstaller==6.22.3 pyinstaller-hooks-contrib==2026.11
$env:PYTHONPATH = (Resolve-Path build\tools).Path
.venv\Scripts\python.exe -m PyInstaller Skydive.spec
Remove-Item Env:PYTHONPATH
```

分发时保留 `dist\Skydive-OCR-TTS` 整个目录和其中的 `_internal`。将目录解压到可写位置，双击 `Skydive-OCR-TTS.exe` 即可启动，不需要另装 Python。桌面版在 EXE 同目录读写 `config.local.toml`。打包只带配置示例，不包含个人设置、密钥或外部语音模型。重新构建前先备份输出目录中的个人配置。

</details>

## 许可

本项目以 [MIT + NO CLAUDE（MITNC-1.0）](LICENSE) 公开源码。许可对 Anthropic 及条款中列出的相关方设有限制。使用或再分发本项目之前，请先阅读[完整许可条款](LICENSE)。第三方依赖仍适用各自的许可。
