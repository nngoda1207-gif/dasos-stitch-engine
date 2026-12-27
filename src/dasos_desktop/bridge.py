"""Calls into the engine and analysis. The only place the desktop imports dasos_engine
analysis and digitizing functions. No Qt here, so the worker and the tests call it directly."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from dasos_engine.analysis.analyzer import AnalysisOptions, AnalysisSession, analyze
from dasos_engine.analysis.hatch import hatch_segments
from dasos_engine.analysis.palette import ThreadPalette
from dasos_engine.analysis.providers import LocalCVProvider
from dasos_engine.core.profiles import get_profile
from dasos_engine.core.serialize import pattern_to_dict
from dasos_engine.digitize import DigitizeResult, build_pattern

import dasos_engine

ENGINE_VERSION = dasos_engine.__version__  # single source of the engine version


def run_analysis(path: str | Path, options: dict) -> AnalysisSession:
    palette = None
    if options.get("palette"):
        palette = ThreadPalette(options["palette"], name="custom")
    opts = AnalysisOptions(
        target_width_mm=float(options.get("width_mm", 60.0)),
        k_colors=int(options.get("k_colors", 6)),
        profile=get_profile(options.get("profile", "cotton_stable")),
        palette=palette,
    )
    p = Path(path)
    return analyze(p, p.name, opts, provider=LocalCVProvider().describe())


def regenerate(session: AnalysisSession, decisions: dict) -> DigitizeResult:
    return build_pattern(session, decisions)


def directions(session: AnalysisSession, region_id: str, angle_deg: float, spacing_mm: float | None = None):
    region = session.region(region_id)
    spacing = spacing_mm or session.options.profile.fill_row_spacing_mm
    mask = session.comp == region.comp_id
    return hatch_segments(mask, angle_deg, spacing, session.ppm, session.height_px)


# Metadata that does not describe the stitches. Excluded from the signature:
#   analysis_id: changes on every analysis run.
#   source: the artwork's file name, which changes when the artwork is relocated or renamed.
_SIGNATURE_EXCLUDED_METADATA = {"analysis_id", "source"}


def pattern_sha256(pattern) -> str:
    """Signature of the stitch program: stitches, thread colours and deterministic metadata.
    Run-only fields and the source file name are excluded, so identical stitches give an identical signature."""
    d = pattern_to_dict(pattern)
    d["metadata"] = {k: v for k, v in d["metadata"].items() if k not in _SIGNATURE_EXCLUDED_METADATA}
    data = json.dumps(d, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def file_sha256(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
