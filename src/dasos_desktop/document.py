"""Design document: source image, analysis, approved decisions and the generated pattern.
Qt-free. The UI changes it only through undoable commands (see commands.py)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from dasos_engine.analysis.analyzer import AnalysisSession
from dasos_engine.digitize import DigitizeResult, RegionDecision, build_pattern, parse_decisions

from dasos_desktop import bridge

EDITABLE_FIELDS = ("enabled", "thread_index", "stitch_type", "angle_deg")


@dataclass
class AnalysisOptionsDoc:
    width_mm: float = 60.0
    k_colors: int = 6
    profile: str = "cotton_stable"
    palette: list[dict] | None = None

    def to_dict(self) -> dict:
        return {"width_mm": self.width_mm, "k_colors": self.k_colors,
                "profile": self.profile, "palette": self.palette}


@dataclass
class Document:
    path: Path | None = None           # the .dasos project file, if saved
    image_path: Path | None = None     # the source artwork
    name: str = "Untitled"
    options: AnalysisOptionsDoc = field(default_factory=AnalysisOptionsDoc)
    session: AnalysisSession | None = None
    decisions: dict[str, RegionDecision] = field(default_factory=dict)
    result: DigitizeResult | None = None
    source_sha256: str | None = None
    saved_pattern_sha256: str | None = None
    dirty: bool = False

    # ----- analysis -----
    def attach_analysis(self, image_path: Path, session: AnalysisSession) -> None:
        self.image_path = Path(image_path)
        self.name = self.image_path.name
        self.session = session
        self.decisions = {
            r.rid: RegionDecision(region_id=r.rid, enabled=True, thread_index=r.thread_index,
                                  stitch_type=r.rec["stitch_type"], angle_deg=r.angle_deg)
            for r in session.regions
        }
        self.result = None
        self.source_sha256 = bridge.file_sha256(image_path)
        self.dirty = True

    @property
    def region_ids(self) -> list[str]:
        return [r.rid for r in self.session.regions] if self.session else []

    def region(self, rid: str):
        return self.session.region(rid)

    # ----- decisions -----
    def get_field(self, rid: str, name: str):
        if name not in EDITABLE_FIELDS:
            raise KeyError(name)
        return getattr(self.decisions[rid], name)

    def set_field(self, rid: str, name: str, value) -> None:
        if name not in EDITABLE_FIELDS:
            raise KeyError(name)
        # Validate with the same rules the browser API uses.
        parse_decisions([{"region_id": rid, name: value}], self.session)
        setattr(self.decisions[rid], name, value)
        self.dirty = True

    def decisions_list(self) -> list[dict]:
        out = []
        for rid in self.region_ids:
            d = self.decisions[rid]
            out.append({"region_id": rid, "enabled": d.enabled, "thread_index": d.thread_index,
                        "stitch_type": d.stitch_type, "angle_deg": d.angle_deg})
        return out

    # ----- generation -----
    def regenerate(self) -> DigitizeResult | None:
        if self.session is None:
            return None
        self.result = build_pattern(self.session, self.decisions)
        return self.result

    def pattern_sha256(self) -> str | None:
        return bridge.pattern_sha256(self.result.pattern) if self.result else None

    def stats(self) -> dict:
        if not self.result:
            return {}
        p = self.result.pattern
        from dasos_engine.core.types import StitchCommand
        from dasos_engine.core.units import units_to_mm
        return {
            "stitches": p.stitch_count(),
            "sewn_mm": round(units_to_mm(p.sewn_length_units()), 1),
            "jumps": sum(1 for s in p.stitches if s.cmd is StitchCommand.JUMP),
            "colour_changes": sum(1 for s in p.stitches if s.cmd is StitchCommand.COLOR_CHANGE),
            "threads": list(p.thread_colors),
            "errors": [v for v in self.result.violations if v.severity == "error"],
            "warnings": [v for v in self.result.violations if v.severity == "warning"],
        }
