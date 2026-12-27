"""Plan format constants and validation of AI-provided refinements.

The AI never produces geometry. It may only name regions, override a stitch-type
recommendation, suggest an angle, and add notes, for region ids that the local
analysis actually found. Anything else is rejected.
"""

from __future__ import annotations

PLAN_FORMAT = "dasos-analysis"
PLAN_VERSION = 1

# Stitch types the planner may recommend. Only IMPLEMENTED_TYPES can be generated.
RECOMMENDABLE_TYPES = ("running", "satin", "fill", "zigzag", "bean")
IMPLEMENTED_TYPES = frozenset({"running"})
UNDERLAY_TYPES = ("none", "center_run", "edge_run", "zigzag")
IMPLEMENTED_UNDERLAYS: frozenset[str] = frozenset()

MAX_AI_REGIONS = 200
MAX_NAME_LEN = 40
MAX_NOTE_LEN = 240
MAX_OBSERVATIONS = 12


class AIOutputError(ValueError):
    """The provider's answer does not match the required structure."""


def validate_ai_refinement(obj: object, known_region_ids: set[str]) -> dict:
    """Return a cleaned refinement dict or raise AIOutputError. Unknown ids are rejected."""
    if not isinstance(obj, dict):
        raise AIOutputError("AI answer is not a JSON object")
    regions_in = obj.get("regions", [])
    observations_in = obj.get("observations", [])
    if not isinstance(regions_in, list) or not isinstance(observations_in, list):
        raise AIOutputError("'regions' and 'observations' must be lists")
    if len(regions_in) > MAX_AI_REGIONS:
        raise AIOutputError("too many regions in AI answer")

    regions: dict[str, dict] = {}
    for item in regions_in:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise AIOutputError("each region needs a string 'id'")
        rid = item["id"]
        if rid not in known_region_ids:
            raise AIOutputError(f"AI referred to unknown region id {rid!r}")
        clean: dict = {}
        if "name" in item:
            if not isinstance(item["name"], str):
                raise AIOutputError("region name must be a string")
            clean["name"] = item["name"].strip()[:MAX_NAME_LEN]
        if "stitch_type" in item:
            st = item["stitch_type"]
            if st not in RECOMMENDABLE_TYPES:
                raise AIOutputError(f"stitch_type {st!r} is not one of {RECOMMENDABLE_TYPES}")
            clean["stitch_type"] = st
        if "angle_deg" in item:
            ang = item["angle_deg"]
            if isinstance(ang, bool) or not isinstance(ang, (int, float)) or not -180 <= ang <= 180:
                raise AIOutputError("angle_deg must be a number between -180 and 180")
            clean["angle_deg"] = float(ang)
        if "notes" in item:
            if not isinstance(item["notes"], str):
                raise AIOutputError("notes must be a string")
            clean["notes"] = item["notes"].strip()[:MAX_NOTE_LEN]
        regions[rid] = clean

    observations = []
    for o in observations_in[:MAX_OBSERVATIONS]:
        if not isinstance(o, str):
            raise AIOutputError("observations must be strings")
        observations.append(o.strip()[:MAX_NOTE_LEN])
    return {"regions": regions, "observations": observations}
