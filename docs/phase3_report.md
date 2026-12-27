# Phase 3 report: Windows desktop foundation

## Windows CI: status

**No GitHub Actions run exists yet, and no Windows result has been obtained.** This build was produced
in a Linux sandbox that cannot reach GitHub. The workflow has been validated as far as possible
locally:

- YAML parses; `actionlint` reports no errors.
- Every step that writes into `results/` comes after the step that creates the folder (checked by script).
- The Python test steps were run in a clean copy of the delivered ZIP with a fresh virtualenv, using the
  workflow's exact commands. They produced JUnit XML (at that time): original 127 tests, 0 failures; desktop 61 tests, 0 failures. The current desktop total is 67; see docs/phase3_final_report.md.

These are Linux results. They are not Windows results. Windows compatibility is **not verified** until the
`tests-windows` jobs for `windows-2022` and `windows-2025` pass on GitHub.

## Verdict
The desktop application works on Linux with offscreen Qt. The browser preview still passes its
tests. The Windows build, installer and CI have **not been run on Windows**. Nothing here claims
Windows compatibility until the Windows CI workflow runs green.

## Test results (this build, Linux, offscreen Qt, PySide6 6.12.1, Python 3.12)

| Suite | Result |
|---|---|
| Original tests (unit 30, integration 9, analysis 57, webapp 31) | **127 passed**, 0 failed |
| Desktop tests (core, window, scenario, packaging, versions) | **67 passed**, 0 failed (see phase3_final_report.md) |
| All Python tests together (at the time of this report) | **188 passed**, 0 failed. Current total: 194; see docs/phase3_final_report.md. |
| Browser E2E: phase1 preview (classic workflow) | PASS, all assertions |
| Browser E2E: phase2 flow (five-step interface) | PASS, all assertions |
| Packaged bundle smoke (PyInstaller one-folder, built on Linux) | SMOKE OK, exit 0 |
| Clean checkout: extracted ZIP, new virtualenv, `pip install -e .[dev,desktop]` (at that time) | original 127 passed, desktop 61 passed, smoke OK, E2E both PASS |

No test was skipped, weakened or removed to reach these numbers.

## Step 1 fixes
- `panels.py`: `r.area_mm2` was read from the region, but the measurement lives on `r.m`.
  Fixed.
- **Undo/redo hang, root cause:** a test ended with unsaved changes, and the fixture closed the
  window. `closeEvent` then opened a modal "Save changes?" dialog, which nothing can dismiss in
  offscreen mode. The test body had passed; the process blocked in teardown. Fix: the close
  question is now an injected function. The app uses a real dialog; tests answer it explicitly.
  A new test checks that Cancel keeps the window open.
- Found while investigating: a test asserted `... != "fill" or True`, which can never fail. Replaced
  with a real check that undo restores the original type.
- Found during teardown: a title update ran on a destroyed undo stack. Guarded.

## Step 3: desktop functionality, checked by `test_scenario_phase3.py`
1. Open an image: Arabic filename `تصميم دَاسُوس.png`; regions listed; analysis panel filled.
2. Local analysis: runs on a worker thread; provider reported as "Local image analysis (no AI model)".
3. Display: scene contains the artwork pixmap and stitch paths.
4. Edit and regenerate: changing Region 2 to running stitch increases the stitch count.
5. Undo and redo: restore the exact pattern signature.
6. Save and reload `.dasos` with an Arabic name: reloaded pattern signature is identical.
7. Reopen in the window: same design, status bar reports identical.

Screenshots (`tests/desktop/artifacts/`, included in the ZIP): `windows_main_window.png`, `windows_canvas.png`,
`windows_properties.png`, `scenario_1_imported_analysed.png`, `scenario_2_edited_regenerated.png`,
`scenario_3_reopened_project.png`. These are offscreen renders, not Windows screen captures.

## Bugs found and fixed during the final pass
- Fit compounded scale on refit (`fitInView` is relative). Now resets the transform first.
- "Fit to screen" included the whole hoop, leaving the design small. Now fits the design.
- Scrollbars removed from the canvas; pan and zoom are mouse-driven.
- Undo toolbar label truncated ("Un...02"). Plain Undo/Redo buttons; detail in the tooltip.
- Running stitch on a wide region silently traced only a centre line. The properties panel now warns.
- Engine version string said 0.1.0 while the engine is 0.2.0. Corrected.
- Browser E2E scripts had no assertions and one stale target. Assertions added; Phase 1 workflow restored at `/classic/`.
- Phone layout: the fixed bottom bar covered the analysis button. Reserved space. Found by E2E.

## Implemented in Phase 3
- PySide6 desktop application with menus, toolbar, five dock panels (Regions, Properties, Thread
  palette, Analysis, AI providers), a simulation dock and a status bar.
- Large canvas: hoop, grid, artwork frame, stitch paths coloured by thread group, jump lines,
  start and end markers, direction arrows, hatch preview of a region at a chosen angle.
- Mouse: wheel zoom about the cursor, middle-drag pan, hold H and drag to pan, fit to design.
- Keyboard: Ctrl+I, Ctrl+O, Ctrl+S, Ctrl+Shift+S, Ctrl+E, Ctrl+Z, Ctrl+Y, Ctrl+G, F5, F, Space,
  R, Delete, Escape, Ctrl+Shift+A/H/D, Ctrl+Q.
- Undo/redo for every region edit (stitch type, thread, sew state, direction).
- Analysis and project loading on a worker thread; cancel; progress indicator.
- Simulation: play, pause, reset, speed, scrub, counter; drives the canvas.
- `.dasos` project files: versioned JSON, UTF-8, Arabic names kept; reload verifies the pattern signature.
- Analysis settings dialog; recent files; settings stored in `%APPDATA%\DASOS` on Windows.
- AI provider architecture: Anthropic, Gemini and OpenAI registry; key presence reported, never the
  value; billing and free-tier notes; per-session consent recording; **paid calls disabled** by a
  constant and a gateway that raises before any network activity. Tests block sockets and urllib
  while the AI layer is exercised.
- Stitch pattern export as JSON (the engine's internal format, not a machine file).
- Browser E2E tests moved into `tests/e2e/` with assertions and a runner.
- Packaging: PyInstaller one-folder spec (Qt DLLs remain separate files), Inno Setup script
  (64-bit, Windows 10 22H2 minimum build 19045, installs licence files beside the app, runs the smoke
  check at the end of setup), `--smoke` and `--smoke-log` for headless verification.
- Licence material: NOTICE, third-party notices, the LGPL-3.0 and GPL-3.0 texts (checksum-verified
  against two GitHub-hosted copies), the dependency inventory, and `check_licences.py`, which fails if a
  required file is missing or the LGPL text is not the expected text.
- GitHub Actions: Windows tests on windows-2022 and windows-2025; Linux E2E job; Windows packaging
  job on manual run or version tag.
- `scripts/verify_windows.ps1` for the user to run on a PC: venv, install, all test suites, smoke,
  optional E2E and packaging. Judges each step by exit code; skipped steps are reported as SKIP.

## Pending (not done in Phase 3)
- **Windows CI has not run** (no GitHub access from the build environment). Its first green run is the first real evidence of Windows support.
- Windows 10 22H2 and Windows 11 client testing. GitHub-hosted runners are Windows Server images.
  Client coverage needs a self-hosted Windows runner or a Windows VM.
- The packaged build has been built and smoke-tested on Linux only. Not on Windows.
- Inno Setup script has not been compiled (requires Windows).
- Official LGPLv3 text: included in `licences/LGPL-3.0.txt`. Still pending: comparison with the gnu.org copy, which was unreachable from the build environment.
- Third-party licence versions in `THIRD_PARTY_NOTICES.txt` need checking against installed metadata.
- Code signing. Without it, Windows SmartScreen warns on first run.
- Stitch types beyond running stitch (Phase 5), DST and other machine formats (Phase 6), AI paid
  calls and key storage in Windows Credential Manager (Phase 4), DASOS MCP server (Phase 7).
- Persistence of undo history across sessions (not required; not implemented).

## Known limitations
- Space plays and pauses the simulation. The plan had Space for panning; it conflicts, so panning is
  middle-drag or H-drag.
- Cancel discards the result. The engine's analysis cannot be interrupted, so the work finishes in the background.
- Each spin-box step creates an undo entry (no merging yet).
- The simulation redraws the stitch layer on each step. Not measured on large designs.
- Running stitch on a region wider than 1.2 mm sews only its centre line. The UI warns; it does not
  choose a better stitch type automatically.
- Estimated stitch counts ignore the extra stitch at sharp corners; exact counts appear after regeneration.
- The PyInstaller bundle is about 331 MB on Linux, almost all Qt. Windows size will differ; excludes are untuned.
- Thread palette is generic, not a manufacturer's thread chart.
- High-DPI scaling, font rendering and keyboard focus behaviour on Windows are unverified.
- AI key storage and provider calls are not implemented; the status panel reports state only.
