"""Command-line entry point: `dasos-engine`."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from dasos_engine.core.profiles import BUILTIN_PROFILES, get_profile, load_profile_file
from dasos_engine.core.serialize import save_pattern
from dasos_engine.core.units import units_to_mm
from dasos_engine.pipeline import line_art_to_running_pattern


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="dasos-engine", description="DASOS Stitch Engine (Phase 0)")
    sub = p.add_subparsers(dest="command", required=True)

    rs = sub.add_parser("running-stitch", help="line-art image -> running-stitch Pattern (JSON)")
    rs.add_argument("image", type=Path)
    rs.add_argument("-o", "--out", type=Path, required=True)
    rs.add_argument("--width-mm", type=float, default=60.0, help="physical width of the image")
    rs.add_argument("--threshold", type=int, default=128)
    rs.add_argument("--profile", default="cotton_stable")
    rs.add_argument("--profile-file", type=Path, help="custom fabric profile JSON")
    rs.add_argument("--stitch-mm", type=float, help="override the profile's stitch length")
    rs.add_argument("--min-path-mm", type=float, default=0.5)

    sub.add_parser("profiles", help="list built-in fabric profiles")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "profiles":
        for name, prof in BUILTIN_PROFILES.items():
            print(f"{name} ({prof.category}): running {prof.running_stitch_mm} mm, "
                  f"row spacing {prof.fill_row_spacing_mm} mm, "
                  f"pull comp {prof.pull_compensation_mm} mm, underlay {prof.underlay}")
        return 0

    profile = load_profile_file(args.profile_file) if args.profile_file else get_profile(args.profile)
    result = line_art_to_running_pattern(
        args.image,
        profile=profile,
        target_width_mm=args.width_mm,
        threshold=args.threshold,
        stitch_length_mm=args.stitch_mm,
        min_path_mm=args.min_path_mm,
    )
    save_pattern(result.pattern, args.out)

    kinds = Counter(o.stitch_type.value for o in result.objects)
    length_mm = units_to_mm(result.pattern.sewn_length_units())
    print(f"objects: {len(result.objects)} {dict(kinds)}")
    print(f"sewn stitches: {result.pattern.stitch_count()}  sewn length: {length_mm:.1f} mm")
    for msg in result.skipped:
        print(f"skipped: {msg}")
    for v in result.violations:
        print(f"[{v.severity}] {v.code}: {v.message}")
    print(f"wrote {args.out}")
    return 1 if result.has_errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
