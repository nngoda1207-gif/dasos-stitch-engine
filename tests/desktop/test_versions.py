"""Version numbers must agree wherever they are written down."""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_application_version_is_consistent_everywhere():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    from dasos_desktop import __version__ as desktop
    iss = re.search(r'#define AppVersion "([^"]+)"', (ROOT / "packaging" / "installer.iss").read_text(encoding="utf-8"))
    assert iss, "installer.iss must define AppVersion"
    assert pyproject == desktop == iss.group(1) == "0.3.0"


def test_engine_version_is_single_sourced():
    from dasos_engine import __version__ as engine
    from dasos_desktop import bridge
    assert bridge.ENGINE_VERSION == engine == "0.2.0"


def test_versioning_document_states_both_numbers():
    text = (ROOT / "docs" / "versioning.md").read_text(encoding="utf-8")
    assert "0.3.0" in text and "0.2.0" in text
