"""Project files (.dasos): versioned JSON. Stores the source reference, analysis options and
approved decisions, not the engine's output. Loading re-runs the (deterministic) analysis and
checks that the regenerated pattern matches the one recorded at save time."""

from __future__ import annotations

import json
from pathlib import Path

from dasos_desktop import bridge
from dasos_desktop.document import AnalysisOptionsDoc, Document

PROJECT_FORMAT = "dasos-project"
PROJECT_VERSION = 1


class ProjectError(ValueError):
    pass


def save_project(doc: Document, path: str | Path) -> dict:
    if doc.session is None or doc.image_path is None:
        raise ProjectError("nothing to save: import an image first")
    if doc.result is None:
        doc.regenerate()
    data = {
        "format": PROJECT_FORMAT,
        "version": PROJECT_VERSION,
        "app": "DASOS Digitizer",
        "engine": bridge.ENGINE_VERSION,
        "source": {"name": doc.image_path.name, "path": str(doc.image_path),
                   "sha256": doc.source_sha256},
        "options": doc.options.to_dict(),
        "decisions": doc.decisions_list(),
        "pattern_sha256": doc.pattern_sha256(),
    }
    p = Path(path)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    doc.path = p
    doc.saved_pattern_sha256 = data["pattern_sha256"]
    doc.dirty = False
    return data


def read_project(path: str | Path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ProjectError(f"cannot read project: {exc}") from None
    if data.get("format") != PROJECT_FORMAT:
        raise ProjectError("not a DASOS project file")
    if data.get("version") != PROJECT_VERSION:
        raise ProjectError(f"unsupported project version {data.get('version')!r}")
    return data


def load_project(path: str | Path, image_path: str | Path | None = None) -> tuple[Document, dict]:
    """Returns (document, report). `image_path` overrides the recorded source location, for when
    the artwork has been moved. report['source_changed'] is True if the bytes differ."""
    data = read_project(path)
    src = data["source"]
    img = Path(image_path) if image_path else Path(src["path"])
    if not img.exists():
        raise FileNotFoundError(f"artwork not found: {img}")
    options = data["options"]
    session = bridge.run_analysis(img, options)
    doc = Document(options=AnalysisOptionsDoc(width_mm=options["width_mm"], k_colors=options["k_colors"],
                                              profile=options["profile"], palette=options.get("palette")))
    doc.attach_analysis(img, session)
    applied = 0
    for item in data.get("decisions", []):
        rid = item.get("region_id")
        if rid not in doc.decisions:
            continue
        for name in ("enabled", "thread_index", "stitch_type", "angle_deg"):
            if name in item:
                doc.set_field(rid, name, item[name])
                applied += 1
    doc.regenerate()
    doc.path = Path(path)
    doc.saved_pattern_sha256 = data.get("pattern_sha256")
    doc.dirty = False
    report = {
        "source_changed": doc.source_sha256 != src.get("sha256"),
        "pattern_identical": (doc.pattern_sha256() == data.get("pattern_sha256")),
        "decisions_applied": applied,
    }
    return doc, report
