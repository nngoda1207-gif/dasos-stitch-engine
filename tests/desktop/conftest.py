"""Desktop test setup. Qt runs offscreen, so these tests need no display and run on CI."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = Path(os.environ.get("DASOS_TEST_ARTIFACTS", ROOT / "tests" / "desktop" / "artifacts"))
ARTIFACTS.mkdir(parents=True, exist_ok=True)
SAMPLE = ROOT / "samples" / "color_art.png"


def pytest_configure(config):
    config.addinivalue_line("markers", "qt: needs a Qt application")


import pytest  # noqa: E402


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("DASOS_CONFIG_DIR", str(tmp_path / "config"))
    from dasos_desktop.main_window import MainWindow
    # Tests answer the close prompt explicitly, so teardown never waits on a modal dialog.
    w = MainWindow(confirm_close=lambda parent: "discard")
    w.show()
    qapp.processEvents()
    yield w
    w.wait_for_tasks()
    w.close()
