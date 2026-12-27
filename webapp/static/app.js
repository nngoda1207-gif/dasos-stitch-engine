/* DASOS Digitizer: five-step workflow on one canvas.
 *
 * Coordinates: design space is engine units (0.1 mm, Y up). The artwork frame and the
 * pattern are both in these units. World -> screen: sx = ox + x*zoom, sy = oy - y*zoom.
 * Every stitch, arrow and hatch line comes from the server (real engine / real analysis).
 */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const canvas = $("canvas");
  const ctx = canvas.getContext("2d");
  const wrap = $("canvasWrap");
  const COL = { stitch: "#2f5f94", jump: "#8b95a1", start: "#16a34a", end: "#dc2626",
                arrow: "#f59e0b", hatch: "#0d9488", hoop: "#64748b", frame: "#2563eb",
                needle: "#2563eb", grid: "rgba(100,116,139,.18)", gridMajor: "rgba(100,116,139,.35)" };
  const THREAD_PATH_COLOURS = ["#2f5f94", "#b45309", "#15803d", "#7e22ce", "#be123c", "#0e7490"];
  const TYPE_LABEL = { running: "Running stitch", satin: "Satin", fill: "Fill (tatami)", zigzag: "Zigzag", bean: "Bean" };
  const IMPLEMENTED = new Set(["running"]);
  const STEPS = ["upload", "ai", "preview", "edit", "export"];

  const S = {
    file: null, artUrl: null, artImg: null, artName: "", artW: 0, artH: 0,
    aiAvailable: false, aiMessage: "",
    analysisId: null, plan: null, lookImg: null, lookUrl: null,
    dec: {}, palette: [], allThreads: [],
    apply: null, pts: [], normalPrefix: [0], selected: null, hatch: null,
    mode: "original", showArt: true, showHoop: true, showArrows: true,
    ox: 0, oy: 0, zoom: 0.5, cw: 0, ch: 0, dpr: 1,
    pointers: new Map(), drag: null, pinch: null,
    playing: false, pos: 0, speed: 60, lastT: 0, busy: false, step: "upload",
  };

  // ---------- helpers ----------
  const sx = (x) => S.ox + x * S.zoom;
  const sy = (y) => S.oy - y * S.zoom;
  const wx = (px) => (px - S.ox) / S.zoom;
  const wy = (py) => (S.oy - py) / S.zoom;
  const numv = (id) => Number($(id).value);
  const esc = (t) => String(t);

  function toast(msg, kind = "") {
    const t = $("toast");
    t.textContent = msg;
    t.className = "toast show " + kind;
    clearTimeout(toast._h);
    toast._h = setTimeout(() => { t.className = "toast"; }, 3200);
  }

  async function api(path, body) {
    const opt = body === undefined
      ? {}
      : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
    const res = await fetch(path, opt);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error(data.error || `request failed (${res.status})`);
      err.status = res.status; err.data = data;
      throw err;
    }
    return data;
  }

  // Artwork frame in engine units. After Apply, the engine's own placement; before, centred.
  function frameUnits() {
    if (S.apply) return S.apply.frame_units;
    if (S.plan) {
      const src = S.plan.source;
      const wu = src.target_width_mm * 10;
      const hu = wu * src.analysed_px[1] / src.analysed_px[0];
      return { x: (1000 - wu) / 2, y: (1000 - hu) / 2, w: wu, h: hu };
    }
    if (S.artW) {
      const wu = numv("widthMm") * 10;
      const hu = wu * S.artH / S.artW;
      return { x: (1000 - wu) / 2, y: (1000 - hu) / 2, w: wu, h: hu };
    }
    return null;
  }
  const hoopMm = () => (S.apply ? S.apply.hoop_mm : [100, 100]);

  // ---------- view ----------
  function sizeCanvas() {
    const r = wrap.getBoundingClientRect();
    S.dpr = window.devicePixelRatio || 1;
    S.cw = Math.max(1, Math.floor(r.width));
    S.ch = Math.max(1, Math.floor(r.height));
    canvas.width = Math.floor(S.cw * S.dpr);
    canvas.height = Math.floor(S.ch * S.dpr);
  }
  function setZoom(z, cx, cy) {
    z = Math.min(12, Math.max(0.02, z));
    if (cx !== undefined) {
      const X = wx(cx), Y = wy(cy);
      S.ox = cx - X * z;
      S.oy = cy + Y * z;
    }
    S.zoom = z;
  }
  function fit() {
    let minx = Infinity, maxx = -Infinity, miny = Infinity, maxy = -Infinity;
    const add = (x, y) => { minx = Math.min(minx, x); maxx = Math.max(maxx, x); miny = Math.min(miny, y); maxy = Math.max(maxy, y); };
    const f = frameUnits();
    if (f) { add(f.x, f.y); add(f.x + f.w, f.y + f.h); }
    for (const p of S.pts) add(p.x, p.y);
    if (!isFinite(minx)) { const h = hoopMm().map((v) => v * 10); minx = 0; miny = 0; maxx = h[0]; maxy = h[1]; }
    const pad = 28;
    const z = Math.min((S.cw - 2 * pad) / Math.max(1, maxx - minx), (S.ch - 2 * pad) / Math.max(1, maxy - miny));
    setZoom(z);
    S.ox = S.cw / 2 - ((minx + maxx) / 2) * S.zoom;
    S.oy = S.ch / 2 + ((miny + maxy) / 2) * S.zoom;
  }

  // ---------- drawing ----------
  function draw() {
    ctx.setTransform(S.dpr, 0, 0, S.dpr, 0, 0);
    ctx.fillStyle = "#f4f1ea";
    ctx.fillRect(0, 0, S.cw, S.ch);
    if (S.showHoop) { drawGrid(); drawHoop(); }
    drawImageLayer();
    drawHatch();
    drawArrows();
    if (S.mode === "stitches") drawStitches();
    $("legendFloat").hidden = S.mode !== "stitches" || !S.apply;
    $("emptyHint").classList.toggle("hide", !!(S.artUrl));
  }

  function drawGrid() {
    const step = 100;
    if (step * S.zoom < 6) return;
    const x0 = Math.floor(wx(0) / step) * step, x1 = wx(S.cw);
    const y0 = Math.floor(wy(S.ch) / step) * step, y1 = wy(0);
    ctx.lineWidth = 1;
    for (let x = x0; x <= x1; x += step) {
      ctx.strokeStyle = x % 1000 === 0 ? COL.gridMajor : COL.grid;
      ctx.beginPath(); ctx.moveTo(sx(x) + .5, 0); ctx.lineTo(sx(x) + .5, S.ch); ctx.stroke();
    }
    for (let y = y0; y <= y1; y += step) {
      ctx.strokeStyle = y % 1000 === 0 ? COL.gridMajor : COL.grid;
      ctx.beginPath(); ctx.moveTo(0, sy(y) + .5); ctx.lineTo(S.cw, sy(y) + .5); ctx.stroke();
    }
  }
  function drawHoop() {
    const [hw, hh] = hoopMm().map((v) => v * 10);
    ctx.save();
    ctx.strokeStyle = COL.hoop; ctx.lineWidth = 1.5; ctx.setLineDash([8, 5]);
    ctx.strokeRect(sx(0), sy(hh), hw * S.zoom, hh * S.zoom);
    ctx.restore();
  }
  function drawImageLayer() {
    const f = frameUnits();
    if (!f || !S.showArt) return;
    let img = null, alpha = 1;
    if (S.mode === "original") img = S.artImg;
    else if (S.mode === "look") img = S.lookImg || S.artImg;
    else { img = S.artImg; alpha = 0.3; }
    if (img && img.complete !== false) {
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.drawImage(img, sx(f.x), sy(f.y + f.h), f.w * S.zoom, f.h * S.zoom);
      ctx.restore();
    }
    ctx.save();
    ctx.strokeStyle = COL.frame; ctx.lineWidth = 1; ctx.setLineDash([4, 4]);
    ctx.strokeRect(sx(f.x), sy(f.y + f.h), f.w * S.zoom, f.h * S.zoom);
    ctx.restore();
  }
  function drawArrow(x, y, deg, len, colour) {
    const a = -deg * Math.PI / 180;
    const x2 = x + Math.cos(a) * len, y2 = y + Math.sin(a) * len;
    const head = len * 0.45;
    ctx.beginPath();
    ctx.moveTo(x, y); ctx.lineTo(x2, y2);
    ctx.moveTo(x2, y2);
    ctx.lineTo(x2 - Math.cos(a - .5) * head, y2 - Math.sin(a - .5) * head);
    ctx.moveTo(x2, y2);
    ctx.lineTo(x2 - Math.cos(a + .5) * head, y2 - Math.sin(a + .5) * head);
    ctx.strokeStyle = colour; ctx.lineWidth = 2; ctx.stroke();
  }
  function drawArrows() {
    if (!S.showArrows || !S.plan || !S.plan.regions) return;
    const f = frameUnits(); if (!f) return;
    ctx.save();
    for (const r of S.plan.regions) {
      const d = S.dec[r.id];
      const angle = d && d.angle_deg != null ? d.angle_deg : r.angle.deg;
      const isSel = S.selected === r.id;
      if (r.direction.mode === "curved" || r.direction.flow_samples.length) {
        for (const p of r.direction.flow_samples) {
          drawArrow(sx(p.x_mm * 10 + f.x), sy(p.y_mm * 10 + f.y), p.angle_deg, 9, "rgba(245,158,11,.85)");
        }
      }
      if (angle != null && r.recommendation.stitch_type !== "running") {
        const [cx, cy] = r.centroid_mm;
        drawArrow(sx(cx * 10 + f.x), sy(cy * 10 + f.y), angle, isSel ? 34 : 24, COL.arrow);
      }
    }
    ctx.restore();
  }
  function drawHatch() {
    if (!S.hatch || !S.hatch.segs || !S.hatch.segs.length) return;
    const f = frameUnits(); if (!f) return;
    ctx.save();
    ctx.strokeStyle = COL.hatch; ctx.lineWidth = 1.2; ctx.setLineDash([5, 3]); ctx.globalAlpha = .9;
    ctx.beginPath();
    for (const [[x0, y0], [x1, y1]] of S.hatch.segs) {
      ctx.moveTo(sx(x0 * 10 + f.x), sy(y0 * 10 + f.y));
      ctx.lineTo(sx(x1 * 10 + f.x), sy(y1 * 10 + f.y));
    }
    ctx.stroke();
    ctx.restore();
  }
  function drawStitches() {
    const pts = S.pts, n = Math.min(Math.floor(S.pos), pts.length);
    if (n < 1) return;
    // Jumps: dashed grey.
    ctx.save(); ctx.strokeStyle = COL.jump; ctx.lineWidth = 1; ctx.setLineDash([4, 4]); ctx.beginPath();
    for (let i = 1; i < n; i++) if (pts[i].c === "JUMP") { ctx.moveTo(sx(pts[i - 1].x), sy(pts[i - 1].y)); ctx.lineTo(sx(pts[i].x), sy(pts[i].y)); }
    ctx.stroke(); ctx.restore();
    // Sewn stitches, one colour per thread group.
    ctx.save(); ctx.lineWidth = 1.6; ctx.lineCap = "round";
    const groups = new Map();
    for (let i = 1; i < n; i++) {
      if (pts[i].c !== "NORMAL") continue;
      const g = pts[i].g;
      if (!groups.has(g)) groups.set(g, []);
      groups.get(g).push(i);
    }
    for (const [g, idxs] of groups) {
      ctx.strokeStyle = THREAD_PATH_COLOURS[g % THREAD_PATH_COLOURS.length];
      ctx.beginPath();
      for (const i of idxs) { ctx.moveTo(sx(pts[i - 1].x), sy(pts[i - 1].y)); ctx.lineTo(sx(pts[i].x), sy(pts[i].y)); }
      ctx.stroke();
    }
    // Direction ticks on sewn segments.
    ctx.fillStyle = COL.arrow;
    for (let i = 1; i < n; i += 5) {
      if (pts[i].c !== "NORMAL") continue;
      const x0 = sx(pts[i - 1].x), y0 = sy(pts[i - 1].y), x1 = sx(pts[i].x), y1 = sy(pts[i].y);
      const len = Math.hypot(x1 - x0, y1 - y0);
      if (len < 10) continue;
      const ux = (x1 - x0) / len, uy = (y1 - y0) / len, mx = (x0 + x1) / 2, my = (y0 + y1) / 2, s = 4;
      ctx.beginPath(); ctx.moveTo(mx + ux * s, my + uy * s);
      ctx.lineTo(mx - ux * s - uy * s * .7, my - uy * s + ux * s * .7);
      ctx.lineTo(mx - ux * s + uy * s * .7, my - uy * s - ux * s * .7); ctx.closePath(); ctx.fill();
    }
    // Start discs first, then end squares on top.
    for (let i = 0; i < n; i++) {
      if (pts[i].c === "JUMP" && i + 1 < pts.length && pts[i + 1].c === "NORMAL") marker(pts[i], COL.start, 5.5, true);
    }
    for (let i = 0; i < n; i++) if (pts[i].c === "TRIM" || pts[i].c === "END") marker(pts[i], COL.end, 2.6, false);
    if (n < pts.length || S.playing) {
      const cur = pts[Math.max(0, n - 1)];
      ctx.strokeStyle = COL.needle; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(sx(cur.x), sy(cur.y), 7, 0, Math.PI * 2); ctx.stroke();
    }
    ctx.restore();
  }
  function marker(p, colour, r, disc) {
    ctx.fillStyle = colour; ctx.beginPath();
    const x = sx(p.x), y = sy(p.y);
    if (disc) ctx.arc(x, y, r, 0, Math.PI * 2); else ctx.rect(x - r, y - r, 2 * r, 2 * r);
    ctx.fill();
  }

  // ---------- simulation ----------
  function tick(t) {
    const dt = S.lastT ? Math.min(.1, (t - S.lastT) / 1000) : 0;
    S.lastT = t;
    if (S.playing) {
      S.pos += S.speed * dt;
      if (S.pos >= S.pts.length) { S.pos = S.pts.length; S.playing = false; toast("Simulation finished."); }
    }
    syncSim();
    draw();
    requestAnimationFrame(tick);
  }
  function syncSim() {
    const n = Math.min(Math.floor(S.pos), S.pts.length);
    const total = S.normalPrefix[S.normalPrefix.length - 1] || 0;
    $("simCounter").textContent = `${S.normalPrefix[n] || 0} / ${total} stitches`;
    $("scrub").value = n;
    const has = S.pts.length > 0;
    $("playBtn").disabled = !has || S.playing;
    $("pauseBtn").disabled = !S.playing;
    $("resetBtn").disabled = !has;
    $("scrub").disabled = !has;
  }
  function play() {
    if (!S.pts.length) return;
    if (S.mode !== "stitches") setMode("stitches");
    if (S.pos >= S.pts.length) S.pos = 0;
    S.playing = true; S.lastT = 0;
  }
  function pause() { S.playing = false; }
  function reset() { S.playing = false; S.pos = 0; }

  // ---------- modes & steps ----------
  function setMode(mode) {
    S.mode = mode;
    for (const b of $("viewSeg").querySelectorAll("button")) b.classList.toggle("on", b.dataset.view === mode);
    draw();
  }
  function go(step) {
    S.step = step;
    for (const s of STEPS) $("step-" + s).hidden = s !== step;
    for (const b of $("stepNav").querySelectorAll("button")) b.classList.toggle("on", b.dataset.go === step);
    $("panel").scrollTop = 0;
    if (step === "edit") renderEdit();
    if (step === "export") renderExport();
    if (step === "preview") renderPreviewInfo();
    if (step === "upload" && !S.artUrl) $("fileInput").focus?.();
  }

  // ---------- upload ----------
  function loadFile(file) {
    if (!file) return;
    if (!/\.(png|jpe?g)$/i.test(file.name)) { toast("Only PNG and JPG files are supported.", "error"); return; }
    const reader = new FileReader();
    reader.onerror = () => toast("The file could not be read.", "error");
    reader.onload = () => {
      const url = reader.result;
      const img = new Image();
      img.onerror = () => toast("That file is not a readable image.", "error");
      img.onload = () => {
        Object.assign(S, { file, artUrl: url, artImg: img, artName: file.name, artW: img.naturalWidth, artH: img.naturalHeight,
          plan: null, analysisId: null, lookImg: null, apply: null, pts: [], normalPrefix: [0], hatch: null, selected: null, pos: 0 });
        $("fileInfo").textContent = `${file.name} · ${S.artW} × ${S.artH} px`;
        $("thumbImg").src = url; $("thumb").hidden = false;
        $("toAi").disabled = false; $("aiBtn").disabled = false;
        $("results").hidden = true;
        setMode("original");
        sizeCanvas(); fit(); draw();
        toast("Image loaded. Next: AI Digitize.", "ok");
      };
      img.src = url;
    };
    reader.readAsDataURL(file);
  }

  // ---------- AI digitize ----------
  async function runAnalysis(provider) {
    if (!S.artUrl) { toast("Upload an image first.", "error"); return; }
    if (S.busy) return;
    S.busy = true;
    $("aiBtn").disabled = true; $("aiBtn").textContent = "Analysing…";
    const threads = paletteSelection();
    const body = {
      filename: S.artName, image_base64: S.artUrl.split(",")[1], provider,
      target_width_mm: numv("widthMm"), k_colors: numv("kColors"), profile: $("profile").value,
      palette: threads,
    };
    try {
      const data = await api("/api/analyze", body);
      acceptAnalysis(data);
    } catch (e) {
      if (e.status === 409 && e.data && e.data.ai_status) {
        showAiNotice(e.data.ai_status.message);
      } else {
        toast(e.message, "error");
      }
    } finally {
      S.busy = false;
      $("aiBtn").disabled = !S.artUrl;
      $("aiBtn").textContent = "AI DIGITIZE";
    }
  }

  function showAiNotice(msg) {
    $("aiNoticeText").textContent = msg;
    $("aiNotice").hidden = false;
  }

  function acceptAnalysis(data) {
    S.analysisId = data.analysis_id;
    S.plan = data.plan;
    S.lookUrl = "data:image/png;base64," + data.interpretation_png_base64;
    S.lookImg = new Image();
    S.lookImg.src = S.lookUrl;
    S.dec = {};
    for (const r of S.plan.regions) {
      S.dec[r.id] = { enabled: true, thread_index: r.colour.thread.index,
                      stitch_type: r.recommendation.stitch_type, angle_deg: r.angle.deg };
    }
    S.palette = S.plan.palette.threads;
    S.apply = null; S.pts = []; S.normalPrefix = [0]; S.hatch = null; S.selected = null; S.pos = 0;
    $("aiNotice").hidden = true;
    renderAnalysis();
    $("results").hidden = false;
    setMode("look");
    fit(); draw();
    toast(S.plan.provider.ai_connected ? "AI analysis complete." : "Local analysis complete.", "ok");
  }

  function renderAnalysis() {
    const p = S.plan;
    $("providerLine").textContent = "Analysed by: " + p.provider.label;
    $("cmpOriginal").src = S.artUrl;
    $("cmpLook").src = S.lookUrl;
    // Thread palette used by the regions.
    const sw = $("swatches"); sw.innerHTML = "";
    const counts = new Map();
    for (const r of p.regions) counts.set(r.colour.thread.index, (counts.get(r.colour.thread.index) || 0) + 1);
    for (const [idx, n] of [...counts.entries()].sort((a, b) => a[0] - b[0])) {
      const t = p.palette.threads[idx];
      const chip = document.createElement("span"); chip.className = "sw-chip";
      const i = document.createElement("i"); i.style.background = t.hex;
      chip.append(i, document.createTextNode(`${t.name} · ${n} region${n > 1 ? "s" : ""}`));
      sw.append(chip);
    }
    if (!counts.size) sw.innerHTML = '<span class="muted">No threads matched.</span>';
    // Design facts.
    const s = p.summary;
    setFacts("facts", [
      ["Design size", `${s.design_width_mm} × ${s.design_height_mm} mm`],
      ["Regions found", s.region_count],
      ["Ready to sew now", s.implemented_regions],
      ["Not implemented yet", s.not_implemented_regions],
      ["Estimated stitches (all)", s.estimated_stitches_total],
      ["Estimated stitches (sewable)", s.estimated_stitches_implemented],
    ]);
    // Region cards.
    const list = $("regionList"); list.innerHTML = "";
    for (const r of p.regions) {
      const card = document.createElement("div"); card.className = "card";
      const head = document.createElement("div"); head.className = "card-head";
      const i = document.createElement("i"); i.style.background = r.colour.hex;
      const b = document.createElement("b"); b.textContent = r.name;
      const badge = document.createElement("span");
      const st = r.recommendation.stitch_type;
      badge.className = "badge " + (IMPLEMENTED.has(st) ? "sewn" : "ni");
      badge.textContent = IMPLEMENTED.has(st) ? "Sewn" : "Not implemented yet";
      head.append(i, b, badge);
      const meta = document.createElement("div"); meta.className = "meta";
      const ang = r.angle.deg != null ? `, direction ${r.angle.deg}°` : "";
      meta.textContent = `${TYPE_LABEL[st] || st} · ${r.colour.thread.name} thread · about ${r.estimated_stitches} stitches${ang}`;
      const why = document.createElement("div"); why.className = "meta";
      why.textContent = r.recommendation.reason + (r.ai_notes ? ` — ${r.ai_notes}` : "");
      card.append(head, meta, why);
      list.append(card);
    }
    // Warnings: plan level plus each region, de-duplicated.
    const wbox = $("analysisWarnings"); wbox.innerHTML = "";
    const seen = new Set();
    const all = [...p.warnings];
    for (const r of p.regions) for (const w of r.warnings) all.push({ ...w, message: `${r.name}: ${w.message}` });
    for (const w of all) {
      const key = w.message;
      if (seen.has(key)) continue; seen.add(key);
      wbox.append(warnItem(w.severity, w.message));
    }
    if (p.observations && p.observations.length) {
      for (const o of p.observations) wbox.append(warnItem("info", "AI note: " + o));
    }
    if (!wbox.children.length) wbox.innerHTML = '<p class="muted small">No warnings.</p>';
  }

  function warnItem(sev, text) {
    const d = document.createElement("div");
    d.className = "warn-item " + (sev === "error" ? "error" : sev === "info" ? "info" : "");
    d.textContent = text;
    return d;
  }
  function setFacts(id, rows) {
    const d = $(id); d.innerHTML = "";
    for (const [k, v] of rows) {
      const dt = document.createElement("dt"); dt.textContent = k;
      const dd = document.createElement("dd"); dd.textContent = String(v);
      d.append(dt, dd);
    }
  }

  // ---------- apply ----------
  function decisionsPayload() {
    return S.plan.regions.map((r) => {
      const d = S.dec[r.id];
      const type = d.stitch_type;
      return { region_id: r.id, enabled: d.enabled, thread_index: d.thread_index, stitch_type: type,
               angle_deg: type === "running" ? null : d.angle_deg };
    });
  }
  async function applyPlan() {
    if (!S.analysisId) { toast("Run AI Digitize first.", "error"); return; }
    if (S.busy) return;
    S.busy = true;
    try {
      const res = await api("/api/apply", { analysis_id: S.analysisId, decisions: decisionsPayload() });
      acceptPattern(res);
      toast(`Stitches generated: ${res.stats.stitch_count}.`, "ok");
      go("preview");
    } catch (e) {
      toast(e.message, "error");
    } finally {
      S.busy = false;
    }
  }
  function acceptPattern(res) {
    S.apply = res;
    let g = 0;
    S.pts = res.pattern.stitches.map(([x, y, c]) => {
      if (c === "COLOR_CHANGE") { g++; return { x, y, c, g }; }
      return { x, y, c, g };
    });
    S.normalPrefix = [0];
    for (const p of S.pts) S.normalPrefix.push(S.normalPrefix[S.normalPrefix.length - 1] + (p.c === "NORMAL" ? 1 : 0));
    S.pos = S.pts.length; S.playing = false;
    $("scrub").max = S.pts.length;
    setMode("stitches");
    fit(); draw();
    $("updateStitches").disabled = false;
    $("dlPattern").disabled = false; $("dlPlan").disabled = false;
    renderPreviewInfo();
  }

  function renderPreviewInfo() {
    if (!S.apply) { $("previewInfo").textContent = "Apply AI suggestions to see the stitches."; return; }
    const st = S.apply.stats;
    const notSewn = S.apply.per_region.filter((e) => e.status === "not_implemented").length;
    $("previewInfo").textContent =
      `${st.stitch_count} stitches · ${st.sewn_length_mm} mm sewn · ${st.jump_count} jumps · ` +
      `${st.colour_changes} colour change(s)` + (notSewn ? ` · ${notSewn} region(s) not sewn yet` : "");
  }

  // ---------- edit ----------
  function renderEdit() {
    const box = $("editList"); box.innerHTML = "";
    if (!S.plan) { box.innerHTML = '<p class="muted">Analyse an image first.</p>'; return; }
    for (const r of S.plan.regions) box.append(editCard(r));
  }
  function editCard(r) {
    const d = S.dec[r.id];
    const card = document.createElement("div"); card.className = "card"; card.dataset.rid = r.id;
    const head = document.createElement("div"); head.className = "card-head";
    const sw = document.createElement("i"); sw.style.background = r.colour.hex;
    const title = document.createElement("b"); title.textContent = r.name;
    const badge = document.createElement("span"); badge.className = "badge";
    badge.dataset.role = "badge";
    head.append(sw, title, badge);
    const meta = document.createElement("div"); meta.className = "meta";
    const per = S.apply ? S.apply.per_region.find((e) => e.id === r.id) : null;
    const countText = per && per.status === "sewn"
      ? `${per.stitches} stitches (exact, from the engine)`
      : `about ${r.estimated_stitches} stitches (estimate)`;
    meta.textContent = `${r.area_mm2} mm² · ${r.width_mm} mm wide · ${countText}`;
    card.append(head, meta);

    const sewCb = checkline(`Sew this region`, d.enabled, (v) => { d.enabled = v; refreshBadge(card, r); });
    card.append(sewCb);

    const threadField = field("Thread");
    const sel = document.createElement("select");
    S.palette.forEach((t, i) => { const o = document.createElement("option"); o.value = i; o.textContent = t.name; sel.append(o); });
    sel.value = String(d.thread_index);
    sel.addEventListener("change", () => { d.thread_index = Number(sel.value); updateSwatch(); });
    const updateSwatch = () => { sw.style.background = S.palette[d.thread_index].hex; };
    threadField.append(sel);
    card.append(threadField);

    const typeField = field("Stitch type");
    const ts = document.createElement("select");
    for (const t of ["running", "satin", "fill", "zigzag", "bean"]) {
      const o = document.createElement("option"); o.value = t;
      o.textContent = IMPLEMENTED.has(t) ? TYPE_LABEL[t] : `${TYPE_LABEL[t]} (not implemented yet)`;
      ts.append(o);
    }
    ts.value = d.stitch_type;
    ts.addEventListener("change", () => {
      d.stitch_type = ts.value;
      refreshBadge(card, r);
      angleRow.hidden = d.stitch_type === "running";
    });
    typeField.append(ts);
    card.append(typeField);

    const angleRow = document.createElement("div");
    angleRow.className = "field"; angleRow.hidden = d.stitch_type === "running";
    const angleLabel = document.createElement("span"); angleLabel.textContent = "Direction (degrees)";
    const row = document.createElement("div"); row.className = "row";
    const rng = document.createElement("input"); rng.type = "range"; rng.min = -90; rng.max = 90; rng.step = 1;
    rng.value = d.angle_deg != null ? Math.round(d.angle_deg) : 0;
    const num = document.createElement("input"); num.type = "number"; num.min = -180; num.max = 180; num.step = 1;
    num.value = rng.value;
    let timer = null;
    const setAngle = (v) => {
      d.angle_deg = Number(v); rng.value = Math.max(-90, Math.min(90, Math.round(v))); num.value = Math.round(v);
      clearTimeout(timer);
      timer = setTimeout(() => previewDirection(r.id, d.angle_deg), 120);
      S.selected = r.id; draw();
    };
    rng.addEventListener("input", () => setAngle(rng.value));
    num.addEventListener("change", () => setAngle(num.value));
    row.append(rng, num);
    angleRow.append(angleLabel, row);
    const hint = document.createElement("div"); hint.className = "meta";
    hint.textContent = `${r.density.label} · ${r.direction.mode === "curved" ? "structure curves: flow arrows shown" : "uniform structure"}`;
    angleRow.append(hint);
    card.append(angleRow);

    const reason = document.createElement("div"); reason.className = "meta";
    reason.textContent = `Suggested: ${TYPE_LABEL[r.recommendation.stitch_type]} — ${r.recommendation.reason}`;
    card.append(reason);
    for (const w of r.warnings) card.append(warnItem(w.severity, w.message));
    card.addEventListener("click", () => { S.selected = r.id; draw(); }, true);
    refreshBadge(card, r);
    return card;
  }
  function refreshBadge(card, r) {
    const d = S.dec[r.id];
    const badge = card.querySelector('[data-role="badge"]');
    if (!d.enabled) { badge.className = "badge off"; badge.textContent = "Off"; return; }
    if (IMPLEMENTED.has(d.stitch_type)) { badge.className = "badge sewn"; badge.textContent = "Will be sewn"; }
    else { badge.className = "badge ni"; badge.textContent = "Not implemented yet"; }
  }
  function field(label) {
    const f = document.createElement("div"); f.className = "field";
    const s = document.createElement("span"); s.textContent = label; f.append(s);
    return f;
  }
  function checkline(text, checked, onChange) {
    const l = document.createElement("label"); l.className = "checkline";
    const cb = document.createElement("input"); cb.type = "checkbox"; cb.checked = checked;
    cb.addEventListener("change", () => onChange(cb.checked));
    l.append(cb, document.createTextNode(text));
    return l;
  }
  async function previewDirection(rid, angle) {
    if (!S.analysisId) return;
    try {
      const res = await api("/api/directions", { analysis_id: S.analysisId, region_id: rid, angle_deg: angle });
      S.hatch = { rid, segs: res.segments };
      S.selected = rid;
      draw();
    } catch (e) { toast(e.message, "error"); }
  }

  // ---------- export ----------
  function renderExport() {
    if (!S.apply) {
      setFacts("exportFacts", [["Status", "Nothing to export yet"]]);
      $("exportWarnings").innerHTML = "";
      return;
    }
    const st = S.apply.stats;
    setFacts("exportFacts", [
      ["Stitches", st.stitch_count], ["Sewn length", `${st.sewn_length_mm} mm`],
      ["Jump moves", st.jump_count], ["Colour changes", st.colour_changes],
      ["Threads", st.thread_colours.join(", ") || "none"],
      ["Design size", `${st.design_width_mm} × ${st.design_height_mm} mm`],
    ]);
    const wb = $("exportWarnings"); wb.innerHTML = "";
    const notSewn = S.apply.per_region.filter((e) => e.status === "not_implemented");
    if (notSewn.length) wb.append(warnItem("info", `${notSewn.length} region(s) are not sewn: their stitch type is not implemented yet.`));
    for (const v of S.apply.violations) wb.append(warnItem(v.severity, `${v.code}: ${v.message}`));
    if (!wb.children.length) wb.append(warnItem("info", "No violations."));
  }
  function download(obj, name) {
    const blob = new Blob([JSON.stringify(obj, null, 2) + "\n"], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = name;
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  // ---------- advanced settings ----------
  function paletteSelection() {
    const boxes = [...$("threadPick").querySelectorAll("input[type=checkbox]")];
    if (!boxes.length) return null;
    const chosen = boxes.filter((b) => b.checked).map((b) => S.allThreads[Number(b.dataset.i)]);
    if (!chosen.length) return null;
    if (chosen.length === S.allThreads.length) return null;
    return chosen.map((t) => ({ name: t.name, hex: t.hex }));
  }
  async function loadSettings() {
    try {
      const pr = await api("/api/profiles");
      const sel = $("profile"); sel.innerHTML = "";
      for (const p of pr.profiles) {
        const o = document.createElement("option"); o.value = p.name; o.textContent = `${p.name} (${p.category})`; o.dataset.note = p.notes; sel.append(o);
      }
      const note = () => { $("profileNote").textContent = sel.selectedOptions[0]?.dataset.note || ""; };
      sel.addEventListener("change", note); note();
      const pal = await api("/api/palette");
      S.allThreads = pal.threads;
      const box = $("threadPick"); box.innerHTML = "";
      pal.threads.forEach((t, i) => {
        const l = document.createElement("label");
        const cb = document.createElement("input"); cb.type = "checkbox"; cb.checked = true; cb.dataset.i = i;
        const sw = document.createElement("i"); sw.style.background = t.hex;
        l.append(cb, sw, document.createTextNode(" " + t.name));
        box.append(l);
      });
    } catch (e) { toast("Could not load settings: " + e.message, "error"); }
  }
  async function loadAiStatus() {
    const pill = $("aiPill");
    try {
      const st = await api("/api/ai/status");
      const ai = st.providers.find((p) => p.name === "anthropic");
      S.aiAvailable = !!(ai && ai.available);
      S.aiMessage = ai ? ai.message : "";
      pill.textContent = S.aiAvailable ? "AI connected" : "AI not connected";
      pill.className = "pill " + (S.aiAvailable ? "ok" : "off");
      $("aiNoticeText").textContent = S.aiMessage;
    } catch (e) {
      pill.textContent = "server offline"; pill.className = "pill off";
    }
  }

  // ---------- canvas input ----------
  function bindCanvas() {
    canvas.addEventListener("wheel", (e) => {
      e.preventDefault();
      const r = canvas.getBoundingClientRect();
      setZoom(S.zoom * (e.deltaY < 0 ? 1.15 : 1 / 1.15), e.clientX - r.left, e.clientY - r.top);
      draw();
    }, { passive: false });
    canvas.addEventListener("pointerdown", (e) => {
      canvas.setPointerCapture(e.pointerId);
      S.pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (S.pointers.size === 1) S.drag = { x: e.clientX, y: e.clientY, ox: S.ox, oy: S.oy };
      if (S.pointers.size === 2) {
        const [a, b] = [...S.pointers.values()];
        S.pinch = { d: Math.hypot(a.x - b.x, a.y - b.y), z: S.zoom };
        S.drag = null;
      }
    });
    canvas.addEventListener("pointermove", (e) => {
      const r = canvas.getBoundingClientRect();
      if (S.pointers.has(e.pointerId)) S.pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (S.pointers.size === 2 && S.pinch) {
        const [a, b] = [...S.pointers.values()];
        const d = Math.hypot(a.x - b.x, a.y - b.y);
        const cx = (a.x + b.x) / 2 - r.left, cy = (a.y + b.y) / 2 - r.top;
        setZoom(S.pinch.z * d / S.pinch.d, cx, cy);
        draw();
      } else if (S.drag && S.pointers.size === 1) {
        S.ox = S.drag.ox + (e.clientX - S.drag.x);
        S.oy = S.drag.oy + (e.clientY - S.drag.y);
        draw();
      }
    });
    const end = (e) => {
      S.pointers.delete(e.pointerId);
      if (S.pointers.size < 2) S.pinch = null;
      if (S.pointers.size === 0) S.drag = null;
    };
    canvas.addEventListener("pointerup", end);
    canvas.addEventListener("pointercancel", end);
  }

  // ---------- wiring ----------
  function bind() {
    $("fileInput").addEventListener("change", (e) => loadFile(e.target.files[0]));
    $("toAi").addEventListener("click", () => go("ai"));
    $("aiBtn").addEventListener("click", () => {
      if (!S.aiAvailable) { showAiNotice(S.aiMessage || "AI analysis is not connected yet."); return; }
      runAnalysis("ai");
    });
    $("useLocal").addEventListener("click", () => runAnalysis("local"));
    $("applyAi").addEventListener("click", applyPlan);
    $("updateStitches").addEventListener("click", applyPlan);
    $("dlPattern").addEventListener("click", () => S.apply && download(S.apply.pattern, S.artName.replace(/\.[^.]+$/, "") + ".pattern.json"));
    $("dlPlan").addEventListener("click", () => S.plan && download(S.plan, S.artName.replace(/\.[^.]+$/, "") + ".analysis.json"));
    for (const b of $("viewSeg").querySelectorAll("button")) b.addEventListener("click", () => setMode(b.dataset.view));
    for (const b of $("stepNav").querySelectorAll("button")) b.addEventListener("click", () => go(b.dataset.go));
    $("showArt").addEventListener("change", (e) => { S.showArt = e.target.checked; draw(); });
    $("showHoop").addEventListener("change", (e) => { S.showHoop = e.target.checked; draw(); });
    $("showArrows").addEventListener("change", (e) => { S.showArrows = e.target.checked; draw(); });
    $("zoomIn").addEventListener("click", () => { setZoom(S.zoom * 1.25, S.cw / 2, S.ch / 2); draw(); });
    $("zoomOut").addEventListener("click", () => { setZoom(S.zoom * .8, S.cw / 2, S.ch / 2); draw(); });
    $("fitBtn").addEventListener("click", () => { fit(); draw(); });
    $("playBtn").addEventListener("click", play);
    $("pauseBtn").addEventListener("click", pause);
    $("resetBtn").addEventListener("click", reset);
    $("speed").addEventListener("input", (e) => { S.speed = Number(e.target.value); $("speedLabel").textContent = S.speed; });
    $("scrub").addEventListener("input", (e) => { S.pos = Number(e.target.value); S.playing = false; draw(); });
    $("kColors").addEventListener("input", (e) => { $("kLabel").textContent = e.target.value; });
    $("widthMm").addEventListener("change", () => { if (S.plan) toast("Width changed: analyse again to apply it."); });
    bindCanvas();
    new ResizeObserver(() => { sizeCanvas(); draw(); }).observe(wrap);
  }

  function init() {
    sizeCanvas(); setZoom(.5);
    bind();
    loadSettings();
    loadAiStatus();
    go("upload");
    requestAnimationFrame(tick);
  }
  init();
})();
