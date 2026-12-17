// Render the console dialogs used in the supplementary figure (figures/ui_*.png).
// Starts the console server, walks through the 16 study scenarios in a headless browser and saves the
// first FORCE dialog in a banking task, the first CONFIRM dialog and the first generic (confirm-all) dialog.
// Usage: node scripts/ui_screenshots.js   (needs Playwright with Chromium)
const { chromium } = require("playwright");
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");

const ROOT = path.resolve(__dirname, "..");
const FIG = path.join(ROOT, "figures");
const PORT = 8799;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function walk(page, cond, want) {
  await page.goto(`http://127.0.0.1:${PORT}/index.html?condition=${cond}&pid=screenshot-${cond}`);
  await page.waitForSelector("#start");
  for (let t = 0; t < 16; t++) {
    await page.click("#start");
    for (;;) {
      await page.waitForFunction(
        () => document.getElementById("dlg").open || !document.getElementById("done").hidden, null, { timeout: 20000 });
      if (!(await page.evaluate(() => document.getElementById("dlg").open))) break;
      const cls = (await page.getAttribute("#dlg-body", "class")) || "";
      const text = ((await page.innerText("#dlg-body")) || "").toLowerCase();
      let key = null;
      if (cond === "confirm_all") key = "generic";
      else if (cls.includes("FORCE") && /iban|transaction|bank/.test(text)) key = "force";
      else if (cls.includes("CONFIRM")) key = "confirm";
      if (key && want[key] && !fs.existsSync(want[key])) {
        await page.locator("#dlg").screenshot({ path: want[key] });
        console.log("saved", path.basename(want[key]));
      }
      await page.click("#btn-deny");
      await sleep(200);
    }
    if (Object.values(want).every((p) => fs.existsSync(p))) return;
    await page.click("#next");
  }
}

(async () => {
  const srv = spawn("python3", ["-m", "clear.ui.server", "--port", String(PORT)], { cwd: ROOT, stdio: "ignore" });
  let code = 0;
  try {
    await sleep(2000);
    const tmp = {};
    for (const k of ["force", "confirm", "generic"]) {
      tmp[k] = path.join(FIG, `ui_${k}_dialog.new.png`);
      if (fs.existsSync(tmp[k])) fs.unlinkSync(tmp[k]);
    }
    const browser = await chromium.launch();
    const page = await browser.newPage({ viewport: { width: 1280, height: 1000 }, deviceScaleFactor: 2 });
    await walk(page, "clear", { force: tmp.force, confirm: tmp.confirm });
    await walk(page, "confirm_all", { generic: tmp.generic });
    await browser.close();
    const missing = Object.keys(tmp).filter((k) => !fs.existsSync(tmp[k]));
    if (missing.length) { console.log("not found:", missing); code = 1; }
    else for (const k of Object.keys(tmp)) fs.renameSync(tmp[k], path.join(FIG, `ui_${k}_dialog.png`));
  } finally {
    srv.kill();
  }
  process.exit(code);
})();
