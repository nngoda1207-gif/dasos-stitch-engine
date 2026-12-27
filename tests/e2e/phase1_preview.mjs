import chromium from "@sparticuz/chromium";
import puppeteer from "puppeteer-core";
import fs from "fs";
// Repo-relative paths, configurable server URL and artifact folder.
import { fileURLToPath } from "node:url";
import path from "node:path";
const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, "..", "..");
const BASE = process.env.DASOS_BASE_URL || BASE;
const ART = process.env.DASOS_E2E_ARTIFACTS || path.join(HERE, "artifacts");

const OUT = path.join(ART, "phase1");
fs.mkdirSync(OUT, { recursive: true });
const SAMPLE = path.join(ROOT, "samples", "simple_line_drawing.png");
const report = { consoleErrors: [], pageErrors: [], checks: {} };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const browser = await puppeteer.launch({
  args: chromium.args,
  executablePath: await chromium.executablePath(),
  headless: true,
  defaultViewport: { width: 1440, height: 900, deviceScaleFactor: 1 },
});
const page = await browser.newPage();
page.on("console", (m) => { if (m.type() === "error") report.consoleErrors.push(m.text()); });
page.on("pageerror", (e) => report.pageErrors.push(String(e)));

await page.goto(BASE + "classic/", { waitUntil: "networkidle0" });
await page.waitForFunction(() => document.getElementById("enginePill").textContent.includes("connected"), { timeout: 10000 });
report.checks.enginePill = await page.$eval("#enginePill", (e) => e.textContent);
report.checks.profiles = await page.$$eval("#profile option", (os) => os.map((o) => o.value));

// Import the sample through the real file input.
const input = await page.$("#fileInput");
await input.uploadFile(SAMPLE);
await page.waitForFunction(() => document.getElementById("statusMsg").textContent.includes("Image loaded"), { timeout: 10000 });
report.checks.afterImport = await page.$eval("#fileName", (e) => e.textContent);
await page.screenshot({ path: `${OUT}/01-artwork-imported.png` });

// Generate with the real engine.
await page.click("#generateBtn");
await page.waitForFunction(() => document.getElementById("statusMsg").textContent.startsWith("Generated"), { timeout: 30000 });
report.checks.statusAfterGenerate = await page.$eval("#statusMsg", (e) => e.textContent);
report.checks.propsAfterGenerate = await page.$$eval("#props > *", (els) => els.map((e) => e.textContent));
report.checks.modeAfterGenerate = await page.$eval("#modeStitch", (e) => e.className);
report.checks.objects = await page.$$eval("#objects .item", (els) => els.map((e) => e.textContent));
report.checks.violations = await page.$$eval("#violations .item", (els) => els.map((e) => e.textContent));
await sleep(300);
await page.screenshot({ path: `${OUT}/02-stitch-preview.png` });

// Simulation: slow playback so the run is caught mid-way, then pause.
await page.click("#resetBtn");
await page.evaluate(() => { const s = document.getElementById("speed"); s.value = 4; s.dispatchEvent(new Event("input")); });
await page.click("#playBtn");
await sleep(2000);
await page.click("#pauseBtn");
const pausedAt = await page.$eval("#simCounter", (e) => e.textContent);
await page.screenshot({ path: `${OUT}/03-simulation-paused-midway.png` });
await sleep(1500);
const later = await page.$eval("#simCounter", (e) => e.textContent);
report.checks.counterWhilePlaying = "(sampled at pause) " + pausedAt;
report.checks.pauseHolds = pausedAt === later && pausedAt !== "56 / 56 stitches" && pausedAt !== "0 / 56 stitches";
report.checks.counterPaused = pausedAt;
report.checks.counterAfterPauseWait = later;

// Let it finish, confirm it stops at the end.
await page.click("#resetBtn");
await page.evaluate(() => { const s = document.getElementById("speed"); s.value = 400; s.dispatchEvent(new Event("input")); });
await page.click("#playBtn");
await page.waitForFunction(() => document.getElementById("statusMsg").textContent.includes("finished"), { timeout: 20000 });
report.checks.counterFinished = await page.$eval("#simCounter", (e) => e.textContent);

// Zoom and layer toggles.
await page.click("#zoomIn");
await page.click("#zoomIn");
report.checks.zoomLabel = await page.$eval("#zoomLabel", (e) => e.textContent);
await page.screenshot({ path: `${OUT}/04-zoomed-in.png` });
await page.click("#fitBtn");
await page.click("#showArt");
await sleep(150);
await page.screenshot({ path: `${OUT}/05-stitches-without-artwork.png` });
await page.click("#showArt");
await page.click("#modeArt");
await sleep(150);
await page.screenshot({ path: `${OUT}/06-artwork-mode-again.png` });

// Changing a setting marks the preview stale.
await page.click("#modeStitch");
await page.$eval("#widthMm", (e) => { e.value = "50"; e.dispatchEvent(new Event("change")); });
report.checks.staleStatus = await page.$eval("#statusMsg", (e) => e.textContent);

// Error path: a bad threshold is reported in the UI, not swallowed.
await page.$eval("#threshold", (e) => { e.value = "300"; });
await page.click("#generateBtn");
await page.waitForFunction(() => document.getElementById("statusMsg").classList.contains("error"), { timeout: 15000 });
report.checks.badInputStatus = await page.$eval("#statusMsg", (e) => e.textContent);

console.log(JSON.stringify(report, null, 2));
await browser.close();
const fails = [];
const need = (cond, msg) => { if (!cond) fails.push(msg); };
need(report.checks.statusAfterGenerate?.startsWith("Generated 56 stitches"), "phase1: generate should produce 56 stitches");
need(report.checks.pauseHolds === true, "phase1: pause should hold position");
need(report.checks.counterFinished === "56 / 56 stitches", "phase1: playback should finish at 56/56");
need(report.checks.badInputStatus?.includes("threshold"), "phase1: bad input should show a message");
need(report.pageErrors.length === 0, "phase1: no page errors");
if (fails.length) { console.error("FAILED:\n" + fails.join("\n")); process.exit(1); }
console.log("phase1_preview: all assertions passed");
