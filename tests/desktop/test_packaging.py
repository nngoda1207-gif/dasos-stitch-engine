"""Packaging and infrastructure checks. These verify the files and the logic that the Windows
build depends on. They do not build the Windows executable: that runs in CI or verify_windows.ps1."""

import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_checker():
    spec = importlib.util.spec_from_file_location("check_licences", ROOT / "packaging" / "check_licences.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


LGPL_LIKE = ("GNU LESSER GENERAL PUBLIC LICENSE\n                       Version 3, 29 June 2007\n" + "text " * 50)


def _licence_dir(tmp_path, lgpl_text):
    d = tmp_path / "licences"
    d.mkdir()
    (d / "NOTICE.txt").write_text("notice", encoding="utf-8")
    (d / "THIRD_PARTY_NOTICES.txt").write_text("third", encoding="utf-8")
    (d / "LGPL-3.0.txt").write_text(lgpl_text, encoding="utf-8")
    (d / "GPL-3.0.txt").write_text("GNU GENERAL PUBLIC LICENSE\n" + "text " * 20, encoding="utf-8")
    (d / "DEPENDENCY_INVENTORY.txt").write_text("inventory", encoding="utf-8")
    return d


def test_checker_accepts_complete_licence_material(tmp_path):
    chk = _load_checker()
    assert chk.problems(_licence_dir(tmp_path, LGPL_LIKE)) == []


def test_checker_refuses_the_placeholder(tmp_path):
    chk = _load_checker()
    found = chk.problems(_licence_dir(tmp_path, "PLACEHOLDER: insert the official text"))
    assert any("placeholder" in f for f in found)


def test_checker_refuses_text_that_is_not_the_licence(tmp_path):
    chk = _load_checker()
    found = chk.problems(_licence_dir(tmp_path, "My own summary of the licence, paraphrased."))
    assert any("does not look like the official LGPLv3" in f for f in found)


def test_checker_reports_missing_files(tmp_path):
    chk = _load_checker()
    d = _licence_dir(tmp_path, LGPL_LIKE)
    (d / "NOTICE.txt").unlink()
    assert any("missing: NOTICE.txt" in f for f in chk.problems(d))


def test_checker_requires_gpl_text_and_inventory(tmp_path):
    chk = _load_checker()
    d = _licence_dir(tmp_path, LGPL_LIKE)
    (d / "GPL-3.0.txt").unlink()
    (d / "DEPENDENCY_INVENTORY.txt").unlink()
    found = chk.problems(d)
    assert any("GPL-3.0.txt" in f for f in found) and any("DEPENDENCY_INVENTORY.txt" in f for f in found)


def test_repository_licence_state_is_honest():
    """The repository must not claim the LGPL text is in place while it is still the placeholder."""
    chk = _load_checker()
    text = (ROOT / "licences" / "LGPL-3.0.txt").read_text(encoding="utf-8")
    if "PLACEHOLDER" in text:
        assert any("placeholder" in f for f in chk.problems())
    else:
        assert chk.problems() == []
    # The shipped LGPL text must be the verified copy, not an edited one.
    import hashlib
    assert hashlib.sha256(text.encode("utf-8")).hexdigest() == "da7eabb7bafdf7d3ae5e9f223aa5bdc1eece45ac569dc21b3b037520b4464768"


def test_spec_is_one_folder_so_qt_dlls_stay_separate():
    spec = (ROOT / "packaging" / "dasos.spec").read_text(encoding="utf-8")
    assert "exclude_binaries=True" in spec
    assert "COLLECT(" in spec
    assert not re.search(r"onefile", spec, re.IGNORECASE)


def test_installer_targets_win10_22h2_and_x64():
    iss = (ROOT / "packaging" / "installer.iss").read_text(encoding="utf-8")
    assert "MinVersion=10.0.19045" in iss          # Windows 10 version 22H2 build number
    assert "x64compatible" in iss and "ArchitecturesInstallIn64BitMode" in iss
    assert "licences" in iss                       # licence files are installed beside the app
    assert "--smoke" in iss                        # installed app is checked before setup finishes


def test_workflow_runs_windows_tests_and_tags_the_windows_matrix():
    wf = (ROOT / ".github" / "workflows" / "windows-ci.yml").read_text(encoding="utf-8")
    assert "windows-2022" in wf and "windows-2025" in wf
    assert "pytest tests/desktop" in wf and "--smoke" in wf
    assert "packaging\\dasos.spec" in wf and "ISCC.exe" in wf
    assert "Windows Server" in wf                  # honest about what the runners are


def test_verify_script_exists_and_judges_steps_by_exit_code():
    ps1 = (ROOT / "scripts" / "verify_windows.ps1").read_text(encoding="utf-8")
    assert "exit 0" in ps1 and "exit 1" in ps1
    assert "LASTEXITCODE" in ps1
    assert "SKIP" in ps1                           # a skipped step is reported as SKIP, not PASS


def test_smoke_log_is_written_for_windowed_builds(tmp_path):
    from dasos_desktop.app import smoke
    log = tmp_path / "smoke.txt"
    assert smoke(str(log)) == 0
    assert log.read_text(encoding="utf-8").startswith("SMOKE OK")
