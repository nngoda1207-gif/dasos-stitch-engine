# Architecture

## Pipeline

    image (PNG/JPG)
      -> imaging.loader      ink mask + physical scale (px per mm)
      -> imaging.skeleton    skeleton, traced into paths (every pixel covered once)
      -> shapes.classify     recommends a stitch type per object from measured width
      -> objects             EmbroideryObject: geometry (mm), stitch type, editable parameters
      -> sequencing.order    greedy nearest-neighbour order, either direction
      -> stitches.running    corner-preserving resampling -> JUMP / NORMAL / TRIM
      -> core.constraints    validation: hoop, max/min stitch, jump, stitch count
      -> Pattern (internal JSON)
      -> [next] export.dst, export.pes
      -> [later] simulation

Stages communicate through plain data. The engine does not import web code.

## Conventions

| Quantity | Unit | Axis | Origin |
|---|---|---|---|
| EmbroideryObject geometry | float mm | Y up | design-local |
| Pattern stitches | int, 0.1 mm | Y up | hoop bottom-left |

The design is centered in the hoop after stitching. The raster Y flip happens once,
in `pipeline.extract_objects`.

## Stitch commands

- `JUMP`: move to a position with the needle up.
- `NORMAL`: sew from the previous position to this one.
- `TRIM`: zero-length marker. Cut the thread here, before the next move.
- `COLOR_CHANGE`: reserved, not used yet.
- `END`: end of design.

## Required improvements: status

1. **Bezier support.** `core.geometry.cubic_bezier_points` and `flatten_bezier_path`
   are implemented and tested. Lettering and vector input do not use them yet.
   Status: partial.

2. **Object editor.** `EmbroideryObject` holds the editable parameters (stitch type,
   stitch length, row spacing, angle, compensation, underlay, color). `None` means
   "use the fabric profile default". `with_changes` returns an edited copy.
   The `ObjectEditor` (undo, validation on edit, batch edits) is not built.
   Status: data model done, editor not built.

3. **Stitch simulation.** Not started. It must read the final `Pattern` in sewing
   order and must never change it. `tools/preview_pattern.py` is a static developer
   preview only, not the simulator.
   Status: not started.

4. **Machine constraint validation.** `core.constraints.validate_pattern` checks hoop
   bounds (error), stitch count (error), stitch longer than the max (error), stitch
   shorter than the min (warning), and jumps longer than the max (warning, export
   must split). Limits are a generic DST-style set and must be checked against each
   target machine.
   Status: done for the running-stitch slice.

5. **Classification separate from generation.** `shapes.classify.recommend_stitch_type`
   only recommends a type from measured width (below 1.2 mm running, 1.2 to 7 mm
   satin, above 7 mm fill). `stitches.running` generates stitches from objects and does
   not classify. The user can override the recommendation.
   Status: done.

6. **Skeleton and filled regions.** Skeleton tracing for line art is implemented.
   Filled-region geometry (polygons with holes, for fill and satin input) is not
   implemented. `EmbroideryObject.geometry` is a list of polylines, so polygons with
   holes need a new geometry type before fill can be built.
   Status: skeleton path done; filled regions planned.

7. **Fabric profiles.** `core.profiles.FabricProfile` holds configurable values. Built-in
   profiles: `cotton_stable` (woven, stable) and `hoodie_fleece_stretch` (knit,
   stretch: longer stitches, heavier edge underlay, cut-away stabilizer). Custom
   profiles load from JSON. All values are starting estimates to confirm on a swatch.
   Status: done.

## Known technical decisions

- **Corner-preserving resampling.** Arc-length resampling alone cut sharp corners
  by up to 1.5 mm, because a stitch could fall on a chord crossing a corner. Now the
  path is simplified with Douglas-Peucker (tolerance 0.1 mm), points turning more than
  35 degrees are corners, and each run between corners is resampled. This was found
  by inspecting the output and is covered by a test.
- **4-connected-first tracing.** Following diagonal neighbours first skipped corner
  pixels on closed rings and left orphan pixels. Found by a failing test and fixed.
- **Skeletonization** comes from scikit-image (standard library routine). The tracing,
  classification, resampling and sequencing are project code.
