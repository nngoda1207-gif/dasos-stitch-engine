# Phase 3 final report

Status: **complete for local work; awaiting owner acceptance.** Not accepted automatically.
Windows compatibility is **not verified**: no Windows build, installer, or Windows CI run has happened.

## 1. Results of this session (Linux, offscreen Qt, Python 3.12, PySide6 6.12.1)

| Suite | Result |
|---|---|
| Original tests: unit, integration, analysis, webapp | **127 passed**, 0 failed |
| Desktop tests: core, window, scenario, packaging, versions | **67 passed**, 0 failed |
| **Total Python tests** | **194 passed**, 0 failed, 0 skipped |
| Browser E2E: phase1 (classic workflow) | PASS, all assertions |
| Browser E2E: phase2 (five-step interface) | PASS, all assertions |
| Application smoke check, source tree | `SMOKE OK`, 5 regions, 30 stitches |
| Application smoke check, rebuilt PyInstaller one-folder bundle (built on Linux) | `SMOKE OK`, exit 0 |
| Static analysis, pyflakes, desktop code and tests | 0 findings |

The pattern signature shown by the smoke check changed from `58b98…` to `1fc30…` in this round. That is the
expected result of excluding the artwork's file name from the signature (section 3). The stitches are unchanged (30).

## 2. Requirement matrix

Key: **Verified** = an automated test or a run in this environment exercised it. **Partly** = implemented and
exercised in part. **Not verified** = implemented but not exercised, or not runnable here. **Pending** = not built.

| Requirement | Status | Evidence / note |
|---|---|---|
| PySide6 desktop application starts | Verified (offscreen) | `test_window.py`, smoke |
| Professional layout: menus, toolbar, dock panels, simulation dock, status bar | Verified (offscreen) | `test_window_has_professional_layout`; screenshots |
| Open an image through the file dialog | Verified | `test_import_menu_action_uses_the_file_dialog` |
| Reject unsupported file types | Verified | `test_import_rejects_unsupported_file_type` |
| Local analysis on a worker thread | Verified | `test_import_runs_on_worker_thread` |
| Cancel analysis (result discarded) | Verified | `test_analysis_can_be_cancelled_...` |
| Failure reported without crashing | Verified | `test_failure_is_reported_not_fatal` |
| Display the design (artwork, stitches, markers, arrows, hatch) | Verified (structure) + visual | scene counts in scenario test; screenshots |
| Edit a region (type, thread, sew state, direction) | Verified | properties tests; scenario step 4 |
| Regenerate stitches | Verified | scenario step 4 |
| Undo and redo restore the identical pattern | Verified | `test_undo_redo_restores_identical_pattern`, scenario step 5 |
| Ctrl+Z and Ctrl+Y keys | Verified | `test_ctrl_z_and_ctrl_y_keys` |
| Delete key turns a region off and undo restores it | Verified | `test_delete_key_...` |
| All listed shortcuts are registered | Verified (registration only) | `test_keyboard_shortcuts_are_registered`. Space and R are registered, not pressed by a test. |
| Save `.dasos` and reload with identical pattern | Verified | `test_project_roundtrip_is_identical`, scenario step 6 |
| Reopen project in the window | Verified | scenario step 7 |
| Arabic file names kept in the project and in the window | Verified | `test_arabic_filename_survives_save_and_load`, scenario |
| Moved artwork: user is asked to locate it, then reopens | Verified | `test_project_with_moved_artwork_asks_for_it_and_reopens` |
| Moved artwork: cancel leaves the document unchanged | Verified | `test_moved_artwork_cancel_leaves_current_document_unchanged` |
| Recent files list | Partly | stored and capped (`test_settings_roundtrip_and_recent_list`); the menu is not clicked by a test |
| Zoom with the wheel, pan with middle-drag or H, fit to design | Verified | `test_zoom_and_cursor_readouts`, `test_middle_drag_pans_the_view`; fit measured numerically |
| Simulation: play, pause, reset, speed, scrub | Verified | `test_simulation_*`, `test_simulation_drives_canvas` |
| Warning when running stitch is used on a wide region | Verified (logic) | status text in panel; visible in screenshot |
| Not-implemented stitch types are labelled and not sewn | Verified | `test_not_implemented_types_are_labelled_and_not_sewn` |
| Thread palette and analysis summary panels | Verified (structure) | scenario step 2 |
| AI providers: Anthropic, Gemini, OpenAI in one registry | Verified | `test_ai_panel_shows_three_providers_and_paid_disabled` |
| Keys are reported only as present or absent | Verified | `test_key_is_read_from_environment_and_never_echoed` (engine layer) |
| Paid AI calls are impossible in this version | Verified | `test_no_network_is_touched_by_the_ai_layer` with sockets and urllib blocked |
| Consent is recorded per session and does not enable calls | Verified | `test_ai_consent_toggle_does_not_enable_paid_calls` |
| Billing and free-tier notes do not claim limit numbers | Verified (text) | `tiers_note` and `billing_note` in the registry |
| Browser preview and classic workflow still work | Verified | both E2E suites |
| Engine algorithms unchanged in this phase; 127 original tests still pass | Verified | section 1. New in Phase 3: the `dasos_engine.ai` registry package, and the version constant read from one place. |
| PyInstaller one-folder spec; Qt libraries as separate files | Verified on Linux only | rebuilt bundle; `test_spec_is_one_folder...` |
| Installer script (Inno Setup) | **Not verified** | not compiled: needs Windows |
| Licence texts LGPL-3.0 and GPL-3.0 in the repository | Verified (checksum, two sources) | `LGPL-3.0.SOURCE.txt`; `test_repository_licence_state_is_honest` |
| LGPL text compared with gnu.org | **Pending** | gnu.org unreachable from the build environment |
| Licence checker refuses missing or placeholder text | Verified | four `test_checker_*` tests |
| Dependency inventory from installed metadata | Verified (Linux) | `licences/DEPENDENCY_INVENTORY.txt`; regenerate on Windows |
| Windows CI workflow: YAML and actionlint | Verified (static) | actionlint: no findings |
| Windows CI: Windows Server 2022 and 2025 runs | **Not verified** | not run: no GitHub access |
| Windows client 10 22H2 and 11 | **Not verified** | not tested on either system |
| `verify_windows.ps1` | **Not verified** | no PowerShell interpreter available; not parsed |
| Installer silent install, layout check, smoke, uninstall (in CI) | **Not verified** | written into the workflow; not run |
| Code signing | **Pending** | out of scope for this phase |

## 3. Corrections made in this final review

- **Pattern signature** no longer includes the artwork's file name. A relocated or renamed artwork with
  identical stitches now reproduces the same signature. Found by the relink test. A new test checks that a
  stitch change still changes the signature.
- **Relinking** moved artwork is now implemented, with a file picker. It was listed as a limitation before.
- **Static analysis** found unused imports, one unused variable, and a stray assignment in a test. All removed.
  Pyflakes reports no findings across the desktop code, the tests, the packaging scripts, and the AI registry.
- **Engine version** in the bridge is now a plain constant read from the package, not an import with an alias.

## 3a. Documentation corrections (latest review)

Documentation and comments only; no engine or program logic changed.

- The LGPL-3.0 text is in place. Packaging docs, the README, the Windows CI step name and the checker's
  docstring no longer describe it as a placeholder.
- Stale test counts in older reports are labelled as historical or updated to the current totals.
- A stale claim that Windows CI runs on "Windows 10/11 runners" was corrected to Windows Server 2022 and 2025.
- The phase-2 and roadmap entries no longer quote counts that were true at an earlier time only.

## 4. Known limitations (unchanged from the Phase 3 report, plus this review)

- Space toggles play/pause. Panning is middle-drag or H-drag (the plan's Space-to-pan clashed with this).
- Cancelled analysis finishes in the background; its result is discarded.
- Each spin-box step creates an undo entry (no merging).
- The simulation redraws the stitch layer on each step; not measured on large designs.
- Running stitch on a wide region traces only a centre line. The panel warns; it does not choose a better stitch.
- Estimated stitch counts ignore the extra stitch at sharp corners; the regenerated count is exact.
- Screenshots are offscreen renders, not captures from a Windows display.
- Windows high-DPI scaling, font rendering and keyboard focus are not checked.
- The bundle is about 331 MB on Linux, almost all Qt. The Windows size will differ.
- Thread palette is generic, not a manufacturer's chart.
- The AI provider layer shows state only; keys are not stored and no provider call exists.
- The Phase 0 pattern metadata identifiers (`running-stitch/0.1.0`) are frozen by design.

## 5. Licensing

Not legal advice; provisional until reviewed. See `docs/licence_compliance.md`. Open items:
the gnu.org comparison of the LGPL text, the Qt source-offer terms, the commercial licence choice, code
signing, and independent legal review.

## 6. What is needed to accept Phase 3

1. The owner accepts or rejects this report.
2. Windows verification, which is outside this environment: a Windows CI run on windows-2022 and
   windows-2025, a Windows 10 22H2 and Windows 11 client check, and the installer test. These are not
   prerequisites for accepting the local work, but Windows compatibility stays unverified until they happen.
