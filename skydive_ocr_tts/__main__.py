"""CLI adapter for the headless listener."""

import argparse
import logging
import os
import sys

from .config import read_config
from .listener import Listener, check, preview
from .speech import BACKENDS, list_devices, list_voices


def report(message):
    print(message, flush=True)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["--gui"]:
        from .gui import main as desktop

        return desktop()
    parser = argparse.ArgumentParser(description="Skydive 气泡朗读")
    parser.add_argument("--gui", action="store_true", help="单独使用，打开桌面设置")
    parser.add_argument("--backend", choices=BACKENDS)
    parser.add_argument("--port", type=int)
    parser.add_argument("--box", type=int, nargs=4, metavar=("L", "T", "R", "B"))
    parser.add_argument("--once", action="store_true", help="只处理一帧")
    parser.add_argument("--voice", help="临时指定音色")
    parser.add_argument("--device", help="临时指定输出设备名")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="只检查后端")
    mode.add_argument(
        "--diagnose",
        action="store_true",
        help="独立窗口捕获诊断，不保存、不识别、不朗读",
    )
    mode.add_argument("--list-voices", action="store_true")
    mode.add_argument("--list-devices", action="store_true")
    mode.add_argument(
        "--preview", nargs="?", const="你好，这是语音试听。", metavar="TEXT"
    )
    args = parser.parse_args(argv)
    if args.gui:
        parser.error("--gui 不能与命令行监听参数混用")
    if os.name != "nt":
        parser.error("需要 Windows")
    if args.box and (args.box[2] <= args.box[0] or args.box[3] <= args.box[1]):
        parser.error("无效的识别区域")
    logging.basicConfig(format="%(message)s", stream=sys.stdout)
    logging.getLogger("skydive_ocr_tts").setLevel(logging.INFO)
    if args.diagnose:
        from .monitor import run

        run(box=args.box, diagnose=True)
        return 0

    config = read_config()
    name = args.backend or config.get("backend", "sapi")
    if name not in BACKENDS:
        parser.error("未知 backend")
    config["backend"] = name
    if args.list_voices or args.list_devices:
        items = list_voices(name) if args.list_voices else list_devices(name)
        report("\n".join(items) or "该后端没有可枚举的选项")
        return 0
    if args.port is not None:
        config.setdefault("local", {})["port"] = args.port
    for field, supported in (
        ("voice", ("sapi", "openai", "edge")),
        ("device", ("sapi", "edge", "custom", "openai")),
    ):
        value = getattr(args, field)
        if value is not None:
            if name not in supported:
                parser.error(f"{name} 不支持 --{field}")
            config.setdefault(name, {})[field] = value
    if args.check:
        result = check(config)
        report(result)
        return int(result.get("status") != "ready")
    if args.preview is not None:
        audio = preview(config, args.preview, report)
        try:
            audio.close(drain=True)
        except KeyboardInterrupt:
            audio.close()
            raise
        return int(audio.failed or audio.playback_failures > 0)

    def state(value):
        if value == "already_running":
            report("已有 Skydive OCR 监听器运行，未启动第二个实例。")
        elif value == "waiting_service":
            report("等待本机语音服务，Ctrl+C 退出。")
        elif value == "running":
            report("OCR 已启动，Ctrl+C 退出。")

    listener = Listener(config, on_state=state, on_error=report)
    listener.start(once=args.once, box=args.box)
    try:
        while not listener.join(0.2):
            pass
    finally:
        if not listener.join(0):
            listener.stop()
            listener.join()
    return int(listener.failed)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        pass
    except (RuntimeError, ValueError, TypeError, OSError) as error:
        raise SystemExit(str(error))
