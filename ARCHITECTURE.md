# 监听器架构

## 组件与调用边界

- `__main__.py` 解析命令行并显示结果。桌面端可直接导入 `listener.py`，无需运行子进程、修改 argv 或解析终端日志。
- `Listener` 管理 Windows 单实例互斥量、WinRT 线程初始化、后台监听和语音队列。每次启动都有独立的停止信号状态和统计。暂停释放窗口捕获会话、取消语音并保留短期去重，恢复后重新核对窗口。退出时先结束捕获和语音，再释放互斥量。
- `monitor.py` 负责窗口发现和调度，`capture.py` 负责 WGC 资源，`incremental.py` 保留每个窗口的气泡状态。没有可读候选时不加载 RapidOCR。静止时沿用已有气泡的计时，不重复识别空 OCR 结果。连续捕获失败时按窗口以 1、2、4、8、10 秒的间隔退避，成功后重置。
- 连续监听时只有捕获线程能更新 Tracker。每个气泡保留一个最新掩码，各气泡按等待顺序调度。单个 OCR 工作线程首次调用时创建 Reader，最多一个在途任务。相同气泡的掩码变化后，如果原有像素区域逐像素相同且只在末尾追加内容，允许从旧结果提交带句末标点的部分。最新掩码仍需识别，只有最新结果可超时提交。暂停、重连和窗口消失会使旧任务失效，快速暂停恢复也会重置跟踪。停止会等待正在执行的原生推理结束，退出线程时释放 Reader 和最多 48 条以行尺寸和压缩二值掩码为键的内存缓存。单次模式仍同步读取完整气泡。
- `SpeechQueue` 单线程使用语音适配器。切换时先在新线程构造适配器并检查本机设备或 Local HTTP 健康状态。初始化失败保留旧队列。成功后取消旧播放及积压，旧线程退出后新线程才开始播放。切换期间保留 OCR 和 WGC 会话。在线服务的密钥权限和合成结果需实际请求才能确认。
- `config.py` 复制并校验 TOML 字典，保存时在目标目录写临时文件，刷新后原子替换。环境变量仅在适配器里展开。保存会重新生成 TOML，原注释和排版不会保留。直接配置明文密钥时仍会以明文保存。

## 桌面端调用

```python
from queue import SimpleQueue
from skydive_ocr_tts.config import load_config, save_config
from skydive_ocr_tts.listener import Listener
from skydive_ocr_tts.speech import list_devices, list_voices

events = SimpleQueue()
app = Listener(load_config(),
               on_state=lambda state: events.put(("state", state)),
               on_error=lambda error: events.put(("error", error)))
app.start()
# 在界面事件循环里读取 events 和 app.snapshot()。
# 关闭窗口时先 app.stop()，再用 app.join(0) 轮询退出。
```

- `start(once=False, box=None)` 异步启动，同一实例重复启动返回 False。另一个进程持有互斥量时发出 already_running 并退出。调用 `pause()`、`resume()`、`stop()` 后以状态回调为准。`join(timeout)` 返回是否完全退出，完全退出后可以再次启动。
- 常见状态为 starting、waiting_service、waiting_process、waiting_overlay、running、degraded、paused、stopping、stopped、failed。回调可能来自调用线程、监听线程或语音线程，只应快速投递消息。不要在回调里直接操作界面、阻塞等待或切换后端。
- `snapshot()` 提供状态、后端、最近一次错误、窗口轮询数 polls、复制帧数 frames、推理调用数 ocr_calls、已丢弃的过期结果数 stale_ocr、经像素核对可复用的旧结果数 prefix_ocr、语音等待数 pending、忙碌标志 busy、累计溢出数 dropped 和累计播放失败数 playback_failures。prefix_ocr 计结果数，经过增量去重后不一定产生新语句。多窗口时统计为各窗口总数。仅统计客户端队列，无法观测外部服务内部排队。
- 单次播放失败会触发 on_error，保留最近一次错误并继续处理队列。取消的任务不计入 playback_failures。统计跨后端切换累计，停止后可查，下次启动清零。正常退出为 stopped，监听器或语音工作线程的致命异常才会导致 failed。
- `list_voices("sapi")`、`list_devices("sapi")` 返回可选名称。监听器就绪后可调用 `app.switch_backend("sapi", {"voice": "Huihui", "volume": 80})`，第二个参数替换相应的后端配置表，省略时沿用已有配置。需要持久化时显式调用 `save_config(app.config)`。切换不会自动改写用户文件。同步操作失败会抛出异常。
- `app.preview("试听")` 使用当前后端打断并试听。未启动监听器时可调用 `listener.preview(config, text, on_error)`，返回自动排空退出的语音队列，提前取消可用 `request_close()`。设备查询、联网音色枚举、热切换、配置文件 I/O、初始化试听和阻塞式 join 应放在界面线程外。
