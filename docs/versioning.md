# Versioning

DASOS ships two version numbers on purpose. They change at different rates.

| Number | Where it lives | Meaning | Current |
|---|---|---|---|
| Application / distribution | `pyproject.toml` `version`, `dasos_desktop.__version__`, `packaging/installer.iss` `AppVersion` | The Windows product a user installs | 0.3.0 |
| Engine | `dasos_engine.__version__` | The digitizing engine (`dasos_engine`) | 0.2.0 |

Rules:
- The three application copies must match. `tests/desktop/test_versions.py` enforces this.
- The engine number changes only when `dasos_engine` behaviour changes. Phase 3 did not change the engine, so it stays at 0.2.0.
- Pattern metadata identifiers (`running-stitch/0.1.0` from the Phase 0 pipeline, `digitize/0.2.0` from the
  digitizing step) are frozen identifiers for how a pattern was produced. They are not the package version
  and are not changed, so existing pattern files keep their meaning.
