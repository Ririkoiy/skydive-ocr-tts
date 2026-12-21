"""Pull encoded audio on demand. Only the speech worker touches the audio device."""

import asyncio
from contextlib import ExitStack


async def next_chunk(source, cancel):
    task = asyncio.create_task(anext(source))
    try:
        while not task.done():
            if cancel.is_set():
                return b""
            await asyncio.wait([task], timeout=0.05)
        return task.result()
    except StopAsyncIteration:
        return b""
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


class Stream:
    def __init__(self, runner, source, cancel):
        self.runner, self.source, self.cancel = runner, source, cancel
        self.buffer = b""

    def read(self, size):
        while not self.buffer and not self.cancel.is_set():
            self.buffer = self.runner.run(next_chunk(self.source, self.cancel))
            if not self.buffer:
                break
        chunk, self.buffer = self.buffer[:size], self.buffer[size:]
        return chunk


def audio_devices():
    import sounddevice as sd

    hosts = sd.query_hostapis()
    devices = {}
    for i, info in enumerate(sd.query_devices()):
        if info["max_output_channels"]:
            label = info["name"] + " [" + hosts[info["hostapi"]]["name"] + "]"
            if label in devices:
                label += f" #{i}"
            devices[label] = i
    return devices


def play(source, fmt, cancel, sample_rate=24000, device="", *, probe=False):
    import av
    import sounddevice as sd

    index = None
    if device:
        index = audio_devices().get(device)
        if index is None:
            raise ValueError("未找到指定输出设备")
    with asyncio.Runner() as runner, ExitStack() as stack:
        stream = Stream(runner, source, cancel)
        stack.callback(lambda: runner.run(source.aclose()))
        options = {
            "probesize": "4096",
            "analyzeduration": "1",
            "protocol_whitelist": "pipe",
        }
        if fmt == "pcm":
            fmt = "s16le"
            options.update(sample_rate=str(sample_rate), ch_layout="mono")
        if fmt not in ("mp3", "wav", "aac", "flac", "ogg", "opus", "s16le", "auto"):
            raise ValueError("不支持的音频格式")
        if fmt == "opus":
            fmt = "ogg"
        if fmt == "auto":
            fmt = None
            options["format_whitelist"] = "mp3,wav,aac,flac,ogg"
        audio = stack.enter_context(
            av.open(stream, format=fmt, options=options, buffer_size=4096)
        )
        output = None
        for frame in audio.decode(audio=0):
            if cancel.is_set():
                return
            if probe:
                return
            if output is None:
                rate = frame.sample_rate
                convert = av.AudioResampler(format="s16", layout="mono", rate=rate)
                output = sd.RawOutputStream(
                    samplerate=rate, channels=1, dtype="int16", device=index
                )
                stack.callback(output.close)
                output.start()
            for block in convert.resample(frame):
                data = bytes(block.planes[0])[: block.samples * 2]
                step = max(1, rate // 25) * 2
                for i in range(0, len(data), step):
                    if cancel.is_set():
                        output.abort()
                        return
                    output.write(data[i : i + step])
        if output is None:
            raise RuntimeError("没有可播放的音频")
        output.stop()
