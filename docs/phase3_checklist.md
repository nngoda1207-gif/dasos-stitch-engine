# Phase 3 checklist: Windows desktop foundation

Scope: PySide6 desktop application over the existing engine. No engine rewrite. No
stitch types beyond running. No DST/PES. No MCP. AI provider architecture only, with paid
calls disabled.

## Preparation
- [x] Install PySide6 into the project virtualenv (Linux here; Windows in CI).
- [x] Move browser E2E scripts from /tmp into tests/e2e/ with repo-relative paths.
- [x] Confirm the 127 existing tests still pass before any change.

## Desktop core
- [x] Document model: source image, analysis, approved decisions, pattern, dirty flag.
- [x] Undo/redo via QUndoStack for every decision change (type, thread, enabled, angle).
- [x] Analysis and apply run in a worker thread with a progress indicator and cancel.
- [x] Simulation model (pure Python): play, pause, reset, step, scrub, speed.
- [x] Project file (.dasos, JSON, versioned): save and reload gives an identical pattern.
- [x] Non-ASCII (Arabic) filenames kept for display and in project files.

## Canvas and workspace
- [x] Large canvas: hoop, grid, artwork frame, stitches by thread colour, start/end
      markers, jump lines, direction arrows, hatch preview.
- [x] Mouse: wheel zoom, middle-drag pan, click select, fit.
- [x] Keyboard: Ctrl+Z, Ctrl+Y, Ctrl+O, Ctrl+S, Ctrl+Shift+S, F, Space, R, Delete, Enter.
- [x] Panels: object (region) list, properties, thread palette, analysis summary, AI settings.
- [x] Menus and toolbar; status bar with counts, zoom and cursor position in mm.

## AI provider architecture (prepared, not activated)
- [x] Provider registry: Anthropic, Gemini, OpenAI behind one interface.
- [x] Each provider reports: name, model (user-selected), connection status, free-tier note,
      paid-usage warning, usage limit note.
- [x] Paid calls disabled in Phase 3: no network request is possible from the registry.
- [x] Consent gate: consent is required before any artwork could leave the machine.
- [x] Keys not stored yet (Phase 4 uses Windows Credential Manager). Only "key not set".

## Browser preview
- [x] Browser interface still runs (webapp/server.py) and passes its E2E tests.

## Windows packaging and CI (prepared)
- [x] PyInstaller one-folder spec (LGPLv3 layout: Qt DLLs as separate files).
- [x] Inno Setup script (installs licence files and notices).
- [x] GitHub Actions workflow: Windows Server 2022 and 2025 runners (not Windows 10/11 client systems), pytest + desktop tests, artifacts.
- [x] Windows verification script for the user to run later.

## Acceptance
- [x] All 127 original tests pass.
- [x] New desktop, project, AI-registry and E2E tests pass.
- [x] Screenshots of the desktop window produced by the offscreen test run.
- [x] Implemented vs pending list written at the end.

## Status at close of Phase 3
Every item above is checked except where the report lists it as pending (Windows CI has not run;
Windows 10/11 client testing and a real Windows packaged run are pending).
