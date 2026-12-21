"""Translate desktop chrome only. Config values and provider names stay intact."""

import ctypes
import re

from PySide6.QtCore import QLibraryInfo, QLocale, QObject, QTranslator

EN = {
    "语音设置": "Voice settings",
    "中文": "Chinese",
    "英语": "English",
    "日语": "Japanese",
    "韩语": "Korean",
    "男声": "Male",
    "女声": "Female",
    "另一个实例正在监听": "Another listener is active",
    "请退出原实例后重试": "Exit the other instance, then retry.",
    "请启动本机服务，连接将自动重试": "Start the local service. Retrying automatically.",
    "请检查高级设置中的诊断信息": "Check diagnostics in Advanced.",
    "连接失败，请检查服务地址和认证信息": "Connection failed. Check the address and credentials.",
    "朗读行为": "Reading",
    "高级设置": "Advanced",
    "关于": "About",
    "最小化": "Minimize",
    "最大化": "Maximize",
    "还原": "Restore",
    "关闭": "Close",
    "打开设置": "Open settings",
    "切换后端": "Switch backend",
    "退出": "Exit",
    "正在启动": "Starting",
    "等待 Skydive 启动": "Waiting for Skydive",
    "等待回复气泡": "Waiting for a reply",
    "等待本机语音服务": "Waiting for local service",
    "正在监听": "Listening",
    "已暂停": "Paused",
    "正在停止": "Stopping",
    "监听已停止": "Stopped",
    "监听异常": "Listener failed",
    "部分窗口捕获异常": "Capture interrupted",
    "已有监听器运行": "Already running",
    "刷新列表": "Refresh",
    "刷新列表失败": "Refresh failed",
    "正在读取配置…": "Loading settings…",
    "重新读取": "Reload",
    "配置读取失败。请修正 config.local.toml 后重试。原文件已保留。": "Could not load config.local.toml. Fix the file and reload. The original file is unchanged.",
    "暂停": "Pause",
    "恢复": "Resume",
    "重试": "Retry",
    "保存设置": "Save settings",
    "正在应用…": "Applying…",
    "设置已保存": "Settings saved",
    "已切换至 {}": "Switched to {}",
    "操作失败": "Operation failed",
    "操作已取消": "Canceled",
    "验证语音服务": "Verify speech service",
    "将向所选服务发送“你好”验证合成，可能计费。继续保存？": "Send “Hello” to the selected service to verify speech synthesis and save? Charges may apply.",
    "正在测试 {}…": "Testing {}…",
    "连接测试通过": "Connection successful",
    "请先停止试听": "Stop the preview first.",
    "试听": "Preview",
    "停止": "Stop",
    "你好": "Hello",
    "你好，这是语音试听。": "Hello, this is a voice preview.",
    "当前后端": "Current backend",
    "当前音色": "Current voice",
    "系统默认音色": "System default voice",
    "系统默认": "System default",
    "语音后端": "Speech backend",
    "音色": "Voice",
    "输出设备": "Output device",
    "语速": "Speed",
    "音量": "Volume",
    "音调": "Pitch",
    "服务配置": "Configure",
    "音色与输出设备由本机服务管理。": "The local service controls the voice and output device.",
    "在请求体中配置服务支持的音色。": "Set the voice in the request body.",
    "在服务配置中填写模型和 API Key。": "Set the model and API key in service settings.",
    "仅向终端输出文字，无音频播放。": "Print text to the terminal without playing audio.",
    "切换或修改在线服务后保存，将发送“你好”验证合成，可能计费。": "Saving changes to online speech sends “Hello” for verification. Charges may apply.",
    " 秒": " s",
    " 句": " items",
    "增量朗读": "Incremental reading",
    "未完句等待时间": "Incomplete sentence delay",
    "完整句立即朗读。文字停止变化后，等待这段时间再读余下内容。": "Read complete sentences immediately. Wait this long after the text stops changing to read the rest.",
    "重复抑制时间": "Repeat suppression",
    "气泡重新出现时，跳过近期读过的同一句。设为 0 关闭。": "Skip recent sentences when a bubble reappears. Set to 0 to disable.",
    "语音队列": "Speech queue",
    "队列长度": "Queue limit",
    "达到上限时，移除等待最久的一句。": "Drop the oldest pending sentence when the queue is full.",
    "新消息打断朗读": "Interrupt on new text",
    "开启后，新一批文字会中止当前播放并清空等待队列。": "Stop playback and clear the queue when new text arrives.",
    "恢复默认": "Reset",
    "常规与诊断": "General",
    "启动选项": "Startup",
    "登录时自动启动": "Start at sign-in",
    "启动时最小化到托盘": "Start in tray",
    "OCR 线程": "OCR threads",
    "算子内线程数": "Intra-op",
    "算子间线程数": "Inter-op",
    "运行统计与诊断": "Activity and diagnostics",
    "轮询": "Polls",
    "捕获帧": "Frames",
    "待播": "Queued",
    "丢弃": "Dropped",
    "播放失败": "Failed",
    "最近错误": "Last error",
    "无": "None",
    "测试连接": "Test connection",
    "测试中…": "Testing…",
    "测试语音设置中选定的后端。在线服务会合成“你好”，可能计费。": "Test the selected speech backend. Online services synthesize “Hello” and may charge for it.",
    "服务地址": "Base URL",
    "模型": "Model",
    "附加参数 · JSON": "Extra JSON",
    "请求地址": "Request URL",
    "请求方法": "Method",
    "请求头 · JSON": "Headers · JSON",
    "请求体 · JSON": "Body · JSON",
    "返回类型": "Response type",
    "音频字段": "Audio field",
    "音频格式": "Audio format",
    "PCM 采样率": "PCM sample rate",
    "请求超时": "Timeout",
    "本机端口": "Local port",
    "显示或隐藏内容": "Show or hide contents",
    "API Key 支持 ${OPENAI_API_KEY}。明文将原样写入配置。 测试会发送“你好”，可能计费。": "Use ${OPENAI_API_KEY} to avoid storing a plaintext key. Testing sends “Hello” and may incur charges.",
    "请求头支持 ${TTS_API_KEY}。请求体用 {text} 引用朗读文字。 测试会发送“你好”，可能计费。": "Use ${TTS_API_KEY} in headers and {text} in the body. Testing sends “Hello” and may incur charges.",
    "仅连接 127.0.0.1。测试将请求 /health，播放由本机服务负责。": "Only connects to 127.0.0.1. The test calls /health. The local service handles playback.",
    "Skydive 气泡识别与语音朗读": "OCR and speech for Skydive replies",
    "项目许可证": "License",
    "GitHub 仓库": "GitHub repository",
    "第三方依赖声明": "Third-party notices",
    "桌面界面": "Desktop UI",
    "图像识别": "Recognition",
    "语音与播放": "Speech and playback",
    "PySide6 Essentials · Shiboken6  /  LGPLv3 或 GPL": "PySide6 Essentials · Shiboken6  /  LGPLv3 or GPL",
    "edge-tts  /  LGPLv3 与 MIT     PyAV  /  BSD-3-Clause     sounddevice · comtypes  /  MIT": "edge-tts  /  LGPLv3 and MIT     PyAV  /  BSD-3-Clause     sounddevice · comtypes  /  MIT",
    "配置必须为 TOML 表": "Configuration must be a TOML table.",
    "未知 backend": "Unknown speech backend.",
    "custom.headers 必须是单行字符串表": "custom.headers must map names to single-line strings.",
    "custom.body 类型错误，GET 需要参数表": "Invalid request body. GET requires a parameter object.",
    "openai.extra_body 必须是表": "Extra JSON must be an object.",
    "Edge 参数超出可编辑范围": "Edge settings exceed the editable range.",
    "未找到配置的 SAPI 音色": "The selected SAPI voice was not found.",
    "未找到 SAPI 输出设备": "SAPI output device not found.",
    "找不到音频输出设备": "Audio output device not found.",
    "未找到指定输出设备": "Selected output device not found.",
    "不支持的音频格式": "Unsupported audio format.",
    "没有可播放的音频": "No playable audio.",
    "本机语音服务未就绪": "Local speech service is not ready.",
    "本机语音服务未就绪，正在重试": "Local speech service is not ready. Retrying…",
    "监听器未运行": "The listener is not running.",
    "语音队列已关闭": "The speech queue is closed.",
    "语音队列已满，已丢弃最早等待的一条": "Queue full. Dropped the oldest pending sentence.",
    "请配置 HTTP(S) URL": "Enter an HTTP or HTTPS URL.",
    "无效的 custom.method": "Invalid HTTP method.",
    "无效的 response": "Invalid response type.",
    "系统不支持 Windows Graphics Capture": "Windows Graphics Capture is unavailable.",
    "窗口捕获会话已关闭": "Capture session closed.",
    "等待窗口帧超时": "Timed out waiting for a frame.",
    "Overlay 已消失或句柄归属发生变化": "Overlay disappeared or changed ownership.",
    "捕获过程中窗口尺寸发生变化": "Window resized during capture.",
    "纹理尺寸与窗口不一致": "Texture size does not match the window.",
    "帧尺寸与窗口不一致": "Frame size does not match the window.",
}

# The listener also serves the Chinese CLI. Translate its parameterized
# diagnostics here without translating arbitrary device names or user input.
ERRORS = (
    (r"缺少环境变量 (.+)", "Missing environment variable {}"),
    (r"未知 OCR 参数 (.+)", "Unknown OCR setting {}"),
    (r"(.+) 需要有效的 JSON", "{} requires valid JSON."),
    (r"(.+) 必须为 TOML 表", "{} must be a TOML table."),
    (r"(.+) 必须为布尔值", "{} must be a boolean."),
    (r"(.+) 必须为字符串", "{} must be a string."),
    (r"(.+) 配置类型错误", "Invalid configuration type for {}."),
    (
        r"(.+) 需要在 (.+) 到 (.+) 范围内且为整数",
        "{} must be an integer between {} and {}.",
    ),
    (r"(.+) 需要在 (.+) 到 (.+) 范围内", "{} must be between {} and {}."),
    (r"合成或解码失败 · (.+)", "Synthesis or decoding failed · {}"),
    (r"语音线程异常：(.+)", "Speech worker failed · {}"),
    (r"朗读失败：(.+)", "Playback failed · {}"),
    (r"停止朗读失败：(.+)", "Could not stop playback · {}"),
    (
        r"WGC 初始化失败，禁止桌面回退：(.+)",
        "WGC initialization failed. Desktop capture disabled. {}",
    ),
    (r"独立捕获失败：(.+)", "Window capture failed · {}"),
    (
        r"窗口物理尺寸 (.+) 与 WGC (.+) 不一致",
        "Window size {} differs from WGC size {}.",
    ),
    (
        r"(.+)，帧完全不透明，无法确认 Overlay 透明通道",
        "Opaque frame. Cannot verify overlay transparency. {}",
    ),
)


def system_language():
    # Windows display language can differ from both regional format and
    # the first language in QLocale.system().uiLanguages().
    langid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
    if langid:
        return "zh" if langid & 0x3FF == 4 else "en"
    return "zh" if QLocale.system().language() == QLocale.Chinese else "en"


language = system_language()


def apply_language(app, selected):
    """Keep standard Qt dialogs and editing menus in sync with the UI."""
    global language
    language = selected
    translator = app.findChild(QTranslator, "desktopQtBase")
    if translator is None:
        translator = QTranslator(app)
        translator.setObjectName("desktopQtBase")
        translator.load(
            "qtbase_zh_CN", QLibraryInfo.path(QLibraryInfo.TranslationsPath)
        )
    app.removeTranslator(translator)
    if selected == "zh" and not translator.isEmpty():
        app.installTranslator(translator)


def tr(text):
    return EN.get(text, text) if language == "en" else text


def diagnostic(text):
    if language == "zh" or text in EN:
        return tr(text)
    if match := re.fullmatch(r"(WGC PID=.+?)：(.+)。跳过该窗口，禁止桌面回退。", text):
        return f"{match[1]} · {diagnostic(match[2])}. Skipping this window. Desktop capture disabled."
    if text.startswith("刷新列表失败 · "):
        return tr("刷新列表失败") + " · " + diagnostic(text.split(" · ", 1)[1])
    for pattern, template in ERRORS:
        if match := re.fullmatch(pattern, text):
            return template.format(*match.groups())
    return text


def bind(widget, prop, source):
    """Remember the source string, never Qt input data or edited values."""
    widget.setProperty(prop, tr(source))
    if source in EN:
        widget.setProperty("source_" + prop, source)


def retranslate(root):
    for obj in root.findChildren(QObject):
        for key in obj.dynamicPropertyNames():
            key = bytes(key).decode()
            if key.startswith("source_"):
                obj.setProperty(key[7:], tr(obj.property(key)))
