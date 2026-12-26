// Dark-mode screenshots of what scripts/showcase.py ran.
//
//   ADMIN_PASSWORD=... CHROME=/path/to/chromium node scripts/showcase-screens.mjs showcase-output/manifest.json
//
// Needs puppeteer-core (npm install puppeteer-core). Screenshots go next to the
// manifest: <set>/screenshots/*.png
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

// Resolve puppeteer-core from the current directory (where npm install ran) or next to this script.
const require = createRequire(path.join(process.cwd(), "noop.js"));
const puppeteer = require("puppeteer-core");

const manifestPath = process.argv[2] || "showcase-output/manifest.json";
const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
const outRoot = path.dirname(manifestPath);
const UI = process.env.TETRATRACE_UI || "http://localhost:8711";
const slug = (s) => s.replace(/[^\w.]+/g, "-").replace(/^-|-$/g, "").slice(0, 80);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const browser = await puppeteer.launch({
  executablePath: process.env.CHROME || "chromium",
  args: ["--no-sandbox", "--force-dark-mode"],
  defaultViewport: { width: 1600, height: 1000 },
});
const page = await browser.newPage();
await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: "dark" }]);
await page.evaluateOnNewDocument(() => localStorage.setItem("theme", "dark"));

async function shot(file, { full = true, wait = 2500 } = {}) {
  await sleep(wait);
  await page.screenshot({ path: file, fullPage: full });
  console.log("  " + file);
}

// Sign in through the real form.
await page.goto(`${UI}/login`, { waitUntil: "networkidle2" });
const first = manifest[0];
fs.mkdirSync(path.join(outRoot, first.set, "screenshots"), { recursive: true });
await shot(path.join(outRoot, first.set, "screenshots", "00-sign-in.png"), { full: false });
await page.type('input[autocomplete="username"]', "admin");
await page.type('input[autocomplete="current-password"]', process.env.ADMIN_PASSWORD || "");
await Promise.all([page.waitForNavigation({ waitUntil: "networkidle2" }).catch(() => {}), page.keyboard.press("Enter")]);
await sleep(2000);

for (const set of manifest) {
  const dir = path.join(outRoot, set.set, "screenshots");
  fs.mkdirSync(dir, { recursive: true });
  console.log(`== ${set.set}`);
  await page.goto(`${UI}/folder/${set.folder_id}`, { waitUntil: "networkidle2" });
  await shot(path.join(dir, "01-case-folder.png"), { wait: 4000 });
  // Rename dialog (pencil on the first row) and the time zone toggle in the top bar.
  const pencil = await page.$('button[aria-label^="Rename"]');
  if (pencil) {
    await pencil.click();
    await shot(path.join(dir, "01b-rename-dialog.png"), { full: false, wait: 1200 });
    await page.keyboard.press("Escape");
    await sleep(500);
  }
  if (set === manifest[0]) {
    const tz = await page.$(".tz-toggle");
    if (tz) {
      await tz.hover();
      await shot(path.join(dir, "01c-time-zone-toggle.png"), { full: false, wait: 800 });
    }
    const gear = await page.$('button .mdi-cog-outline');
    if (gear) {
      await gear.click();
      await shot(path.join(dir, "01d-settings-time-zone.png"), { full: false, wait: 1500 });
      await page.keyboard.press("Escape");
      await sleep(500);
    }
  }
  let n = 2;
  for (const [name, folder] of set.workflows) {
    await page.goto(`${UI}/folder/${folder}`, { waitUntil: "networkidle2" });
    await shot(path.join(dir, `${String(n++).padStart(2, "0")}-workflow-${slug(name)}.png`), { wait: 4000 });
  }
  let m = 1;
  for (const r of set.reports) {
    if (!/\.txt$/.test(r.name)) continue; // the text reports; CSV/JSON are saved as files
    await page.goto(`${UI}/folder/${r.folder_id}/file/${r.file_id}`, { waitUntil: "networkidle2" });
    await shot(path.join(dir, `report-${String(m++).padStart(3, "0")}-${slug(r.name)}.png`));
  }
}

// Admin pages: users and the audit log (filled by everything above).
const adminDir = path.join(outRoot, "admin");
fs.mkdirSync(adminDir, { recursive: true });
await page.goto(`${UI}/admin`, { waitUntil: "networkidle2" });
await shot(path.join(adminDir, "users.png"));
const tabs = await page.$$(".v-tab");
for (const tab of tabs) {
  if ((await (await tab.getProperty("innerText")).jsonValue()).includes("Audit")) {
    await tab.click();
    await shot(path.join(adminDir, "audit-log.png"));
  }
}
await browser.close();
