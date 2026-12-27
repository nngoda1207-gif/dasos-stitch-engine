# Phase 3 acceptance report

## Summary

| Item | Status |
|---|---|
| Local tests (Linux, offscreen Qt) | **Pass**: 127 original, 67 desktop, 194 total (see phase3_final_report.md) |
| Browser E2E (both suites), clean copy | **Pass** (run before the licence and packaging edits; no code under `webapp/` changed since) |
| Packaged bundle smoke test | **Pass on Linux only** (PyInstaller one-folder built here). **Not run on Windows.** |
| Windows CI (GitHub Actions, windows-2022 and windows-2025) | **Not run.** No GitHub access from the build environment. No run URL exists. |
| Windows 10 22H2 client | **Not tested.** |
| Windows 11 client | **Not tested.** |
| Windows installer build (Inno Setup) | **Not built.** |
| Windows installer smoke test (silent install, verify, run, uninstall) | **Written into CI; not run.** |
| Windows compatibility | **Not verified.** Do not describe the product as Windows-compatible until the CI jobs pass. |

## Decisions and how each is implemented

1. **Both Windows runners kept.** `tests-windows` runs on windows-2022 and windows-2025.
2. **Windows Server is distinguished from Windows client.** The workflow comment, the CI documentation
   (`docs/github_setup.md`) and this report all say that GitHub-hosted runners are Windows Server images.
   Client coverage needs a self-hosted runner or a VM, which is not set up.
3. **Official LGPL-3.0 text in the repository, not downloaded at build time.**
   - `licences/LGPL-3.0.txt`: 7651 bytes, SHA-256 `da7eabb7…4464768`.
   - Two independent GitHub-hosted copies agree word for word after whitespace normalisation: the Qt
     project copy and the SPDX licence list text.
   - **Not yet compared with gnu.org**, which the build environment cannot reach. This comparison is a
     required step before the first commercial release.
   - `licences/GPL-3.0.txt` is included because the LGPL incorporates GPL version 3 by reference.
   - Provenance and checksums: `licences/LGPL-3.0.SOURCE.txt`.
   - `packaging/check_licences.py` fails the build if the LGPL text is missing, is a placeholder, or
     does not carry the LGPL headings. The official text is now in place. A test checks the checksum of the shipped file.
   - Third-party notices and licence compliance: `licences/NOTICE.txt`, `licences/THIRD_PARTY_NOTICES.txt`,
     `licences/DEPENDENCY_INVENTORY.txt` (generated from installed package metadata by
     `packaging/inventory.py`), and `docs/licence_compliance.md`.
4. **GitHub integration.** None available in this session. See "Triggering" below.
5. **Repository changes and simplest trigger.** `docs/github_setup.md`. The repository is committed locally
   as one commit, and `dasos_stitch_engine.bundle` contains it. Pushing to GitHub starts the CI automatically.
6. **Installer not claimed.** The package job now performs a silent install, checks the layout (executable,
   separate Qt DLLs, licence files), runs the installed program's `--smoke` check, uninstalls, and checks that
   the executable is removed. **None of this has run.** It becomes evidence only when the job passes.

## Evidence obtained in this environment (Linux)

- At the time of this report: 127 original tests and 62 desktop tests, all passing. JUnit totals from the clean copy: 127 and 61 (the 62nd
  desktop test was added afterwards).
- The delivered archive, extracted into an empty folder, installed with a fresh virtualenv using the
  workflow's commands, passes the same suites and the smoke check.
- `actionlint` reports no errors on `.github/workflows/windows-ci.yml`. The YAML parses. A script confirmed that
  every step writing to `results/` runs after the step that creates it.
- The PyInstaller bundle built on Linux contains the Qt libraries as separate files and passes its smoke check.

## Not evidence of Windows behaviour

- actionlint does not check PowerShell. **No PowerShell interpreter is available here**, so the PowerShell in the
  workflow (`New-Item`, `Start-Process`, the installer test) and in `scripts/verify_windows.ps1` has not been
  parsed or run. Treat it as untested until the CI job runs it.
- The Inno Setup script has not been compiled.
- The Windows executable has not been built or run.

## Triggering the Windows CI

- **Automatic:** a push to `main` or `master` runs tests-windows (both runners) and the E2E job.
- **Manual:** Actions tab, "Windows CI", "Run workflow". The packaging job runs after tests-windows passes.
- **Access:** none from this environment. Use `docs/github_setup.md`. Option A (push from any computer with git)
  is the quickest. There is no reliable phone-only path, because dot-folders such as `.github/` are hard to upload
  from a phone.

## Results to report once the runs exist

For each run: the run URL; for each job, pass or fail with the failing step; the JUnit totals from
`results-windows-2022` and `results-windows-2025`; the installer SHA-256 from the packaging log; and the
`SMOKE OK` line from `smoke-installed.txt`. Until those are available, every Windows claim above stays unverified.

## Remaining decisions for the owner

- Whether a self-hosted Windows 10 22H2 and Windows 11 runner is wanted for real client testing.
- Commercial distribution route: LGPL with one-folder packaging, or a Qt commercial licence.
- Code signing certificate.
- Independent legal review of `docs/licence_compliance.md` and the LGPL obligations.
- Commit author identity (the local commit currently has a placeholder name and address).
