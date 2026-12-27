"""Application entry point.

  python -m dasos_desktop           start the desktop application
  python -m dasos_desktop --smoke   headless check used by packaging and CI: loads Qt, runs the
                                    real analysis and stitch generation on the bundled sample,
                                    prints one result line and exits 0 on success.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication


def resource_dir() -> Path:
    """Where bundled resources live: next to the package in development, inside the bundle when frozen."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parents[2]


def sample_image() -> Path:
    return resource_dir() / "samples" / "color_art.png"


def smoke(log_path: str | None = None) -> int:
    """Headless verification of the application's core path. Returns 0 on success.
    The result line is printed and, if log_path is given, also written to that file. The
    packaged app is a windowed executable, so its console output is not visible: use the log."""
    from dasos_desktop import bridge
    from dasos_desktop.document import Document
    from dasos_engine import __version__ as engine_version
    from dasos_desktop import __version__ as app_version
    from PySide6 import __version__ as pyside_version
    QApplication.instance() or QApplication(sys.argv[:1])
    image = sample_image()
    if not image.exists():
        print(f"SMOKE FAIL: sample not found at {image}")
        return 2
    session = bridge.run_analysis(image, {"width_mm": 60.0})
    doc = Document()
    doc.attach_analysis(image, session)
    result = doc.regenerate()
    stitches = result.pattern.stitch_count()
    ok = stitches > 0 and len(doc.region_ids) > 0 and not result.has_errors
    line = (f"SMOKE {'OK' if ok else 'FAIL'} app={app_version} engine={engine_version} "
            f"pyside={pyside_version} regions={len(doc.region_ids)} stitches={stitches} "
            f"sha256={doc.pattern_sha256()[:16]}")
    print(line)
    if log_path:
        Path(log_path).write_text(line + "\n", encoding="utf-8")
    return 0 if ok else 3


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if "--smoke" in args:
        log = None
        if "--smoke-log" in args:
            i = args.index("--smoke-log")
            log = args[i + 1] if i + 1 < len(args) else None
        return smoke(log)
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication.instance() or QApplication(sys.argv if argv is None else argv)
    app.setApplicationName("DASOS Digitizer")
    app.setOrganizationName("DASOS")
    from dasos_desktop.main_window import MainWindow
    win = MainWindow()
    win.show()
    return app.exec()
