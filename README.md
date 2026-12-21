# skydive-ocr-tts

Windows 11 x64 的 Skydive 气泡朗读工具。运行环境为 Python 3.12 x64。默认使用离线 SAPI。截图和 OCR 留在本机，选择 Edge、OpenAI Compatible 或自定义服务时会把识别出的文字发往相应服务。请确认目标可信。Console 会在终端显示原文。

## 启动

解压到可写目录后，双击 `start.bat`。首次启动需要联网下载依赖，请等待安装完成，程序会自动开始监听。以后直接双击同一个文件，无需手动创建或激活虚拟环境。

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

将 [config.example.toml](config.example.toml) 复制为同目录的 config.local.toml，仅修改选用的后端。命令行优先，改配置后重启。Ctrl+C 取消排队和播放并退出。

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

气泡消失即清除其进度、丢弃未提交尾句。跨气泡保留 10 秒去重，忽略空白，因此短期内有意重复的相同句子也会被抑制。PID 变化时重建跟踪器。大幅移动、相邻气泡交错或大段识别错误可能导致漏读或重读。

默认按提交顺序播放。顶层 `interrupt = true` 时，新一帧有可读内容就取消前一批播放、清空旧队列，同帧各句仍按顺序播放。流式出字时建议保持默认值。失败的任务会报告错误类型并跳过，避免重试已播放的部分。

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

## 环境检查与扩展

执行 `.\start.bat --check` 检查当前后端，看到 `ready` 表示初始化成功。

新增自行播放的后端实现 speech.py 的 Backend 接口。返回音频的后端可继承 providers.AudioBackend 并实现异步 chunks，然后在 BACKENDS 注册。队列在单一工作线程中创建和使用适配器，OCR 线程仅提交文字。

后续 PyInstaller onedir 打包时使用调用 skydive_ocr_tts.__main__.main 的入口脚本，在 exe 同目录放置用户配置。需收集 WinRT 绑定及其 _table.pywinrt 数据、RapidOCR 模型和配置、ONNX Runtime、PyAV 和 PortAudio 原生库、在线服务所需证书数据，并在目标机验证。打包无需带入本机配置、密钥或外部语音模型。

## 许可

本项目以 [MIT + NO CLAUDE（MITNC-1.0）](LICENSE) 公开源码。许可对 Anthropic 及条款中列出的相关方设有限制。使用和再分发前请阅读完整条款。第三方依赖仍适用各自的许可。
