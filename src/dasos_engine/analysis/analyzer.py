"""Orchestrates local analysis: image -> colour clusters -> regions -> recommendations -> plan.

The result is an AnalysisSession that keeps the label map, so the approved plan can later be
turned into stitches without re-analysing. Only the plan (JSON) leaves the server.
"""

from __future__ import annotations

import io
import math
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from dasos_engine.analysis import features as F
from dasos_engine.analysis.palette import DELTA_E_ACCURATE, ThreadPalette, delta_e, rgb_to_hex, srgb_to_lab
from dasos_engine.analysis.quantize import detect_background, kmeans_lab, merge_close
from dasos_engine.analysis.schema import (IMPLEMENTED_TYPES, PLAN_FORMAT, PLAN_VERSION,
                                          validate_ai_refinement)
from dasos_engine.core.profiles import FabricProfile

LOCAL_LABEL = "Local image analysis (no AI model)"


@dataclass
class AnalysisOptions:
    target_width_mm: float = 60.0
    k_colors: int = 6
    profile: FabricProfile | None = None
    palette: ThreadPalette | None = None
    max_dim: int = 900
    min_region_mm2: float = F.MIN_REGION_MM2

    def resolved(self) -> "AnalysisOptions":
        from dasos_engine.core.profiles import get_profile
        return AnalysisOptions(
            target_width_mm=self.target_width_mm,
            k_colors=max(1, min(12, int(self.k_colors))),
            profile=self.profile or get_profile("cotton_stable"),
            palette=self.palette or ThreadPalette(),
            max_dim=self.max_dim,
            min_region_mm2=self.min_region_mm2,
        )


@dataclass
class Region:
    rid: str
    comp_id: int
    cluster_id: int
    m: F.RegionMeasure
    rec: dict
    underlay: dict
    density: dict
    count: int
    thread_index: int
    thread_name: str
    thread_hex: str
    thread_delta_e: float
    accurate: bool
    angle_deg: float
    flow: list[dict]
    direction_mode: str
    name: str
    warnings: list[dict] = field(default_factory=list)
    ai: dict | None = None

    @property
    def implemented(self) -> bool:
        return self.rec["stitch_type"] in IMPLEMENTED_TYPES


@dataclass
class AnalysisSession:
    analysis_id: str
    filename: str
    plan: dict
    comp: np.ndarray
    ppm: float
    height_px: int
    width_px: int
    regions: list[Region]
    options: AnalysisOptions
    global_warnings: list[dict]
    observations: list[str]
    provider: dict

    def region(self, rid: str) -> Region:
        for r in self.regions:
            if r.rid == rid:
                return r
        raise KeyError(rid)


def _load_rgb(src, max_dim: int) -> tuple[np.ndarray, int, int]:
    img = Image.open(src)
    img.load()
    if img.mode in ("RGBA", "LA") or "transparency" in img.info:
        rgba = img.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        img = Image.alpha_composite(bg, rgba)
    img = img.convert("RGB")
    w, h = img.size
    if max(w, h) > max_dim:
        scale = max_dim / max(w, h)
        img = img.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.Resampling.LANCZOS)
    arr = np.asarray(img, dtype=float)
    return arr, w, h


def _flow_field(gray: np.ndarray, mask: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Structure tensor: returns (flow angle in design degrees, coherence 0..1).
    If a mask is given, pixels outside it take the mean value inside, so only the
    region's own internal structure produces orientation."""
    if mask is not None:
        gray = gray.copy()
        gray[~mask] = gray[mask].mean() if mask.any() else 0.0
    gx = ndimage.sobel(gray, axis=1)
    gy = ndimage.sobel(gray, axis=0)
    jxx = ndimage.gaussian_filter(gx * gx, 2.0)
    jyy = ndimage.gaussian_filter(gy * gy, 2.0)
    jxy = ndimage.gaussian_filter(gx * gy, 2.0)
    grad_theta = 0.5 * np.arctan2(2 * jxy, jxx - jyy)
    flow_img = grad_theta + np.pi / 2            # structure runs across the gradient
    flow_design = -np.degrees(flow_img)
    trace = jxx + jyy + 1e-9
    coherence = np.sqrt((jxx - jyy) ** 2 + 4 * jxy ** 2) / trace
    return flow_design, coherence


def _direction_mode(angles: list[float]) -> str:
    """Orientations are 180-degree periodic. Mean resultant length near 1 means uniform."""
    if len(angles) < 2:
        return "uniform"
    z = np.exp(2j * np.radians(angles))
    r = abs(z.mean())
    return "uniform" if r >= 0.9 else "curved"


def analyze(src, filename: str, options: AnalysisOptions | None = None, *,
            provider: dict | None = None) -> AnalysisSession:
    opt = (options or AnalysisOptions()).resolved()
    profile = opt.profile
    fabric = profile.category
    rgb, orig_w, orig_h = _load_rgb(src, opt.max_dim)
    H, W = rgb.shape[:2]
    ppm = W / opt.target_width_mm
    lab = srgb_to_lab(rgb)

    flat_lab = lab.reshape(-1, 3)
    centers, labels = kmeans_lab(flat_lab, opt.k_colors)
    labels = merge_close(labels, flat_lab)
    labels = labels.reshape(H, W)
    n_clusters = int(labels.max()) + 1
    lab_mean = {c: lab[labels == c].mean(axis=0) for c in range(n_clusters)}
    cluster_rgb = {c: rgb[labels == c].mean(axis=0) for c in range(n_clusters)}
    share = {c: float(np.mean(labels == c)) for c in range(n_clusters)}
    bg = detect_background(labels, lab_mean)

    global_warnings: list[dict] = []

    # Connected components per non-background cluster.
    comp = np.zeros((H, W), dtype=np.int32)
    candidates: list[tuple[int, int, np.ndarray]] = []   # (cluster, area_px, mask)
    struct = np.ones((3, 3), dtype=int)
    min_px = max(1, int(round(opt.min_region_mm2 * ppm * ppm)))
    for c in range(n_clusters):
        if c == bg:
            continue
        lbl, n = ndimage.label(labels == c, structure=struct)
        if n == 0:
            continue
        sizes = np.bincount(lbl.ravel())
        for comp_idx in range(1, n + 1):
            if sizes[comp_idx] >= min_px:
                candidates.append((c, int(sizes[comp_idx]), lbl == comp_idx))
    candidates.sort(key=lambda t: -t[1])
    if len(candidates) > F.MAX_REGIONS:
        global_warnings.append({"code": "REGIONS_TRUNCATED", "severity": "warning",
                                "message": f"{len(candidates)} regions found; only the largest {F.MAX_REGIONS} are planned"})
        candidates = candidates[:F.MAX_REGIONS]

    regions: list[Region] = []
    rng = np.random.default_rng(0)
    for i, (cluster, _area, mask) in enumerate(candidates, start=1):
        cid = len(regions) + 1
        comp[mask] = cid
        m = F.measure(mask, ppm, H, rgb, lab)
        # Thread mapping: nearest thread to the region's mean colour, plus the spread of its pixels.
        thread, de_mean_colour = opt.palette.nearest(m.mean_lab)
        rr, cc = np.nonzero(mask)
        pick = rng.choice(rr.size, size=min(rr.size, 1500), replace=False)
        pix_de = float(np.mean(delta_e(lab[rr[pick], cc[pick]], np.array(thread.lab))))
        accurate = pix_de <= DELTA_E_ACCURATE
        rec = F.recommend(m, fabric)
        density, count = F.density_and_count(rec["stitch_type"], m, fabric, profile.running_stitch_mm)
        underlay = F.underlay_for(rec["stitch_type"], m.area_mm2, fabric)
        # Flow samples: local orientation at points inside the region with real structure.
        # Orientation is computed from inside the region only, so the colour edge does not leak in.
        flow_deg, coherence = _flow_field(lab[:, :, 0], mask)
        flow = []
        interior = ndimage.distance_transform_edt(mask)[rr, cc] >= 6   # beyond the smoothing window of the outline
        coh_ok = (coherence[rr, cc] > 0.35) & interior
        cand = np.flatnonzero(coh_ok)
        if cand.size:
            take = cand[np.linspace(0, cand.size - 1, min(cand.size, 6)).astype(int)]
            for t in take:
                y, x = int(rr[t]), int(cc[t])
                flow.append({"x_mm": round(float(x / ppm), 3), "y_mm": round(float((H - 1 - y) / ppm), 3),
                             "angle_deg": round(float(flow_deg[y, x]), 1)})
        dmode = _direction_mode([f["angle_deg"] for f in flow]) if flow else "uniform"
        region = Region(
            rid=f"r{cid:02d}", comp_id=cid, cluster_id=cluster, m=m, rec=rec,
            underlay=underlay, density=density, count=count,
            thread_index=thread.index, thread_name=thread.name, thread_hex=thread.hex,
            thread_delta_e=round(pix_de, 2), accurate=accurate,
            angle_deg=round(m.angle_deg, 1), flow=flow, direction_mode=dmode,
            name=f"Region {cid}",
        )
        if rec["stitch_type"] == "running":
            region.angle_deg = None
        if not accurate:
            region.warnings.append({"code": "COLOUR_NOT_ACCURATE", "severity": "warning",
                "message": f"closest thread is {thread.name} ({thread.hex}); the difference "
                           f"(dE {pix_de:.1f}) is visible. Thread cannot show this exact colour."})
        if "gradient" in rec["flags"]:
            region.warnings.append({"code": "GRADIENT_APPROXIMATED", "severity": "warning",
                "message": "shading in this region is approximated with one thread; add threads or a "
                           "second region to show it."})
        if "fine_detail_on_stretch" in rec["flags"]:
            region.warnings.append({"code": "FINE_DETAIL_STRETCH", "severity": "warning",
                "message": "fine detail on stretch fabric can distort; consider a heavier outline or a larger design."})
        if not region.implemented:
            region.warnings.append({"code": "NOT_IMPLEMENTED", "severity": "info",
                "message": f"{rec['stitch_type']} stitching is not implemented yet; this region will not be sewn."})
        if underlay["required"]:
            region.warnings.append({"code": "UNDERLAY_NOT_IMPLEMENTED", "severity": "info",
                "message": f"{underlay['type'].replace('_', ' ')} underlay recommended; underlay is not generated yet."})
        regions.append(region)

    if any("gradient" in r.rec["flags"] for r in regions):
        global_warnings.append({"code": "GRADIENTS_PRESENT", "severity": "warning",
            "message": "Some regions have shading. A limited thread palette approximates gradients; "
                       "the preview shows the approximation, not the original."})
    if not regions:
        global_warnings.append({"code": "NO_REGIONS", "severity": "warning",
            "message": "No regions large enough were found. Try more colours or a larger image."})

    session = AnalysisSession(
        analysis_id=uuid.uuid4().hex, filename=filename, plan={}, comp=comp, ppm=ppm,
        height_px=H, width_px=W, regions=regions, options=opt,
        global_warnings=global_warnings, observations=[],
        provider=provider or {"name": "local-cv", "ai_connected": False, "label": LOCAL_LABEL},
    )
    session.plan = build_plan(session, orig_w, orig_h, share, cluster_rgb, bg)
    return session


def build_plan(session: AnalysisSession, orig_w: int, orig_h: int, share, cluster_rgb, bg) -> dict:
    opt = session.options
    colour_clusters = []
    for c in sorted(share, key=lambda k: -share[k]):
        if share[c] < 0.001:
            continue
        colour_clusters.append({"hex": rgb_to_hex(cluster_rgb[c]), "pixel_share": round(share[c], 4),
                                "background": c == bg})
    bg_entry = next((c for c in colour_clusters if c["background"]), None)
    regions_json = [_region_json(r) for r in session.regions]
    est_total = sum(r.count for r in session.regions)
    est_impl = sum(r.count for r in session.regions if r.implemented)
    warnings = list(session.global_warnings)
    if bg_entry is None:
        warnings.append({"code": "NO_BACKGROUND", "severity": "info",
                         "message": "No light background was detected; every colour cluster is treated as artwork."})
    return {
        "format": PLAN_FORMAT,
        "version": PLAN_VERSION,
        "source": {"filename": session.filename, "width_px": orig_w, "height_px": orig_h,
                   "analysed_px": [session.width_px, session.height_px],
                   "target_width_mm": opt.target_width_mm},
        "provider": session.provider,
        "fabric": {"profile": opt.profile.name, "category": opt.profile.category,
                   "running_stitch_mm": opt.profile.running_stitch_mm},
        "palette": opt.palette.to_dict(),
        "background": {"detected": bg_entry is not None, "hex": bg_entry["hex"] if bg_entry else None},
        "colour_clusters": colour_clusters,
        "regions": regions_json,
        "summary": {
            "design_width_mm": round(session.width_px / session.ppm, 2),
            "design_height_mm": round(session.height_px / session.ppm, 2),
            "region_count": len(regions_json),
            "implemented_regions": sum(1 for r in session.regions if r.implemented),
            "not_implemented_regions": sum(1 for r in session.regions if not r.implemented),
            "estimated_stitches_total": est_total,
            "estimated_stitches_implemented": est_impl,
            "stitch_types_recommended": sorted({r.rec["stitch_type"] for r in session.regions}),
        },
        "observations": list(session.observations),
        "warnings": warnings,
    }


def _region_json(r: Region) -> dict:
    m = r.m
    return {
        "id": r.rid,
        "name": r.name,
        "bbox_mm": [round(v, 2) for v in m.bbox_mm],
        "centroid_mm": [round(v, 2) for v in m.centroid_mm],
        "area_mm2": round(m.area_mm2, 2),
        "width_mm": round(m.width_mm, 2),
        "length_mm": round(m.length_mm, 2),
        "colour": {
            "hex": rgb_to_hex(m.mean_rgb),
            "thread": {"index": r.thread_index, "name": r.thread_name, "hex": r.thread_hex},
            "delta_e": r.thread_delta_e,
            "accurate": r.accurate,
        },
        "recommendation": {
            "stitch_type": r.rec["stitch_type"],
            "status": "implemented" if r.implemented else "not_implemented",
            "reason": r.rec["reason"],
            "source": "ai" if r.ai and "stitch_type" in r.ai else "local",
        },
        "angle": {"deg": r.angle_deg, "source": "principal_axis" if r.angle_deg is not None else "not_applicable"},
        "direction": {"mode": r.direction_mode, "flow_samples": r.flow},
        "density": r.density,
        "underlay": r.underlay,
        "estimated_stitches": r.count,
        "flags": list(r.rec["flags"]),
        "warnings": list(r.warnings),
        "ai_notes": (r.ai or {}).get("notes", ""),
    }


def apply_ai_refinement(session: AnalysisSession, raw: object, provider: dict) -> AnalysisSession:
    """Merge a validated AI answer into the session. Only name, stitch type, angle and notes
    change. Geometry, colours and measurements never come from the AI."""
    known = {r.rid for r in session.regions}
    ref = validate_ai_refinement(raw, known)
    for r in session.regions:
        upd = ref["regions"].get(r.rid)
        if not upd:
            continue
        r.ai = dict(upd)
        if "name" in upd:
            r.name = upd["name"] or r.name
        if "stitch_type" in upd and upd["stitch_type"] != r.rec["stitch_type"]:
            r.rec = {**r.rec, "stitch_type": upd["stitch_type"],
                     "reason": f"AI suggestion ({upd['stitch_type']}); local rule said {r.rec['stitch_type']}"}
            r.warnings = [w for w in r.warnings if w["code"] != "NOT_IMPLEMENTED"]
            if not r.implemented:
                r.warnings.append({"code": "NOT_IMPLEMENTED", "severity": "info",
                    "message": f"{upd['stitch_type']} stitching is not implemented yet; this region will not be sewn."})
        if "angle_deg" in upd and r.rec["stitch_type"] != "running":
            r.angle_deg = upd["angle_deg"]
    session.observations = ref["observations"]
    session.provider = provider
    session.plan = _rebuild_plan(session)
    return session


def _rebuild_plan(session: AnalysisSession) -> dict:
    plan = dict(session.plan)
    plan["provider"] = session.provider
    plan["regions"] = [_region_json(r) for r in session.regions]
    plan["observations"] = list(session.observations)
    plan["summary"] = {
        **plan["summary"],
        "implemented_regions": sum(1 for r in session.regions if r.implemented),
        "not_implemented_regions": sum(1 for r in session.regions if not r.implemented),
        "estimated_stitches_implemented": sum(r.count for r in session.regions if r.implemented),
        "stitch_types_recommended": sorted({r.rec["stitch_type"] for r in session.regions}),
    }
    return plan
