# PyInstaller-specificatie voor CD-Artwork-Scanner (map-build, daarna verpakt met Inno Setup).
datas = [("assets", "assets")]
binaries = []
hidden = []

a = Analysis(
    ["run_app.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    excludes=["tkinter", "matplotlib", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
              "PySide6.Qt3DCore", "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtPdf", "pytest", "torch",
              "paddle", "openvino", "tensorrt", "rapidocr", "onnxruntime"],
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
