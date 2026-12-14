import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { extname, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const dist = fileURLToPath(new URL("../dist/", import.meta.url));
const types = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".woff2": "font/woff2", ".svg": "image/svg+xml" };
const server = createServer(async (request, response) => {
  const pathname = new URL(request.url, "http://localhost").pathname;
  const file = resolve(dist, `.${pathname === "/" ? "/index.html" : pathname}`);
  if (!file.startsWith(dist.endsWith(sep) ? dist : `${dist}${sep}`)) {
    response.writeHead(403).end();
    return;
  }
  try {
    const body = await readFile(file);
    response.writeHead(200, { "Content-Type": types[extname(file)] || "application/octet-stream" }).end(body);
  } catch {
    response.writeHead(404).end();
  }
});

await new Promise((resolve, reject) => {
  server.once("error", reject);
  server.listen(0, "127.0.0.1", resolve);
});
const url = `http://127.0.0.1:${server.address().port}/`;
let browser;
try {
  browser = await chromium.launch(process.env.PLAYWRIGHT_CHANNEL ? { channel: process.env.PLAYWRIGHT_CHANNEL } : {});
  const context = await browser.newContext({ permissions: ["clipboard-read", "clipboard-write"], reducedMotion: "reduce" });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto(url);
  await page.evaluate(() => document.fonts.ready);
  for (const width of [375, 430, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    const headline = page.locator("#hero-heading");
    assert.equal(await headline.evaluate((el) => getComputedStyle(el).colorScheme), "dark");
    assert.equal(await headline.locator("span").last().evaluate((el) => getComputedStyle(el).color), "rgb(255, 120, 76)");
    assert.ok(await headline.evaluate((el) => el.offsetHeight <= 2 * parseFloat(getComputedStyle(el).lineHeight) + 1), `headline wraps at ${width}px`);
    assert.ok(await page.locator("#session button").evaluate((el) => el.getBoundingClientRect().bottom <= innerHeight), `plan below fold at ${width}px`);
  }
  assert.ok((await page.locator("main").innerText()).trim().split(/\s+/).length < 100, "keep the demo under 100 visible words");
  await page.locator("#session input[value=extra]").focus();
  await page.keyboard.press("Enter");
  assert.equal(await page.evaluate(() => document.activeElement.matches("#session button")), true, "Enter on a plan keeps focus in the demo");
  assert.match(await page.locator("#change").innerText(), /\+ 1$/);
  assert.equal(await page.locator(".chairs-restored figure:visible .results:last-of-type svg").count(), 5);
  assert.equal(await page.evaluate(() => document.getAnimations().length), 0);
  await page.keyboard.press("Enter");
  assert.match(await page.locator("#edge").innerText(), /40 lamps → 5 pages/);
  assert.equal(await page.locator("#lamps use:visible").count(), 40);
  assert.equal(await page.locator("#empty").isVisible(), true);
  assert.match(await page.locator("h1").innerText(), /40 lamps\.\s*5 pages\?/);
  await page.keyboard.press("Enter");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  assert.match(await page.locator("#change").innerText(), /ceil/);
  await page.keyboard.press("Enter");
  assert.match(await page.locator("#outcome").innerText(), /^Simulated lamp test passes$/);
  assert.match(await page.locator("#edge").innerText(), /40 lamps → 4 pages/);
  assert.equal(await page.locator("#empty").isVisible(), false);
  await page.keyboard.press("Enter");
  assert.equal(await page.locator("#install-command").isVisible(), true);
  console.info("PASS: the keyboard demo exposes the faulty plan, accepts the revision and opens setup without motion");
  const motion = await (await browser.newContext({ reducedMotion: "no-preference" })).newPage();
  await motion.goto(url);
  await motion.locator("#session button").click();
  assert.ok(await motion.evaluate(() => document.getAnimations().length) > 0, "the restored chairs animate");
  await motion.waitForFunction(() => document.getAnimations().every((animation) => animation.playState === "finished"), null, { timeout: 2000 });
  await motion.context().close();
  console.info("PASS: the restore animation plays once and stops");
  const copied = () => page.evaluate(() => navigator.clipboard.readText());
  for (const name of ["install"]) {
    const command = (await page.locator(`#${name}-command`).evaluate((element) => element.textContent)).trim();
    assert.match(command, /^uv tool install \S+\n(?:pgnd doctor\n)?pgnd start \S+ --agent claude$/);
    await page.locator(`#copy-${name}-command`).click();
    await page.waitForFunction((id) => document.querySelector(id).textContent.startsWith("Copied."), `#${name}-copy-status`);
    assert.equal(await copied(), command);
    assert.equal(await page.locator(`#copy-${name}-command`).isEnabled(), true);
  }
  console.log("PASS: real browser clipboard write/readback matches the visible install commands");

  const button = page.locator("#copy-install-command");
  await button.focus();
  await page.keyboard.press("Enter");
  await page.waitForFunction(() => document.querySelector("#install-copy-status").textContent.startsWith("Copied."));
  assert.equal(await page.evaluate(() => document.activeElement.id), "copy-install-command", "copying by keyboard keeps focus on the button");
  await page.keyboard.press("Tab");
  assert.match(await page.evaluate(() => document.activeElement.textContent.trim()), /^Browse the \d+ challenges$/);
  console.log("PASS: keyboard focus reaches the challenges link after the copy button");

  await page.evaluate(() => {
    Object.defineProperty(navigator.clipboard, "writeText", { configurable: true, value: async () => { throw new DOMException("denied", "NotAllowedError"); } });
  });
  await button.click();
  await page.waitForFunction(() => document.querySelector("#install-copy-status").textContent.includes("copy them manually"));
  assert.equal(await button.isEnabled(), true);
  console.log("PASS: simulated clipboard rejection offers manual copying and restores the button");

  await page.goto(`${url}challenges.html`);
  const cards = page.locator(".challenge-card");
  const visibleCards = () => cards.evaluateAll((all) => all.filter((card) => !card.hidden).map((card) => card.dataset.challenge));
  const total = await cards.count();
  const pageCount = Math.ceil(total / 5);
  const first = await visibleCards();
  assert.equal(first.length, Math.min(5, total));
  assert.equal(await page.locator("#catalog-page").innerText(), `Page 1 of ${pageCount}`);
  const seen = [...first];
  for (let p = 2; p <= pageCount; p++) {
    await page.locator("#catalog-next").click();
    const shown = await visibleCards();
    assert.ok(shown.length > 0 && shown.length <= 5);
    seen.push(...shown);
  }
  assert.equal(new Set(seen).size, total);
  assert.equal(await page.locator("#catalog-next").isDisabled(), true);
  assert.equal(await page.evaluate(() => document.activeElement?.id), "catalog-prev");
  await page.locator('[data-filter="beginner"]').click();
  assert.equal(await page.locator("#catalog-page").innerText().then((t) => t.startsWith("Page 1 of")), true);
  await page.locator('[data-filter="all"]').click();
  console.log(`PASS: the catalog shows five per page; paging reaches all ${total} challenges; filters reset to page one`);

  for (const path of ["", "challenges.html", "why.html", "status.html"]) {
    await page.goto(url + path);
    for (const colorScheme of ["light", "dark"]) {
      await page.emulateMedia({ colorScheme });
      for (const width of [320, 375, 1440]) {
        await page.setViewportSize({ width, height: 1000 });
        const overflow = await page.evaluate(() => [...document.querySelectorAll("body *")].filter((element) => {
          const box = element.getBoundingClientRect();
          return box.width > 0 && box.right > innerWidth + 1 && getComputedStyle(element).position !== "absolute" && !element.closest(".overflow-x-auto");
        }).map((element) => `${element.tagName}.${element.className}`).slice(0, 8));
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false, `${path || "index"} ${colorScheme} ${width}px overflow: ${overflow.join(", ")}`);
      }
    }
  }
  console.log("PASS: every page holds at 320px, 375px and desktop with no horizontal overflow in either color preference");

  await page.goto(url);
  await page.setViewportSize({ width: 320, height: 1000 });
  await page.locator("#install summary").click();
  await page.evaluate(() => { document.documentElement.style.fontSize = "24px"; });
  const clipped = await page.evaluate(() => [...document.querySelectorAll(".term *")].filter((element) => {
    const box = element.getBoundingClientRect();
    return box.width > 0 && box.right > element.closest(".term").getBoundingClientRect().right + 1;
  }).map((element) => element.textContent.slice(0, 40)));
  assert.deepEqual(clipped, [], "setup commands are clipped when text is enlarged");
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false, "enlarged text overflows the page");
  console.log("PASS: at 320px with text enlarged to 150%, setup text wraps instead of being clipped");

  const unavailable = await browser.newContext();
  await unavailable.addInitScript(() => Object.defineProperty(navigator, "clipboard", { value: undefined }));
  const unavailablePage = await unavailable.newPage();
  unavailablePage.on("pageerror", (error) => errors.push(error.message));
  await unavailablePage.goto(`${url}#install`);
  assert.equal(await unavailablePage.locator("#copy-install-command").isHidden(), true);
  assert.equal(await unavailablePage.locator("#install-command").isVisible(), true);
  console.log("PASS: unavailable clipboard keeps the commands readable and hides the control");

  const noScript = await browser.newContext({ javaScriptEnabled: false });
  const staticPage = await noScript.newPage();
  staticPage.on("pageerror", (error) => errors.push(error.message));
  await staticPage.goto(url);
  assert.equal(await staticPage.locator("#session form").isHidden(), true);
  await staticPage.locator("#install summary").click();
  assert.equal(await staticPage.locator("#copy-install-command").isHidden(), true);
  assert.equal(await staticPage.locator("#install-command").isVisible(), true);
  assert.equal(await staticPage.getByRole("link", { name: /Browse the \d+ challenges/ }).isVisible(), true);
  await staticPage.goto(`${url}challenges.html`);
  assert.equal(await staticPage.locator(".challenge-card:visible").count(), await staticPage.locator(".challenge-card").count());
  assert.equal(await staticPage.locator(".catalog-pager").isHidden(), true);
  assert.deepEqual(errors, []);
  console.log("PASS: no-JavaScript commands, links and every challenge remain available; no page errors");
} finally {
  await browser?.close();
  await new Promise((resolve, reject) => server.close((error) => error ? reject(error) : resolve()));
}
