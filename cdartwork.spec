# PyInstaller-specificatie voor CD-Artwork-Scanner (map-build, daarna verpakt met Inno Setup).
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules, copy_metadata

datas = [("assets", "assets")]
datas += collect_data_files("rapidocr")          # config.yaml en de PP-OCR-modellen (.onnx)
binaries = collect_dynamic_libs("onnxruntime")
hidden = collect_submodules("rapidocr") + ["zxingcpp"]
for pkg in ("rapidocr", "onnxruntime"):
    try:
        datas += copy_metadata(pkg)
    except Exception:
        pass

a = Analysis(
    ["run_app.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    excludes=["tkinter", "matplotlib", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
              "PySide6.Qt3DCore", "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtPdf", "pytest", "torch",
              "paddle", "openvino", "tensorrt"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="CD-Artwork-Scanner",
    icon="assets/cdartwork.ico",
    console=False,
    version="version_info.txt",
)
coll = COLLECT(exe, a.binaries, a.datas, name="CD-Artwork-Scanner")
