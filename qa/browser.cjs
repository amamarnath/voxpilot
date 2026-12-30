/* Optional real-browser smoke test. The default run uses a fresh Chromium profile. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

async function check(chromium, url, destination, executablePath) {
  const browser = await chromium.launch({headless: true, executablePath});
  const shots = destination || "var/screens";
  fs.mkdirSync(shots, {recursive: true});
  try {
    for (const width of [1366, 390]) {
      const page = await browser.newPage({viewport: {width, height: width < 500 ? 844 : 850}});
      page.setDefaultTimeout(6000);
      const errors = [];
      page.on("pageerror", e => errors.push(e.message));
      page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
      await page.goto(url);
      await page.waitForSelector(".entry");
      const shot = name => page.screenshot({path: path.join(shots, width + "-" + name + ".png"), fullPage:true});
      const waitFor = async (sel, value) => {
        await page.waitForFunction(([s,v]) => document.querySelector(s).textContent === v, [sel,value]);
      };
      const clickAndCheck = async (sel,n) => {
        await page.click(sel);
        await waitFor("#count", String(n) + (n === 1 ? " turn" : " turns"));
      };
      const fits = async () => assert.equal(await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth
      ), true);
      await fits();
      await shot("start");
      await clickAndCheck("#step", 1);
      await waitFor("#proposed", "Fri 8 · 10 AM");
      await clickAndCheck("#step", 2);
      await waitFor("#proposed", "Sat 9 · 10 AM");
      await waitFor("#confirmed", "No booking");
      await shot("proposed");
      await clickAndCheck("#step", 3);
      await waitFor("#confirmed", "Sat 9 · 10 AM");
      await fits();
      await shot("confirmed");
      await clickAndCheck("[data-slot=fri15]", 4);
      await waitFor("#confirmed", "Sat 9 · 10 AM");
      await clickAndCheck("#confirm", 5);
      await waitFor("#confirmed", "Fri 8 · 3 PM");
      await clickAndCheck("#cancel", 6);
      await clickAndCheck("#decline", 7);
      await waitFor("#confirmed", "Fri 8 · 3 PM");
      await clickAndCheck("#cancel", 8);
      await clickAndCheck("#confirm", 9);
      await waitFor("#confirmed", "No booking");
      await page.fill("#text", "சனிக்கிழமை காலை 10 மணிக்கு");
      await clickAndCheck("#send", 10);
      await waitFor("#proposed", "Sat 9 · 10 AM");
      await clickAndCheck("#staff", 11);
      assert.equal(await page.isDisabled("#send"), true);
      await page.click("#reset");
      await waitFor("#count", "0 turns");
      await waitFor("#confirmed", "No booking");
      assert.equal(await page.locator(".entry").count(), 1);
      assert.deepEqual(errors, []);
      console.log("UI passed at width",width);
      await page.close();
    }
  } finally { await browser.close(); }
}
module.exports = {check};
if (require.main === module) {
  check(require("playwright").chromium, process.argv[2] || "http://127.0.0.1:8765/")
    .catch(e => { console.error(e); process.exitCode=1; });
}
