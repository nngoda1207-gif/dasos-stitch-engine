# PyInstaller spec: ONE-FOLDER build. Qt (PySide6) stays as separate DLL files so the LGPLv3
# requirement that users can replace the Qt libraries is met. Do not switch to one-file.
# Build from the repository root:  pyinstaller packaging/dasos.spec --noconfirm

from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent

a = Analysis(
    [str(ROOT / "src" / "dasos_desktop" / "__main__.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=[
        (str(ROOT / "samples" / "color_art.png"), "samples"),
    ],
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    # Qt modules this application does not use. Keeps the bundle smaller.
    excludes=[
        "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
        "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.QtMultimedia", "PySide6.QtCharts",
        "PySide6.QtDataVisualization", "PySide6.QtQuick3D", "PySide6.QtPdf",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="DASOS",
    debug=False,
    strip=False,
    upx=False,
    console=False,          # windowed application; --smoke output still goes to the console parent
    disable_windowed_traceback=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="DASOS",           # output: dist/DASOS/ (DASOS.exe plus separate Qt DLLs)
)
