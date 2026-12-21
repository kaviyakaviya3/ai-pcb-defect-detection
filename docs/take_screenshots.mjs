// Usage (needs: npm i playwright-core @sparticuz/chromium, server running on :5000):
//   node docs/take_screenshots.mjs <output_dir> <sample_image_path>
import chromium from "@sparticuz/chromium";
import { chromium as pw } from "playwright-core";
const [out, sample] = process.argv.slice(2);
const base = "http://127.0.0.1:5000";
const browser = await pw.launch({ executablePath: await chromium.executablePath(), args: chromium.args, headless: true });
const page = await (await browser.newContext({ viewport: { width: 1366, height: 860 } })).newPage();
const shot = (name, full = true) => page.screenshot({ path: `${out}/${name}.png`, fullPage: full });
await page.goto(base + "/login"); await shot("01_login", false);
await page.goto(base + "/register"); await shot("02_register", false);
await page.goto(base + "/login");
await page.fill("#username", "demo"); await page.fill("#password", "DemoPass123");
await Promise.all([page.waitForURL("**/dashboard"), page.click("button[type=submit]")]);
await page.waitForTimeout(1200); await shot("03_dashboard");
await page.goto(base + "/upload"); await page.setInputFiles("#image", sample);
await page.waitForSelector("#previewImg", { state: "visible" }); await page.waitForTimeout(500); await shot("04_upload_preview", false);
await Promise.all([page.waitForURL("**/results/**"), page.click("#runBtn")]);
await page.waitForTimeout(800); await shot("05_results");
await page.check("input[value=wipe]"); await page.fill("#cmpSlider", "40"); await page.dispatchEvent("#cmpSlider", "input");
await page.locator("#compare").scrollIntoViewIfNeeded(); await page.waitForTimeout(300);
await page.locator("#compare").screenshot({ path: `${out}/06_image_comparison.png` });
await page.goto(base + "/history"); await shot("07_history");
await page.goto(base + "/history?result=FAIL&q=demo"); await shot("08_history_filtered", false);
await page.goto(base + "/analytics"); await page.waitForTimeout(1200); await shot("09_analytics");
await browser.close();
