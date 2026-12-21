# Windows x64 desktop bundle. Build from the locked project environment.
from importlib.metadata import distribution
from pathlib import Path
from shutil import copy2

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

root = Path(SPECPATH)
name = "Skydive-OCR-TTS"

# The WinRT loader resolves projection packages dynamically and looks up
# each namespace's binary table relative to its module origin.
data = collect_data_files("winrt", includes=["**/_table.pywinrt"])
data += collect_data_files("rapidocr_onnxruntime", includes=["config.yaml", "models/*.onnx"])

# Include the license files supplied by the locked runtime wheels.
for line in (root / "requirements.txt").read_text(encoding="utf-8").splitlines():
    if "==" not in line or line.startswith("#"):
        continue
    package = line.split("==")[0]
    for entry in distribution(package).files or ():
        if entry.name.lower().startswith(("license", "copying", "notice", "thirdpartynotices")):
            if ".dist-info" in entry.parts[0]:
                data.append((str(entry.locate()), f"licenses/{package}/{entry.parent}"))

a = Analysis(
    [str(root / "desktop.py")],
    datas=data,
    hiddenimports=collect_submodules("winrt") + ["certifi"],
    excludes=["pytest", "unittest.__main__", "tkinter", "PySide6.QtTest"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True, name=name, console=False, upx=False,
    icon=str(root / "skydive_ocr_tts/gui/skydive.ico"),
)
bundle = COLLECT(exe, a.binaries, a.datas, name=name, upx=False)
for filename in ("LICENSE", "config.example.toml"):
    if (root / filename).is_file():
        copy2(root / filename, Path(DISTPATH) / name / filename)
