# Phase 2 plan: AI-assisted digitizing

## Architecture

    browser (mobile-first UI)
       |  POST /api/analyze   image + options + provider
       |  POST /api/apply     analysis_id + approved decisions   -> Pattern JSON
       |  POST /api/directions analysis_id + region + angle      -> hatch preview
       v
    webapp/server.py  (session cache of analyses, nothing persisted)
       v
    dasos_engine.analysis
       palette.py    thread palette, Lab colour, delta-E, nearest-thread mapping
       quantize.py   k-means colour clustering in Lab, colour merge, background detection
       features.py   regions: components, width, length, angle, gradients, fabric flags,
                     stitch-type recommendation, density, stitch-count estimate
       hatch.py      direction preview: scanlines clipped to a region at a given angle
       analyzer.py   orchestration -> AnalysisSession (plan JSON + label maps)
       providers.py  LocalCVProvider (no AI), AnthropicProvider (needs API key)
       schema.py     plan format, implemented-type list, validation of AI output
    dasos_engine.digitize.py  approved decisions -> Pattern (running stitch only,
                              COLOR_CHANGE between thread groups)

Phase 0 modules (pipeline, cli, stitches, imaging) are not modified.

## Feature status

| Feature | Source | Status |
|---|---|---|
| Region detection, colour clustering, thread mapping | local CV | works without AI |
| Width, length, angle, gradient, fine-detail flags | local CV | works without AI |
| Stitch-type recommendation (running/satin/fill/zigzag/bean) | local rules, AI can override | works without AI |
| Underlay recommendation | local rules | works without AI; not generated |
| Density and stitch-count estimate | local formulas | estimates |
| Direction arrows (local orientation) and hatch preview | local CV | works without AI |
| Semantic naming, hair/leaf/text direction judgement | AI provider | needs ANTHROPIC_API_KEY; untested live |
| Stitch generation | engine | running stitch only |

## Test plan

1. Palette: Lab conversion against known values, delta-E identity and ordering, nearest thread.
2. Quantization: clusters recover the known colours of a synthetic image; merging close clusters.
3. Regions: synthetic shapes produce expected region counts, areas, widths, angles and gradient flags.
4. Classification: thin lines to running, elongated bands to satin, big areas to fill,
   stretch-fabric rules, underlay flags, density and count formulas.
5. Hatch: scanlines stay inside the mask and respect the angle.
6. Providers: no key gives a clear unavailable status; mocked AI responses are validated,
   invalid output is rejected, and merges change only allowed fields.
7. Digitize: only running regions produce stitches; other types are reported as not implemented;
   colour changes appear between thread groups; Pattern stays valid.
8. API: analyze, apply, directions and AI status endpoints, plus error cases.
9. Regression: all 54 existing tests still pass.

## Status (end of Phase 2)

Built and tested: palette and Lab colour maths; colour clustering and background detection;
region measurement (area, width, length, principal angle, gradient, fine detail); stitch-type
rules; density and count formulas; underlay recommendation; direction flow from each region's
interior structure; hatch preview; provider abstraction with a local provider and an AI provider
that reads ANTHROPIC_API_KEY; strict validation of AI output; approved decisions to Pattern
(running stitch, colour changes between thread groups); the HTTP API; the five-step UI.

Not built: satin, fill, zigzag, bean and underlay generation; DST export (next engine phase);
live AI call (code written, untested against the service); persistence of analyses.

Verified at Phase 2 close: 127 tests pass (54 Phase 0/1 plus 73 Phase 2; the current total is in docs/phase3_final_report.md); mutation checks confirmed that the
key rule, the implemented-types rule and the AI-id rule each fail tests when broken; headless
Chrome at 393 x 852 px (Android-like emulation) and 1366 x 820 px ran the full flow with no
page or console errors.

Known limits: stitch-count estimates for running stitch exclude the extra stitch at each sharp
corner (the engine's exact count is shown after Apply). Direction "curved" is detected from
internal structure only, so smooth shading with no edges reads as uniform. The palette is
generic, not a thread chart. Mobile results come from emulation, not a physical Samsung device.
