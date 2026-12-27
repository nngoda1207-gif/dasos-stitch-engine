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

const OUT = path.join(ART, "phase2"); fs.mkdirSync(OUT, { recursive: true });
const SAMPLE = path.join(ROOT, "samples", "color_art.png");
const report = { consoleErrors: [], pageErrors: [], checks: {} };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const text = (page, sel) => page.$eval(sel, (e) => e.textContent);
const visible = (page, sel) => page.$eval(sel, (e) => !e.hidden && e.offsetParent !== null);

const browser = await puppeteer.launch({ args: chromium.args, executablePath: await chromium.executablePath(), headless: true,
  defaultViewport: { width: 393, height: 852, deviceScaleFactor: 2, isMobile: true, hasTouch: true } });
const page = await browser.newPage();
page.on("console", (m) => { if (m.type() === "error") report.consoleErrors.push(m.text()); });
page.on("pageerror", (e) => report.pageErrors.push(String(e)));

await page.goto(BASE, { waitUntil: "networkidle0" });
await page.waitForFunction(() => document.getElementById("aiPill").textContent.startsWith("AI"), { timeout: 10000 });
report.checks.aiPill = await text(page, "#aiPill");
report.checks.profiles = await page.$$eval("#profile option", (o) => o.map((x) => x.value));
report.checks.threadChecks = await page.$$eval("#threadPick input", (o) => o.length);
await page.screenshot({ path: `${OUT}/m1-upload.png` });

// 1. Upload
await (await page.$("#fileInput")).uploadFile(SAMPLE);
await page.waitForFunction(() => document.getElementById("fileInfo").textContent.includes("400"), { timeout: 10000 });
report.checks.fileInfo = await text(page, "#fileInfo");

// 2. AI DIGITIZE with no key: must show the not-connected notice, not fake results.
await page.click('#stepNav button[data-go="ai"]');
await sleep(200);
await page.click("#aiBtn");
await sleep(400);
report.checks.aiNoticeVisible = await visible(page, "#aiNotice");
report.checks.aiNoticeText = await text(page, "#aiNoticeText");
report.checks.resultsHiddenWhileNoAi = await page.$eval("#results", (e) => e.hidden);
await page.screenshot({ path: `${OUT}/m2-ai-not-connected.png` });

// 3. Local analysis as the explicit fallback.
await page.click("#useLocal");
await page.waitForFunction(() => !document.getElementById("results").hidden, { timeout: 30000 });
await sleep(400);
report.checks.providerLine = await text(page, "#providerLine");
report.checks.facts = await page.$$eval("#facts dd", (o) => o.map((x) => x.textContent));
report.checks.regionCards = await page.$$eval("#regionList .card", (o) => o.length);
report.checks.swatches = await page.$$eval("#swatches .sw-chip", (o) => o.map((x) => x.textContent));
await page.evaluate(() => document.getElementById("step-ai").scrollIntoView());
await page.screenshot({ path: `${OUT}/m3-ai-results-top.png` });
await page.evaluate(() => document.getElementById("applyAi").scrollIntoView());
await page.screenshot({ path: `${OUT}/m4-ai-results-apply.png` });

// 4. Apply AI suggestions -> preview with stitches.
await page.click("#applyAi");
await page.waitForFunction(() => !document.getElementById("step-preview").hidden, { timeout: 30000 });
await sleep(300);
await page.click("#fitBtn");
await page.click("#resetBtn");
await page.click("#playBtn");
await sleep(1200);
report.checks.counterWhilePlaying = await text(page, "#simCounter");
report.checks.previewInfo = await text(page, "#previewInfo");
await page.screenshot({ path: `${OUT}/m5-preview-stitches.png` });
await page.click("#pauseBtn");

// 5. Edit design: adjust direction of the flat red region, preview hatch.
await page.click('#stepNav button[data-go="edit"]');
await sleep(300);
const cards = await page.$$eval("#editList .card", (o) => o.map((c) => c.querySelector("b").textContent));
report.checks.editCards = cards;
await page.evaluate(() => {
  const card = document.querySelector('#editList .card'); // first region
  const rng = card.querySelector('input[type=range]');
  rng.value = "30"; rng.dispatchEvent(new Event("input", { bubbles: true }));
});
await sleep(700);
report.checks.hatchSegments = await page.evaluate(() => "see screenshot");
await page.evaluate(() => document.querySelector('#editList .card').scrollIntoView());
await page.screenshot({ path: `${OUT}/m6-edit-direction.png` });

// 6. Export.
await page.click('#stepNav button[data-go="export"]');
await sleep(300);
report.checks.exportFacts = await page.$$eval("#exportFacts dd", (o) => o.map((x) => x.textContent));
report.checks.dlPatternEnabled = await page.$eval("#dlPattern", (e) => !e.disabled);
await page.screenshot({ path: `${OUT}/m7-export.png` });

// 7. Bad threshold style error path: unreadable file.
report.checks.toastNow = await text(page, "#toast");

// Desktop layout.
await page.setViewport({ width: 1366, height: 800, deviceScaleFactor: 1, isMobile: false, hasTouch: false });
await page.click('#stepNav button[data-go="ai"]');
await sleep(400);
await page.screenshot({ path: `${OUT}/d1-desktop-ai-results.png` });

console.log(JSON.stringify(report, null, 2));
await browser.close();
const fails = [];
const need = (cond, msg) => { if (!cond) fails.push(msg); };
need(report.checks.aiNoticeVisible === true, "phase2: AI without key must show the not-connected notice");
need(report.checks.resultsHiddenWhileNoAi === true, "phase2: no fake results without AI");
need(report.checks.regionCards === 5, "phase2: five region cards expected for the colour sample");
need(report.checks.dlPatternEnabled === true, "phase2: pattern download should be enabled after apply");
need(report.pageErrors.length === 0, "phase2: no page errors");
need(report.consoleErrors.length === 0, "phase2: no console errors");
if (fails.length) { console.error("FAILED:\n" + fails.join("\n")); process.exit(1); }
console.log("phase2_flow: all assertions passed");
