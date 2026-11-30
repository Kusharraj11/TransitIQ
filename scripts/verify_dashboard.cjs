/* Browser checks for both Delhi demo feeds. Use any Playwright Chromium installation. */
const assert = require("node:assert/strict");
const { mkdir } = require("node:fs/promises");
const { resolve } = require("node:path");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const cases = require("./demo_cases.json");

async function showDemo(page, url, info, demo) {
  const currentClock = new Intl.DateTimeFormat("en-GB", {
    timeZone: info.timezone, hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  });
  const before = currentClock.format();
  await page.goto(url);
  await page.locator(`#dataset-tag[data-state=${info.status}]`).waitFor();
  const date = { current: info.today, historical: info.service_end, upcoming: info.service_start };
  assert.equal(await page.locator("#date").inputValue(), date[info.status]);
  const clocks = info.status === "current" ? [before, currentClock.format()] : ["08:00"];
  assert.ok(clocks.includes(await page.locator("#time").inputValue()));
  assert.equal(await page.locator("#dataset-credit").isVisible(), info.source === "delhi-buses.zip");
  await page.locator("#route").selectOption(demo.route);
  await page.locator("#stop").selectOption(demo.stop);
  await page.locator("#date").fill(demo.date);
  await page.locator("#time").fill("08:00");
  await page.locator("#submit").click();
  await page.waitForFunction(
    (next) => document.querySelector("#next").textContent === next,
    demo.departures[0].slice(0, 5),
  );
}

async function main() {
  const url = process.env.TRANSITIQ_URL || "http://127.0.0.1:8000/dashboard";
  const screenshots = process.env.TRANSITIQ_SCREENSHOTS;
  const browser = await chromium.launch({ executablePath: process.env.TRANSITIQ_BROWSER });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 960 } });
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    const dataset = await page.request.get(new URL("/dataset/info", url).toString());
    assert.ok(dataset.ok(), `Dataset metadata returned ${dataset.status()}`);
    const info = await dataset.json();
    const demo = cases[info.source];
    assert.ok(demo, `No verification case for ${info.source}`);
    assert.equal(info.trips, demo.trips);
    await showDemo(page, url, info, demo);
    assert.equal(await page.locator("#scheduled").textContent(), `${demo.scheduled_wait.toFixed(1)} min`);
    assert.equal(await page.locator("#expected").textContent(), demo.displayed_typical_wait);
    assert.equal(await page.locator("#chart > div").count(), 24);
    assert.equal(await page.locator("#departure-table tbody tr").count(), 5);
    assert.equal(await page.locator("#headway-table tbody tr").count(), 4);
    console.log(`PASS ${info.source} badge, attribution, departure, waits, chart and reliability table`);
    await page.locator("#breaks").getByText(/(?:Overnight|Service) break/).first().waitFor();
    if (screenshots) {
      await mkdir(screenshots, { recursive: true });
      await page.screenshot({ path: resolve(screenshots, "dashboard.png"), fullPage: true });
    }

    await page.locator("#route").selectOption(demo.reverse_route);
    await page.waitForFunction(() => document.querySelector("#departure-table").hidden === false);
    assert.equal(await page.locator("#stop option").count() > 1, true);
    await page.locator("#stop").selectOption({ index: 1 });
    await page.locator("#time").fill("18:00");
    await page.locator("#submit").click();
    await page.waitForFunction(() => document.querySelector("#selection-tag").textContent.includes("Evening peak"));
    assert.equal(await page.locator("#departure-table tbody tr").count(), 5);
    console.log("PASS route, stop, date and time changes");

    await page.locator("#date").fill(demo.outside_date);
    await page.locator("#submit").click();
    await page.getByText("This date is outside the dataset calendar.", { exact: false }).waitFor();
    assert.equal(await page.locator("#scheduled").textContent(), "—");
    assert.equal(await page.locator("#departure-table").isHidden(), true);
    await page.route("**/eta?**", (request) => request.fulfill({
      status: 503, contentType: "application/json", body: '{"detail":"Demo API failure"}',
    }));
    await page.locator("#submit").click();
    await page.getByText("Could not load schedule. Demo API failure").waitFor();
    assert.deepEqual(errors, []);
    console.log("PASS out-of-coverage and API-error states without JavaScript exceptions");

    const mobile = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true });
    await showDemo(mobile, url, info, demo);
    const fits = await mobile.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
    assert.equal(fits, true);
    if (screenshots) await mobile.screenshot({ path: resolve(screenshots, "dashboard-mobile.png"), fullPage: true });
    console.log("PASS 390px mobile layout with no horizontal overflow");
    console.log("Browser: Chromium " + browser.version());
  } finally {
    await browser.close();
  }
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
