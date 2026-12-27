# Roadmap

Each milestone ships working code, automated tests, a sample input, expected output,
and a written account of what works and what does not.

| Phase | Scope | Status |
|---|---|---|
| 0. Setup | Packaging, core types, units, profiles, constraints, CLI, test harness, docs | Done |
| 1. Running stitch slice | Line-art PNG -> centerline -> corner-preserving running stitch -> Pattern | Done for simple line art; junction handling and staircase edges still need work |
| 2. DST export | DST encoder, jump splitting, end codes; read-back check with pyembroidery | Next |
| 3. Satin | Spine sampling, width estimate, satin columns | Not started |
| 4. Tatami fill | Filled-region geometry, scanlines, angle, row spacing, brick offset | Not started |
| 5. Underlay and pull compensation | Center-run, edge-run, zigzag; compensation applied per fabric profile | Not started |
| 6. Multiple colors | Palette quantization, object-to-color, color changes | Not started |
| 7. Sequencing | Better travel optimization and trim logic | Greedy version done |
| 8. Auto digitizing | Classification defaults, SVG input, Bezier lettering | Classification done |
| 9. PES export | PES encoder and thread table | Not started |
| 10. Simulation | Stitch-order playback that reads the Pattern | Not started |
| Phase 2: AI-assisted digitizing | Local analysis, AI provider (untested live), plan review, edit, five-step UI | Done; satin/fill/underlay not generated |
| Phase 3: Windows desktop foundation | PySide6 app, undo, .dasos projects, canvas, AI provider registry (paid calls off), packaging files, Windows CI | Code done; Windows verification pending |
| Visual preview | Browser workspace on the real engine: import, generate, canvas, simulation, properties | Done for running stitch |
| 11. Hardening | Golden tests, fuzzing, error messages | Not started |

Validation gates before any file is called production-ready:
- read-back with pyembroidery (test reference only, after license check),
- opening the file in commercial software,
- stitch-out on a real machine, photographed.
