"""Save and load the internal Pattern as JSON (not a machine format)."""

from __future__ import annotations

import json
from pathlib import Path

from dasos_engine.core.types import Pattern, Stitch, StitchCommand

FORMAT = "dasos-pattern"
VERSION = 1


def pattern_to_dict(p: Pattern) -> dict:
    return {
        "format": FORMAT,
        "version": VERSION,
        "units": "0.1mm",
        "y_axis": "up",
        "thread_colors": list(p.thread_colors),
        "metadata": dict(p.metadata),
        "stitches": [[s.x, s.y, s.cmd.value] for s in p.stitches],
    }


def pattern_from_dict(d: dict) -> Pattern:
    if d.get("format") != FORMAT:
        raise ValueError("not a DASOS pattern file")
    if d.get("version") != VERSION:
        raise ValueError(f"unsupported pattern version {d.get('version')!r}")
    stitches = [Stitch(int(x), int(y), StitchCommand(c)) for x, y, c in d["stitches"]]
    return Pattern(stitches=stitches,
                   thread_colors=list(d.get("thread_colors", [])),
                   metadata=dict(d.get("metadata", {})))


def save_pattern(p: Pattern, path: str | Path) -> None:
    Path(path).write_text(json.dumps(pattern_to_dict(p), indent=2) + "\n", encoding="utf-8")


def load_pattern(path: str | Path) -> Pattern:
    return pattern_from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
