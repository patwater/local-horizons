// Loads the demo page in Chromium and WebKit at three sizes, saves screenshots, fails on console errors.
import { chromium, webkit } from "playwright";
import { spawn } from "node:child_process";
import { mkdirSync } from "node:fs";

const sizes = [["home", 1024, 768], ["safari", 1024, 690], ["portrait", 768, 1024]];
const now = "2026-12-09T20:00:00Z"; // noon in La Crescenta, 1pm in Park City
mkdirSync("tests/shots", { recursive: true });
const server = spawn("python3", ["-m", "http.server", "8765"], { stdio: "ignore" });
await new Promise((r) => setTimeout(r, 800));
let failed = 0;
for (const [name, type] of [["chromium", chromium], ["webkit", webkit]]) {
  let browser;
  try { browser = await type.launch(); } catch (e) { console.warn("skip " + name + ": " + String(e.message).split("\n")[0]); continue; }
  for (const [label, w, h] of sizes) {
    const page = await browser.newPage({ viewport: { width: w, height: h } });
    const errors = [];
    page.on("pageerror", (e) => errors.push(String(e)));
    page.on("console", (m) => { if (m.type() === "error" && !/font|fonts\.g|ERR_|Failed to load resource/i.test(m.text())) errors.push(m.text()); });
    await page.goto("http://localhost:8765/?demo=1&now=" + encodeURIComponent(now), { waitUntil: "domcontentloaded" });
    await page.waitForTimeout(1200);
    await page.screenshot({ path: `tests/shots/${name}-${label}.png` });
    if (name === "chromium" && label === "home") {
      for (const v of ["grid", "gas", "fuel", "economy", "markets", "news", "events"]) {
        await page.click("#water", { position: { x: 200, y: 150 } });
        await page.waitForTimeout(250);
        await page.screenshot({ path: `tests/shots/view-${v}.png` });
      }
    }
    if (w >= 820 && h < w) {
      const overflow = await page.evaluate(() => document.documentElement.scrollHeight > window.innerHeight + 1);
      if (overflow) { console.error(`FAIL ${name} ${label}: page taller than screen`); failed++; }
    }
    if (errors.length) { console.error(`FAIL ${name} ${label}:`, errors); failed++; }
    await page.close();
  }
  await browser.close();
}
server.kill();
if (failed) process.exit(1);
console.log("screenshots ok");
