# DASOS Digitizer (DASOS Stitch Engine)

Embroidery digitizing software. The Windows desktop application is the primary product. The digitizing
engine (`dasos_engine`) is independent of any interface and can be used from Python directly.

**Status: Phase 3 delivered (Windows desktop foundation). Windows verification is pending: the Windows
CI workflow has not been run from this build. See `docs/phase3_report.md`.**

| Area | Status |
|---|---|
| Digitizing engine: running stitch from line art | Working (Phase 0, unchanged) |
| Local colour analysis, regions, thread mapping, stitch-type recommendations | Working (Phase 2) |
| Browser preview (five-step interface, classic workflow at `/classic/`) | Working; E2E tests pass |
| Windows desktop application (PySide6): canvas, panels, undo/redo, `.dasos` projects | Working on Linux with offscreen Qt; Windows not yet verified |
| AI provider architecture (Anthropic, Gemini, OpenAI) | Architecture only. **Paid calls are disabled.** |
| Satin, fill/tatami, zigzag, bean, underlay generation | Recommended and displayed; **not generated yet** (Phase 5) |
| DST and other machine-file export | Not built (Phase 6) |
| DASOS MCP server | Not built (Phase 7) |

## Requirements

- Windows 10 version 22H2 or Windows 11, 64-bit (target platforms; not yet verified)
- Python 3.11 or newer (3.12 tested on Linux)

## Windows desktop application

```
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev,desktop]"
python -m dasos_desktop               # start the application
python -m dasos_desktop --smoke       # headless check of the core path (prints SMOKE OK)
```

Or run the full verification on your PC from the repository root:

```
powershell -ExecutionPolicy Bypass -File scripts\verify_windows.ps1
```

Results are written to `verify-results\`. Add `-Package` to also build and check the one-folder bundle.

Keyboard: Ctrl+I import, Ctrl+O open project, Ctrl+S save, Ctrl+Z / Ctrl+Y undo and redo, Ctrl+G regenerate,
F fit, Space play/pause, R reset, Delete turn a region off or on, Esc cancel analysis. Hold H or middle-drag to pan.

## Browser preview

```
python webapp/server.py --open        # http://127.0.0.1:8765/  (classic workflow: /classic/)
```

## Command line (engine)

```
dasos-engine profiles
dasos-engine running-stitch samples/simple_line_drawing.png -o out.json --width-mm 50
```

## Tests

```
python -m pytest tests/unit tests/integration tests/analysis tests/webapp    # 127 original tests
python -m pytest tests/desktop                                                 # desktop tests (offscreen Qt)
cd tests/e2e && npm ci && cd ../..
python tests/e2e/run_e2e.py                                                    # browser end-to-end (both suites)
```

Continuous integration: `.github/workflows/windows-ci.yml` runs the Python suites on Windows Server 2022 and
2025 runners, the browser suites on Linux, and the packaging job on manual runs and version tags.
GitHub-hosted Windows runners are Windows Server images, not Windows 10 or 11 client installations.

## Packaging and licensing

- `packaging/dasos.spec`: PyInstaller one-folder build. Qt stays as separate DLL files (LGPLv3 requirement).
- `packaging/installer.iss`: Inno Setup 6 installer for 64-bit Windows 10 22H2 and later.
- `packaging/check_licences.py`: fails the packaging step if a required licence file is missing or the LGPLv3 text is not the expected text.
- `licences/`: notice and third-party notices. Distribution terms are provisional until independently reviewed.

## Versions

Application 0.3.0 (installer, `pyproject.toml`, desktop); engine 0.2.0. See `docs/versioning.md`.

## Documentation

- `docs/phase3_report.md`: Phase 3 results, implemented and pending work, known limitations
- `docs/phase3_checklist.md`: Phase 3 checklist
- `docs/phase2_plan.md`: AI-assisted digitizing (Phase 2)
- `docs/architecture.md`: engine pipeline and data model (Phase 0)
- `docs/roadmap.md`: development roadmap
- `docs/versioning.md`: version numbers
- `tests/e2e/README.md`: browser end-to-end tests

## Repository layout

```
src/dasos_engine/     digitizing engine, analysis, AI provider registry (no UI code)
src/dasos_desktop/    Windows desktop application (PySide6)
webapp/               browser preview (secondary interface)
packaging/            PyInstaller spec, Inno Setup script, licence check
licences/             notices; LGPL-3.0 and GPL-3.0 texts included, with provenance in LGPL-3.0.SOURCE.txt
scripts/              verify_windows.ps1
tests/                unit, integration, analysis, webapp, desktop, e2e
samples/              sample inputs and expected outputs
```
