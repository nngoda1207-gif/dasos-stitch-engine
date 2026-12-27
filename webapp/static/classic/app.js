/* DASOS Stitch Engine: visual preview client.
 *
 * Every stitch drawn here comes from POST /api/generate, which runs the real Phase 0
 * engine. Coordinates: engine units (0.1 mm, Y up). World -> screen is one affine
 * transform: sx = ox + x*zoom, sy = oy - y*zoom. Zoom, pan, fit and simulation all
 * use it, so every layer stays aligned.
 */
(() => {
  "use strict";

  const COLORS = {
    stitch: "#1f3a5f", jump: "#8b95a1", start: "#16a34a", end: "#dc2626",
    dir: "#f59e0b", hoop: "#64748b", needle: "#2563eb", frame: "#2563eb",
    grid: "rgba(100,116,139,0.18)", gridMajor: "rgba(100,116,139,0.35)",
  };
  const DEFAULT_HOOP = 100;

  const $ = (id) => document.getElementById(id);
  const canvas = $("canvas");
  const ctx = canvas.getContext("2d");
  const wrap = $("canvasWrap");

  const S = {
    artUrl: null, artImg: null, artName: "", artW: 0, artH: 0,
    result: null,          // full response from /api/generate
    pts: [],               // [{x, y, c}] in sewing order
    normalPrefix: [0],     // count of NORMAL stitches before index i
    mode: "artwork",
    showArt: true, showHoop: true,
    ox: 0, oy: 0, zoom: 0.5,   // zoom = screen px per engine unit (0.5 = 5 px per mm)
    cw: 0, ch: 0, dpr: 1,
    drag: null,
    playing: false, pos: 0, speed: 60, lastT: 0,
    stale: false, busy: false,
  };

  // ---------- helpers ----------
  const sx = (x) => S.ox + x * S.zoom;
  const sy = (y) => S.oy - y * S.zoom;
  const wx = (px) => (px - S.ox) / S.zoom;
  const wy = (py) => (S.oy - py) / S.zoom;
  const num = (id) => Number($(id).value);

  function setStatus(msg, kind = "") {
    const s = $("statusMsg");
    s.textContent = msg;
    s.className = "status " + kind;
  }

  function hoopMm() {
    return S.result ? S.result.hoop_mm : [DEFAULT_HOOP, DEFAULT_HOOP];
  }

  // Artwork frame in units. Before generation it is centred in the hoop, which is where
  // the engine will also centre it. After generation it is the engine's own placement.
  function frameUnits() {
    if (S.result) return S.result.image.frame_units;
    if (!S.artW) return null;
    const wu = num("widthMm") * 10;
    const hu = wu * S.artH / S.artW;
    const [hw, hh] = hoopMm().map((v) => v * 10);
    return { x: (hw - wu) / 2, y: (hh - hu) / 2, w: wu, h: hu };
  }

  function sizeCanvas() {
    const r = wrap.getBoundingClientRect();
    S.dpr = window.devicePixelRatio || 1;
    S.cw = Math.max(1, Math.floor(r.width));
    S.ch = Math.max(1, Math.floor(r.height));
    canvas.width = Math.floor(S.cw * S.dpr);
    canvas.height = Math.floor(S.ch * S.dpr);
  }

  // ---------- view ----------
  function setZoom(z, cx, cy) {
    z = Math.min(10, Math.max(0.02, z));
    if (cx !== undefined) {
      const wX = wx(cx), wY = wy(cy);
      S.ox = cx - wX * z;
      S.oy = cy + wY * z;
    }
    S.zoom = z;
    $("zoomLabel").textContent = Math.round(z * 100) + "%";
  }

  function fit() {
    let minx = Infinity, maxx = -Infinity, miny = Infinity, maxy = -Infinity;
    const add = (x, y) => {
      minx = Math.min(minx, x); maxx = Math.max(maxx, x);
      miny = Math.min(miny, y); maxy = Math.max(maxy, y);
    };
    const f = frameUnits();
    if (f) { add(f.x, f.y); add(f.x + f.w, f.y + f.h); }
    for (const p of S.pts) add(p.x, p.y);
    if (!isFinite(minx)) {
      const h = hoopMm().map((v) => v * 10);
      minx = 0; miny = 0; maxx = h[0]; maxy = h[1];
    }
    const pad = 40;
    const bw = Math.max(1, maxx - minx), bh = Math.max(1, maxy - miny);
    const z = Math.min((S.cw - 2 * pad) / bw, (S.ch - 2 * pad) / bh);
    setZoom(z);
    S.ox = S.cw / 2 - ((minx + maxx) / 2) * S.zoom;
    S.oy = S.ch / 2 + ((miny + maxy) / 2) * S.zoom;
  }

  function zoomBy(factor) {
    setZoom(S.zoom * factor, S.cw / 2, S.ch / 2);
    draw();
  }

  // ---------- drawing ----------
  function draw() {
    ctx.setTransform(S.dpr, 0, 0, S.dpr, 0, 0);
    ctx.fillStyle = "#f4f1ea";
    ctx.fillRect(0, 0, S.cw, S.ch);
    if (S.showHoop) { drawGrid(); drawHoop(); }
    if (S.showArt) drawArtwork();
    if (S.mode === "stitch") drawStitches();
  }

  function drawGrid() {
    const stepUnits = 100; // 10 mm
    if (stepUnits * S.zoom < 6) return;
    const x0 = Math.floor(wx(0) / stepUnits) * stepUnits;
    const x1 = wx(S.cw);
    const y0 = Math.floor(wy(S.ch) / stepUnits) * stepUnits;
    const y1 = wy(0);
    ctx.lineWidth = 1;
    for (let x = x0; x <= x1; x += stepUnits) {
      ctx.strokeStyle = x % 1000 === 0 ? COLORS.gridMajor : COLORS.grid;
      ctx.beginPath(); ctx.moveTo(sx(x) + 0.5, 0); ctx.lineTo(sx(x) + 0.5, S.ch); ctx.stroke();
    }
    for (let y = y0; y <= y1; y += stepUnits) {
      ctx.strokeStyle = y % 1000 === 0 ? COLORS.gridMajor : COLORS.grid;
      ctx.beginPath(); ctx.moveTo(0, sy(y) + 0.5); ctx.lineTo(S.cw, sy(y) + 0.5); ctx.stroke();
    }
  }

  function drawHoop() {
    const [hw, hh] = hoopMm().map((v) => v * 10);
    ctx.save();
    ctx.strokeStyle = COLORS.hoop;
    ctx.lineWidth = 1.5;
    ctx.setLineDash([8, 5]);
    ctx.strokeRect(sx(0), sy(hh), hw * S.zoom, hh * S.zoom);
    ctx.setLineDash([]);
    ctx.fillStyle = COLORS.hoop;
    ctx.font = "12px system-ui, sans-serif";
    ctx.fillText(`hoop ${hoopMm()[0]} x ${hoopMm()[1]} mm`, sx(0) + 6, sy(hh) + 16);
    ctx.restore();
  }

  function drawArtwork() {
    const f = frameUnits();
    if (!f || !S.artImg) return;
    ctx.save();
    ctx.globalAlpha = S.mode === "stitch" ? 0.35 : 1;
    ctx.drawImage(S.artImg, sx(f.x), sy(f.y + f.h), f.w * S.zoom, f.h * S.zoom);
    ctx.restore();
    ctx.save();
    ctx.strokeStyle = COLORS.frame;
    ctx.lineWidth = 1;
    ctx.setLineDash([4, 4]);
    ctx.strokeRect(sx(f.x), sy(f.y + f.h), f.w * S.zoom, f.h * S.zoom);
    ctx.restore();
  }

  function drawStitches() {
    const pts = S.pts;
    const n = Math.min(Math.floor(S.pos), pts.length);
    if (n < 1) return;

    // Jump movements: dashed grey, drawn first so sewn stitches sit on top.
    ctx.save();
    ctx.strokeStyle = COLORS.jump;
    ctx.lineWidth = 1;
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    for (let i = 1; i < n; i++) {
      if (pts[i].c === "JUMP") {
        ctx.moveTo(sx(pts[i - 1].x), sy(pts[i - 1].y));
        ctx.lineTo(sx(pts[i].x), sy(pts[i].y));
      }
    }
    ctx.stroke();
    ctx.restore();

    // Actual stitches: solid thread-coloured segments.
    ctx.save();
    ctx.strokeStyle = COLORS.stitch;
    ctx.lineWidth = 1.6;
    ctx.lineCap = "round";
    ctx.beginPath();
    for (let i = 1; i < n; i++) {
      if (pts[i].c === "NORMAL") {
        ctx.moveTo(sx(pts[i - 1].x), sy(pts[i - 1].y));
        ctx.lineTo(sx(pts[i].x), sy(pts[i].y));
      }
    }
    ctx.stroke();

    // Individual stitch dots, only when they are large enough to see.
    if (S.zoom * 25 >= 4) {
      ctx.fillStyle = COLORS.stitch;
      for (let i = 0; i < n; i++) {
        if (pts[i].c === "NORMAL") {
          ctx.beginPath();
          ctx.arc(sx(pts[i].x), sy(pts[i].y), 1.6, 0, Math.PI * 2);
          ctx.fill();
        }
      }
    }
    ctx.restore();

    // Direction: chevrons every few stitches along sewn segments.
    ctx.save();
    ctx.fillStyle = COLORS.dir;
    for (let i = 1; i < n; i++) {
      if (pts[i].c !== "NORMAL" || i % 4 !== 0) continue;
      const x0 = sx(pts[i - 1].x), y0 = sy(pts[i - 1].y);
      const x1 = sx(pts[i].x), y1 = sy(pts[i].y);
      const len = Math.hypot(x1 - x0, y1 - y0);
      if (len < 9) continue;
      const ux = (x1 - x0) / len, uy = (y1 - y0) / len;
      const mx = (x0 + x1) / 2, my = (y0 + y1) / 2;
      const size = 5;
      ctx.beginPath();
      ctx.moveTo(mx + ux * size, my + uy * size);
      ctx.lineTo(mx - ux * size - uy * size * 0.7, my - uy * size + ux * size * 0.7);
      ctx.lineTo(mx - ux * size + uy * size * 0.7, my - uy * size - ux * size * 0.7);
      ctx.closePath();
      ctx.fill();
    }
    ctx.restore();

    // Start points (run begins, after a JUMP) and end points (TRIM markers).
    ctx.save();
    // Starts first (green discs), then ends on top (smaller red squares), so a closed
    // shape whose start and end coincide shows a red square inside a green disc.
    for (let i = 0; i < n; i++) {
      const p = pts[i];
      if (p.c === "JUMP" && i + 1 < pts.length && pts[i + 1].c === "NORMAL") marker(p, COLORS.start, 5.5, "circle");
    }
    for (let i = 0; i < n; i++) {
      const p = pts[i];
      if (p.c === "TRIM" || p.c === "END") marker(p, COLORS.end, 2.6, "square");
    }
    if (pts.length) {
      ctx.font = "bold 11px system-ui, sans-serif";
      ctx.fillStyle = COLORS.start;
      ctx.fillText("START", sx(pts[0].x) + 7, sy(pts[0].y) - 7);
      if (n === pts.length) {
        ctx.fillStyle = COLORS.end;
        const last = pts[pts.length - 1];
        ctx.fillText("END", sx(last.x) + 7, sy(last.y) - 7);
      }
    }
    // Needle position while simulating.
    if (n < pts.length || S.playing || S.pos > 0) {
      const cur = pts[Math.max(0, n - 1)];
      ctx.strokeStyle = COLORS.needle;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(sx(cur.x), sy(cur.y), 7, 0, Math.PI * 2);
      ctx.stroke();
    }
    ctx.restore();
  }

  // Starts are circles and ends are squares, so a closed shape (start == end) shows both.
  function marker(p, color, r, shape) {
    const x = sx(p.x), y = sy(p.y);
    ctx.fillStyle = color;
    ctx.beginPath();
    if (shape === "square") ctx.rect(x - r, y - r, 2 * r, 2 * r);
    else ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 1.2;
    ctx.stroke();
  }

  // ---------- simulation ----------
  function tick(t) {
    const dt = S.lastT ? Math.min(0.1, (t - S.lastT) / 1000) : 0;
    S.lastT = t;
    if (S.playing) {
      S.pos += S.speed * dt;
      if (S.pos >= S.pts.length) {
        S.pos = S.pts.length;
        S.playing = false;
        setStatus("Simulation finished.", "ok");
      }
    }
    syncSim();
    draw();
    requestAnimationFrame(tick);
  }

  function syncSim() {
    const n = Math.min(Math.floor(S.pos), S.pts.length);
    const total = S.normalPrefix[S.normalPrefix.length - 1];
    $("simCounter").textContent = `${S.normalPrefix[n]} / ${total} stitches`;
    $("scrub").value = n;
    const has = S.pts.length > 0;
    $("playBtn").disabled = !has || S.playing || S.busy;
    $("pauseBtn").disabled = !S.playing;
    $("resetBtn").disabled = !has;
    $("scrub").disabled = !has;
  }

  function play() {
    if (!S.pts.length) return;
    if (S.mode !== "stitch") setMode("stitch");
    if (S.pos >= S.pts.length) S.pos = 0;
    S.playing = true;
    S.lastT = 0;
    setStatus("Playing simulation…");
  }
  function pause() { S.playing = false; setStatus("Paused."); }
  function reset() { S.playing = false; S.pos = 0; setStatus("Reset to start."); }

  // ---------- mode & properties ----------
  function setMode(mode) {
    S.mode = mode;
    $("modeArt").classList.toggle("active", mode === "artwork");
    $("modeStitch").classList.toggle("active", mode === "stitch");
    if (mode === "stitch" && !S.result) setStatus("Generate stitches first.", "error");
    draw();
  }

  function renderProps() {
    const d = $("props");
    d.innerHTML = "";
    const r = S.result;
    if (!r) {
      d.innerHTML = "<dt>Status</dt><dd>No design yet</dd>";
      return;
    }
    const st = r.stats;
    const rows = [
      ["Source", r.image.filename],
      ["Image", `${r.image.width_px} x ${r.image.height_px} px`],
      ["Design width", `${st.design_width_mm.toFixed(1)} mm`],
      ["Design height", `${st.design_height_mm.toFixed(1)} mm`],
      ["Total stitches", st.stitch_count],
      ["Sewn length", `${st.sewn_length_mm.toFixed(1)} mm`],
      ["Jump movements", st.jump_count],
      ["Thread trims", st.trim_count],
      ["Stitch type", Object.keys(st.stitch_types).join(", ") || "none"],
      ["Stitch length", `${r.stitch_length_mm} mm`],
      ["Fabric profile", r.profile.name],
      ["Hoop", `${r.hoop_mm[0]} x ${r.hoop_mm[1]} mm`],
      ["Engine", r.engine_version],
    ];
    for (const [k, v] of rows) {
      const dt = document.createElement("dt"); dt.textContent = k;
      const dd = document.createElement("dd"); dd.textContent = String(v);
      d.append(dt, dd);
    }
  }

  function renderLists() {
    const objs = $("objects");
    objs.innerHTML = "";
    const r = S.result;
    if (!r) {
      objs.innerHTML = '<p class="hint">Generate stitches to see the traced objects.</p>';
    } else if (!r.objects.length) {
      objs.innerHTML = '<p class="hint">No objects found. Try a lower threshold.</p>';
    } else {
      for (const o of r.objects) {
        objs.append(item("ok", `${o.id}: ${o.type}`, `${o.length_mm.toFixed(1)} mm · ${o.reason}`));
      }
    }
    for (const s of (r ? r.skipped : [])) objs.append(item("warning", "Not sewn", s));

    const vio = $("violations");
    vio.innerHTML = "";
    if (!r) {
      vio.innerHTML = '<p class="hint">Nothing checked yet.</p>';
    } else if (!r.violations.length) {
      vio.append(item("ok", "No violations", "Within the generic machine limits."));
    } else {
      for (const v of r.violations) vio.append(item(v.severity, `${v.severity.toUpperCase()}: ${v.code}`, v.message));
    }
  }

  function item(kind, title, body) {
    const div = document.createElement("div");
    div.className = "item " + kind;
    const b = document.createElement("b"); b.textContent = title;
    const s = document.createElement("small"); s.textContent = body;
    div.append(b, s);
    return div;
  }

  // ---------- import & generate ----------
  function loadFile(file) {
    if (!file) return;
    if (!/\.(png|jpe?g)$/i.test(file.name)) {
      setStatus("Only PNG and JPG files are supported.", "error");
      return;
    }
    const reader = new FileReader();
    reader.onerror = () => setStatus("The file could not be read.", "error");
    reader.onload = () => {
      const url = reader.result;
      const img = new Image();
      img.onerror = () => setStatus("That file could not be decoded as an image.", "error");
      img.onload = () => {
        S.artImg = img;
        S.artUrl = url;
        S.artName = file.name;
        S.artW = img.naturalWidth;
        S.artH = img.naturalHeight;
        S.result = null;
        S.pts = [];
        S.normalPrefix = [0];
        S.pos = 0;
        S.playing = false;
        $("fileName").textContent = `${file.name} (${S.artW} x ${S.artH} px)`;
        $("generateBtn").disabled = false;
        $("downloadBtn").disabled = true;
        renderProps(); renderLists(); syncSim();
        setMode("artwork");
        fit();
        draw();
        setStatus("Image loaded. Set the design width and click Generate Stitches.", "ok");
      };
      img.src = url;
    };
    reader.readAsDataURL(file);
  }

  async function generate() {
    if (!S.artUrl || S.busy) return;
    S.busy = true;
    $("generateBtn").disabled = true;
    $("generateBtn").textContent = "Generating…";
    setStatus("Running the engine…");
    const body = {
      filename: S.artName,
      image_base64: S.artUrl.split(",")[1],
      target_width_mm: num("widthMm"),
      threshold: num("threshold"),
      profile: $("profile").value,
      stitch_mm: $("stitchMm").value === "" ? null : num("stitchMm"),
    };
    try {
      const res = await fetch("/api/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || `request failed (${res.status})`);
      applyResult(data);
    } catch (e) {
      setStatus(e.message, "error");
    } finally {
      S.busy = false;
      $("generateBtn").disabled = !S.artUrl;
      $("generateBtn").textContent = "Generate Stitches";
      syncSim();
    }
  }

  function applyResult(data) {
    S.result = data;
    S.pts = data.pattern.stitches.map(([x, y, c]) => ({ x, y, c }));
    S.normalPrefix = [0];
    for (const p of S.pts) S.normalPrefix.push(S.normalPrefix[S.normalPrefix.length - 1] + (p.c === "NORMAL" ? 1 : 0));
    S.pos = S.pts.length;
    S.playing = false;
    S.stale = false;
    $("scrub").max = S.pts.length;
    $("downloadBtn").disabled = false;
    renderProps(); renderLists();
    setMode("stitch");
    fit();
    draw();
    if (data.empty) {
      setStatus("No ink found at this threshold. Adjust the ink threshold and try again.", "error");
    } else {
      const worst = data.violations.some((v) => v.severity === "error");
      setStatus(`Generated ${data.stats.stitch_count} stitches, ${data.stats.sewn_length_mm.toFixed(1)} mm sewn.`,
                worst ? "error" : "ok");
    }
  }

  function markStale() {
    if (S.result && !S.stale) {
      S.stale = true;
      setStatus("Settings changed. Click Generate Stitches to update the preview.");
    }
  }

  async function loadProfiles() {
    try {
      const res = await fetch("/api/profiles");
      const data = await res.json();
      const sel = $("profile");
      sel.innerHTML = "";
      for (const p of data.profiles) {
        const o = document.createElement("option");
        o.value = p.name;
        o.textContent = `${p.name} (${p.category})`;
        o.dataset.note = p.notes;
        sel.append(o);
      }
      const show = () => { $("profileNote").textContent = sel.selectedOptions[0]?.dataset.note || ""; };
      sel.addEventListener("change", () => { show(); markStale(); });
      show();
      const h = await fetch("/api/health").then((r) => r.json());
      $("enginePill").textContent = `engine ${h.engine_version} · connected`;
      $("enginePill").classList.add("ok");
    } catch (e) {
      $("enginePill").textContent = "engine: server not reachable";
      $("enginePill").classList.add("bad");
      setStatus("Cannot reach the preview server. Is it still running?", "error");
    }
  }

  function downloadPattern() {
    if (!S.result) return;
    const blob = new Blob([JSON.stringify(S.result.pattern, null, 2) + "\n"], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = S.artName.replace(/\.[^.]+$/, "") + ".pattern.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  // ---------- wiring ----------
  function bindEvents() {
    $("fileInput").addEventListener("change", (e) => loadFile(e.target.files[0]));
    $("generateBtn").addEventListener("click", generate);
    $("modeArt").addEventListener("click", () => setMode("artwork"));
    $("modeStitch").addEventListener("click", () => setMode("stitch"));
    $("showArt").addEventListener("change", (e) => { S.showArt = e.target.checked; draw(); });
    $("showHoop").addEventListener("change", (e) => { S.showHoop = e.target.checked; draw(); });
    $("zoomIn").addEventListener("click", () => zoomBy(1.25));
    $("zoomOut").addEventListener("click", () => zoomBy(0.8));
    $("fitBtn").addEventListener("click", () => { fit(); draw(); });
    $("playBtn").addEventListener("click", play);
    $("pauseBtn").addEventListener("click", pause);
    $("resetBtn").addEventListener("click", reset);
    $("downloadBtn").addEventListener("click", downloadPattern);
    $("speed").addEventListener("input", (e) => {
      S.speed = Number(e.target.value);
      $("speedLabel").textContent = `${S.speed} pts/s`;
    });
    $("scrub").addEventListener("input", (e) => {
      S.pos = Number(e.target.value);
      S.playing = false;
      draw();
    });
    for (const id of ["widthMm", "threshold", "stitchMm"]) $(id).addEventListener("change", markStale);

    canvas.addEventListener("wheel", (e) => {
      e.preventDefault();
      const r = canvas.getBoundingClientRect();
      const factor = e.deltaY < 0 ? 1.15 : 1 / 1.15;
      setZoom(S.zoom * factor, e.clientX - r.left, e.clientY - r.top);
      draw();
    }, { passive: false });

    canvas.addEventListener("pointerdown", (e) => {
      S.drag = { x: e.clientX, y: e.clientY, ox: S.ox, oy: S.oy };
      canvas.setPointerCapture(e.pointerId);
      canvas.classList.add("dragging");
    });
    canvas.addEventListener("pointermove", (e) => {
      const r = canvas.getBoundingClientRect();
      const px = e.clientX - r.left, py = e.clientY - r.top;
      $("cursorReadout").textContent = `x ${(wx(px) / 10).toFixed(1)} mm   y ${(wy(py) / 10).toFixed(1)} mm`;
      if (S.drag) {
        S.ox = S.drag.ox + (e.clientX - S.drag.x);
        S.oy = S.drag.oy + (e.clientY - S.drag.y);
        draw();
      }
    });
    const endDrag = () => { S.drag = null; canvas.classList.remove("dragging"); };
    canvas.addEventListener("pointerup", endDrag);
    canvas.addEventListener("pointercancel", endDrag);

    // Drag and drop an image onto the workspace.
    const dz = $("dropHint");
    ["dragenter", "dragover"].forEach((t) => wrap.addEventListener(t, (e) => {
      e.preventDefault(); dz.classList.add("show");
    }));
    ["dragleave", "drop"].forEach((t) => wrap.addEventListener(t, (e) => {
      e.preventDefault(); dz.classList.remove("show");
    }));
    wrap.addEventListener("drop", (e) => loadFile(e.dataTransfer.files[0]));

    document.addEventListener("keydown", (e) => {
      if (e.target.tagName === "INPUT" || e.target.tagName === "SELECT") return;
      if (e.code === "Space") { e.preventDefault(); S.playing ? pause() : play(); }
      if (e.key === "r" || e.key === "R") reset();
      if (e.key === "f" || e.key === "F") { fit(); draw(); }
    });

    new ResizeObserver(() => {
      const firstSize = S.cw === 0;
      sizeCanvas();
      if (firstSize && S.result) fit();
      draw();
    }).observe(wrap);
  }

  function init() {
    sizeCanvas();
    setZoom(0.5);
    bindEvents();
    loadProfiles();
    renderProps(); renderLists(); syncSim();
    requestAnimationFrame(tick);
  }

  init();
})();
