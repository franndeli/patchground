// Site tests. `npm test` runs `astro build` first; these tests read the real output in dist/ and
// build two fixture repositories (community packs, empty registry) into temporary directories.

import assert from "node:assert/strict";
import { mkdtemp, mkdir, readFile, readdir, rm, stat, writeFile } from "node:fs/promises";
import { execFileSync } from "node:child_process";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import test, { after } from "node:test";
import { httpsUrl, loadCatalog, readPublicMetadata } from "../src/lib/catalog.mjs";
import { CHECKED_ON, PLATFORMS, QUOTES, ROWS } from "../src/lib/compare.mjs";
import { SESSION } from "../src/lib/session.mjs";
import { AGENTS, INSTALL, START } from "../src/lib/site.mjs";

const root = new URL("../../", import.meta.url);
const web = new URL("../", import.meta.url);
const dist = new URL("dist/", web);
const page = (name) => readFile(new URL(name, dist), "utf8");
const html = await page("index.html");
const challengesHtml = await page("challenges.html");
const whyHtml = await page("why.html");
const statusHtml = await page("status.html");
const pages = [html, challengesHtml, whyHtml, statusHtml];
const script = (await Promise.all(["catalog", "copy"].map((name) => readFile(new URL(`src/scripts/${name}.js`, web), "utf8")))).join("\n");
const assetNames = await readdir(new URL("_astro/", dist));
const css = (await Promise.all(assetNames.filter((n) => n.endsWith(".css")).map((n) => readFile(new URL(`_astro/${n}`, dist), "utf8")))).join("\n");
const matches = (source, pattern) => [...source.matchAll(pattern)];
const text = (source) => source.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
const decode = (source) => source.replace(/&quot;|&#34;/g, '"').replace(/&#39;/g, "'").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");
const inner = (source, id) => decode(source.match(new RegExp(`id="${id}"[^>]*>([\\s\\S]*?)</code>`))[1].replace(/<[^>]+>/g, ""));

// --- Fixture builds --------------------------------------------------------------------------

const scratch = await mkdtemp(join(tmpdir(), "pg-site-"));
after(() => rm(scratch, { recursive: true, force: true }));

async function buildFixture(name, { index, status }) {
  const repo = join(scratch, name);
  await mkdir(join(repo, "examples", "demo-bug"), { recursive: true });
  await mkdir(join(repo, "registry"), { recursive: true });
  await writeFile(join(repo, "examples", "demo-bug", "challenge.yaml"), [
    "id: demo-bug", "title: <b>x</b>", "summary: s", "type: debug", "languages: [python]", "tags: [t1, t2]",
    "difficulty: beginner", "timebox_minutes: 10", "provenance: handmade", "solution: solution/reference.patch",
    "checks:", "  hidden: checks/hidden",
  ].join("\n"));
  await writeFile(join(repo, "registry", "index.json"), JSON.stringify(index));
  await writeFile(join(repo, "registry", "status.json"), JSON.stringify(status));
  const out = join(scratch, `${name}-dist`);
  execFileSync(process.execPath, [fileURLToPath(new URL("node_modules/astro/bin/astro.mjs", web)), "build", "--outDir", out], {
    cwd: fileURLToPath(web), env: { ...process.env, PATCHGROUND_SITE_DATA: repo }, stdio: "pipe",
  });
  return {
    challenges: await readFile(join(out, "challenges.html"), "utf8"),
    status: await readFile(join(out, "status.html"), "utf8"),
    json: JSON.parse(await readFile(join(out, "catalog.json"), "utf8")),
  };
}

const community = await buildFixture("community", {
  index: { packs: [{
    name: "demo", description: "<i>c</i>", homepage: "https://example.test/demo", source: "javascript:alert(1)", stars: 42, forks: -3,
    verified_at: "2026-10-31T10:00:00+00:00", first_seen: "2026-10-01T00:00:00+00:00",
    challenges: [{ id: "b", title: "y", summary: "s", type: "feature", languages: ["go"], tags: ["t4"], difficulty: "advanced", timebox_minutes: 60, provenance: "generated", solution: "leak" }],
    tickets: { b: "javascript:alert(2)" },
  }] },
  status: { generated_at: "2026-10-31T10:00:00+00:00", seen: [
    { source: "https://github.com/x/good.git", result: "verified", checked_at: "2026-10-31T10:00:00+00:00", detail: "1 challenges", name: "good" },
    { source: "https://github.com/x/bad.git", result: "failed", failed_step: "broken_fails", failing_challenge: "c1", checked_at: "2026-10-31T10:00:00+00:00", detail: "pgnd validate failed <script>" },
    { source: "javascript:alert(3)", result: "failed" },
  ] },
});
const empty = await buildFixture("empty", { index: { packs: [] }, status: { generated_at: "1970-01-01T00:00:00+00:00", seen: [] } });

// --- Page structure and honesty --------------------------------------------------------------

test("all internal anchors exist, IDs are unique, one h1, skip link present", () => {
  for (const source of pages) {
    const ids = matches(source, /\bid="([^"]+)"/g).map((m) => m[1]);
    assert.equal(ids.length, new Set(ids).size);
    for (const [, id] of matches(source, /href="#([^"]+)"/g)) assert.ok(ids.includes(id), id);
    assert.equal(matches(source, /<h1\b/g).length, 1);
    assert.ok(/<html lang="en">/.test(source), String(/<html lang="en">/));
    assert.ok(/class="skip-link[^"]*" href="#main"/.test(source), String(/class="skip-link[^"]*" href="#main"/));
  }
});

test("the landing is only the hero, one real session, why it is fair, and install", () => {
  assert.deepEqual(matches(html, /<section class="([a-z]+)\b/g).map((m) => m[1]), ["hero", "loop", "fair", "install"]);
  const hero = html.match(/<section class="hero[\s\S]*?<\/section>/)[0];
  assert.match(text(hero), /Code got cheap\. Judgement didn’t\./);
  assert.equal(inner(hero, "hero-command"), `${INSTALL}\n${START}`);
  assert.match(text(hero), /You write the plan\.[\s\S]*Your agent writes the code\.[\s\S]*Sealed tests decide if it works\.[\s\S]*The report shows how you thought and worked\./);
  assert.ok(!/challenge-card|<blockquote|<table/.test(html), "the catalog, quotes and comparison live on their own pages");
  assert.ok(/href="\.\/challenges\.html"/.test(html) && /href="\.\/why\.html"/.test(html), "the moved pages are linked");
});

test("every session line is a whole line of the recorded output: lines are dropped, never reworded", async () => {
  const recording = await readFile(new URL("recorded-session.txt", import.meta.url), "utf8");
  const recorded = new Set(recording.split("\n"));
  for (const paragraph of recording.split(/\n\s*\n/)) recorded.add(paragraph.split("\n").map((line) => line.trim()).join(" "));
  const shown = SESSION.steps.flatMap((step) => [...step.lines, ...(step.file?.lines ?? [])]).filter(([kind]) => kind !== "gap" && kind !== "cut");
  assert.ok(shown.length > 40);
  for (const [kind, line] of shown) assert.ok(recorded.has(kind === "cmd" ? `$ ${line}` : line), `not in the recording: ${line}`);
});

test("the session shown is the CLI's own output: every command, the three parts, the rubric wording", async () => {
  const session = text(decode(html.match(/<section class="loop[\s\S]*?<\/section>/)[0].replace(/<\/?(?:mark|wbr)[^>]*>|<\/?span(?: class="term-token")?>/g, "")));
  assert.match(session, /Real output, abridged/);
  for (const [kind, line] of SESSION.steps.flatMap((step) => step.lines)) if (kind !== "gap" && kind !== "cut") assert.ok(session.includes(line.replace(/\s+/g, " ")), `not rendered: ${line}`);
  assert.match(session, /pgnd start pagination-last-page --agent pi[\s\S]*PLAN\.md[\s\S]*pgnd prompt[\s\S]*pgnd check[\s\S]*pgnd diff[\s\S]*pgnd submit/);
  assert.match(session, /Part 1: verified checks on the agent's code[\s\S]*Part 2: how you thought \(rubric\)[\s\S]*Part 3: how you worked \(process signals\)[\s\S]*Integrity[\s\S]*No overall score\./);
  const renderer = await readFile(new URL("src/patchground/report/render.py", root), "utf8");
  const criteria = matches(renderer.match(/_CRITERIA = \{[\s\S]*?\}/)[0], /: "([^"]+)"/g).map((m) => m[1]);
  assert.equal(criteria.length, 4);
  for (const criterion of criteria) assert.ok(session.includes(`- ${criterion}: met. `), criterion);
  for (const line of ["No model scored it.", "Canary observed:", "three separate parts, never combined."]) {
    assert.ok(renderer.includes(line) && session.includes(line), line);
  }
});

test("claims stay within what the CLI does today", () => {
  const landing = text(html);
  const install = html.match(/<section class="install[\s\S]*?<\/section>/)[0];
  assert.equal(inner(install, "install-command"), `${INSTALL}\npgnd doctor\n${START}`);
  assert.match(INSTALL, /^uv tool install git\+https:\/\/github\.com\/franndeli\/patchground@feat\/ai-native$/);
  assert.match(START, /^pgnd start [a-z-]+ --agent claude$/);
  assert.ok(/uv tool install patchground\b/.test(install), "the stable PyPI install is named");
  assert.match(landing, /Agent sessions are not released yet, so this installs the development branch/);
  assert.match(landing, /classic sessions, where you edit the code yourself/);
  assert.ok(landing.includes(AGENTS) && /Only pi is tested end to end so far/.test(landing), "agent CLIs and their test status");
  assert.match(landing, /Patchground is free and uploads nothing: no account, no API key, no built-in AI/);
  assert.match(landing, /Your agent’s own billing and data settings apply/);
  assert.match(landing, /the report flags signs that your agent went looking/);
  assert.match(landing, /No LLM grades you\./);
  assert.match(landing, /It is practice, not an exam\.[\s\S]*Nothing is proctored and the catalog is public/);
  assert.match(landing, /never added up into a score/);
  assert.match(landing, /not observed/);
  assert.match(install, /href="[^"]*skills\/patchground\/SKILL\.md">guide skill/);
  assert.match(install, /href="[^"]*README\.md#use-your-ai-assistant-as-a-guide-to-the-cli">Set it up/);
  assert.match(text(install), /does not solve the challenge unless you ask/);

  const catalog = text(challengesHtml);
  for (const m of catalog.matchAll(/pgnd pack (publish|add)/g)) assert.match(catalog.slice(Math.max(0, m.index - 200), m.index), /Planned/, m[0]);
  assert.ok(/Installing packs by name from the CLI is planned/.test(catalog), String(/Installing packs by name from the CLI is planned/));
  assert.ok(/No pull request/.test(catalog), String(/No pull request/));
  assert.ok(/not yet human-rated/.test(catalog), String(/not yet human-rated/));

  const forbidden = /\/Users\/|\/home\/|sk-[A-Za-z0-9]{20}|checks\/hidden|reference\.patch/;
  assert.ok(!forbidden.test(pages.join("") + css + script), String(forbidden));
});

test("nothing is loaded from another origin and scripts use no network or storage", () => {
  for (const source of pages) assert.ok(!/<(?:script|link|img|iframe|source)[^>]+(?:src|href)="(?:https?:)?\/\//i.test(source), String(/<(?:script|link|img|iframe|source)[^>]+(?:src|href)="(?:https?:)?\/\//i));
  assert.ok(!/url\(["']?(?:https?:)?\/\//i.test(css), "CSS loads a remote url()");
  assert.ok(!/\b(?:fetch|XMLHttpRequest|localStorage|sessionStorage|eval)\s*[.(]/.test(script), String(/\b(?:fetch|XMLHttpRequest|localStorage|sessionStorage|eval)\s*[.(]/));
});

test("every local asset and repository link resolves to an existing file", async () => {
  for (const source of pages) {
    for (const [, path] of matches(source, /(?:href|src)="(?:\.\/|\/)((?:_astro\/)?[^"#/][^"#]*)"/g)) {
      assert.ok((await stat(new URL(path, dist))).isFile(), path);
    }
    for (const [, path, fragment] of matches(source, /href="https:\/\/github\.com\/franndeli\/patchground\/blob\/main\/([^"#]+)(?:#([^"]+))?"/g)) {
      assert.ok((await stat(new URL(path, root))).isFile(), path);
      if (!fragment) continue;
      const headings = matches(await readFile(new URL(path, root), "utf8"), /^#+\s+(.+)$/gm).map((m) => m[1].toLowerCase().replace(/[^\w\s-]/g, "").trim().replace(/\s/g, "-"));
      assert.ok(headings.includes(fragment), `${path}#${fragment} is not a heading`);
    }
  }
});

test("the brand is the geometric patch mark, decorative and identical on every page", async () => {
  const favicon = await readFile(new URL("favicon.svg", dist), "utf8");
  const mark = /<a class="brand[^"]*"[^>]*><svg class="brand-logo[^"]*" viewBox="0 0 64 64" aria-hidden="true">/g;
  for (const source of pages) {
    assert.equal(source.match(mark).length, 2);
    for (const svg of source.match(/<svg[^>]*>/g)) assert.match(svg, /aria-hidden="true"/, svg);
  }
  assert.ok(/^<svg xmlns="http:\/\/www\.w3\.org\/2000\/svg"/.test(favicon), String(/^<svg xmlns="http:\/\/www\.w3\.org\/2000\/svg"/));
});

test("no font size below the 11px floor; reduced motion and focus styles exist", () => {
  const px = (value) => (value.endsWith("rem") ? parseFloat(value) * 16 : parseFloat(value));
  for (const [, value] of css.matchAll(/--text-[\w-]+:\s*([\d.]+(?:px|rem))/g)) assert.ok(px(value) >= 11, value);
  for (const [, value] of css.matchAll(/font-size:\s*([\d.]+(?:px|rem))/g)) assert.ok(px(value) >= 11, value);
  for (const [, value] of css.matchAll(/font-size:\s*([\d.]+)em\b/g)) assert.ok(Number(value) >= 1, `${value}em shrinks text`);
  assert.ok(/prefers-reduced-motion:\s*reduce/.test(css), "reduced-motion styles");
  assert.ok(/:focus-visible/.test(css), "focus-visible styles");
});

test("motion is finite: nothing animates forever", () => {
  assert.ok(!/infinite/.test(css), "an animation runs forever");
});

test("no-JavaScript pages show every challenge and command; enhancement controls start hidden", () => {
  assert.ok(/class="filters[^"]*"[^>]+ hidden/.test(challengesHtml), String(/class="filters[^"]*"[^>]+ hidden/));
  assert.ok(/<label class="search[^"]*" hidden/.test(challengesHtml), String(/<label class="search[^"]*" hidden/));
  assert.ok(/<nav class="catalog-pager[^"]*"[^>]+data-page-size="5" hidden/.test(challengesHtml), "the pager starts hidden with five per page");
  for (const name of ["hero", "install"]) assert.ok(new RegExp(`id="copy-${name}-command"[^>]+ hidden`).test(html), `copy-${name}-command starts hidden`);
  for (const [card] of matches(challengesHtml, /<article class="challenge-card[^>]+>/g)) assert.ok(!/\bhidden\b/.test(card), String(/\bhidden\b/));
});

test("quotes are attributed, dated, sourced and never presented as endorsements", () => {
  assert.ok(QUOTES.length >= 5);
  for (const q of QUOTES) {
    assert.ok(httpsUrl(q.source), q.who);
    assert.ok(q.who && q.role && /\d{4}/.test(q.date), q.who);
    assert.ok(whyHtml.includes(`cite="${q.source}"`), q.who);
  }
  assert.ok(/not endorsements of Patchground/.test(text(whyHtml)));
  // Cuts are marked: a quote that ends early or skips text uses an ellipsis.
  assert.ok(QUOTES.find((q) => q.who === "Max Howell").text.endsWith("…"));
});

test("quote cards use a grid, not CSS multi-column", () => {
  // Chrome repaints multi-column fragments black when a hover effect in another column composites.
  const quotes = whyHtml.match(/<figure class="quotes[\s\S]*?<\/figure>/)[0];
  assert.ok(!/\bcolumns-\d|break-inside/.test(quotes), "quotes are laid out with CSS columns");
});

test("the comparison is complete, dated and sourced for every other platform", () => {
  assert.equal(PLATFORMS.filter((p) => p.ours).length, 1);
  for (const p of PLATFORMS) {
    assert.equal(p.cells.length, ROWS.length, p.name);
    if (!p.ours) {
      assert.ok(p.sources.length > 0 && p.sources.every((s) => s.label && httpsUrl(s.url)), p.name);
      for (const s of p.sources) assert.ok(whyHtml.includes(`href="${s.url}"`), s.url);
    }
  }
  assert.ok(text(whyHtml).includes(`checked ${CHECKED_ON}`));
});

// --- Catalog data ----------------------------------------------------------------------------

test("catalog HTML, JSON and the landing count come from the manifests and the registry", async () => {
  const { challenges, packs } = await loadCatalog(root);
  const dirs = (await readdir(new URL("examples/", root), { withFileTypes: true })).filter((d) => d.isDirectory());
  const registry = JSON.parse(await readFile(new URL("registry/index.json", root), "utf8"));
  assert.equal(packs.length, 1 + registry.packs.length);
  const json = JSON.parse(await readFile(new URL("catalog.json", dist), "utf8"));
  const expected = [...dirs.map((d) => d.name), ...registry.packs.flatMap((p) => p.challenges.map((c) => c.id))].sort();
  assert.deepEqual(json.challenges.map((c) => c.id).sort(), expected);
  for (const entry of challenges) {
    assert.ok(challengesHtml.includes(`data-challenge="${entry.id}"`), entry.id);
    assert.ok(challengesHtml.includes(`examples/${entry.id}/TICKET.md`), entry.id);
  }
  assert.match(text(html), new RegExp(`Browse the ${challenges.length} challenges`));
  assert.match(text(challengesHtml), new RegExp(`${challenges.length} challenges in ${packs.length} packs?`));
});

test("page copy never hardcodes a challenge count; every count comes from the catalog", async () => {
  const dir = new URL("src/components/", web);
  const sources = await Promise.all((await readdir(dir)).map((n) => readFile(new URL(n, dir), "utf8")));
  for (const name of ["index", "challenges", "why"]) sources.push(await readFile(new URL(`src/pages/${name}.astro`, web), "utf8"));
  const literal = /\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|twenty)\s+(?:[a-z-]+\s+){0,4}challenges\b/i;
  for (const source of sources) assert.ok(!literal.test(source), String(source.match(literal)));
});

test("all eight approved interview challenges ship as generated catalog entries and cards", async () => {
  const approved = [
    "config-precedence", "draft-edit-isolation", "cron-field-expansion", "invoice-monthly-summary",
    "sliding-window-rate-limit", "search-response-ordering", "webhook-retry-scheduling", "transaction-rule-evaluator",
  ];
  const json = JSON.parse(await readFile(new URL("catalog.json", dist), "utf8"));
  for (const id of approved) {
    const entries = json.challenges.filter((entry) => entry.id === id && entry.pack === "patchground-examples");
    assert.equal(entries.length, 1, `missing or duplicate approved challenge: ${id}`);
    assert.equal(entries[0].provenance, "generated", id);
    assert.ok(challengesHtml.includes(`data-challenge="${id}"`), `missing card: ${id}`);
    assert.ok(challengesHtml.includes(`examples/${id}/TICKET.md`), `missing ticket link: ${id}`);
    for (const privateField of ["checks", "solution", "hints", "generated_by"]) {
      assert.equal(entries[0][privateField], undefined, `${id}: private field ${privateField}`);
    }
  }
});

test("the metadata reader publishes only allowlisted fields and handles quotes and folds", () => {
  const meta = readPublicMetadata([
    "id: demo", 'title: Returns "page out of range"', "summary: >-", "  First line", "  second line.",
    'tags: [a, "b"]', "difficulty: beginner", "timebox_minutes: 20", "solution: solution/reference.patch",
    "checks:", "  hidden: checks/hidden", "hints:", "  - secret hint",
  ].join("\n"));
  assert.equal(meta.title, 'Returns "page out of range"');
  assert.equal(meta.summary, "First line second line.");
  assert.deepEqual(meta.tags, ["a", "b"]);
  assert.equal(meta.timebox_minutes, 20);
  assert.equal(meta.solution, undefined);
  assert.equal(meta.checks, undefined);
  assert.equal(meta.hints, undefined);
});

test("untrusted community links must be plain https", () => {
  assert.equal(httpsUrl("https://github.com/x/pack"), "https://github.com/x/pack");
  for (const bad of ["javascript:alert(1)", "http://x", 'https://x" onmouseover="y', "data:text/html,x", 42, null]) {
    assert.equal(httpsUrl(bad), null, String(bad));
  }
});

test("the catalog is sorted beginner-first across packs", async () => {
  const { challenges } = await loadCatalog(root);
  const order = { beginner: 0, intermediate: 1, advanced: 2 };
  for (let i = 1; i < challenges.length; i++) assert.ok(order[challenges[i - 1].difficulty] <= order[challenges[i].difficulty]);
});

test("community packs: bounded facets, escaped values, verified badges, sort keys and safe links", () => {
  const page = community.challenges;
  assert.deepEqual(matches(page, /data-filter="([^"]+)"/g).map((m) => m[1]), ["all", "beginner", "advanced", "debug", "feature", "python", "go", "community"]);
  // Inside quoted attribute values "<" is inert; everywhere else it must be escaped.
  const markup = page.replace(/="[^"]*"/g, '=""');
  assert.ok(markup.includes("&lt;b") && !markup.includes("<b>x</b>"));
  assert.ok(markup.includes("&lt;i") && !markup.includes("<i>c</i>"));
  assert.ok(/badge-verified[^>]*>verified · 2026-10-31</.test(page), String(/badge-verified[^>]*>verified · 2026-10-31</));
  assert.ok(/data-search="[^"]*demo[^"]*"/.test(page), String(/data-search="[^"]*demo[^"]*"/));
  assert.ok(/data-kind="community" data-stars="42"/.test(page), String(/data-kind="community" data-stars="42"/));
  assert.ok(/>42 stars</.test(page), String(/>42 stars</));
  assert.ok(/>0 forks</.test(page), String(/>0 forks</));
  assert.ok(!/class="packs-empty/.test(page), String(/class="packs-empty/));
  assert.ok(!/href="javascript:/.test(page + community.status), String(/href="javascript:/));
  assert.equal(community.json.challenges.find((c) => c.id === "b").solution, undefined);
  assert.ok(!/checks\/hidden|reference\.patch|pg-site-/.test(page + community.status), String(/checks\/hidden|reference\.patch|pg-site-/));
});

test("status page lists every seen source with its failing step; empty registries say so", () => {
  const out = community.status;
  assert.ok(/status-verified/.test(out), String(/status-verified/));
  assert.ok(/status-failed[\s\S]*<code[^>]*>broken_fails<\/code>/.test(out), String(/status-failed[\s\S]*<code[^>]*>broken_fails<\/code>/));
  assert.ok(out.includes("&lt;script&gt;"));
  assert.ok(/Verified packs: 1/.test(text(out)), String(/Verified packs: 1/));
  assert.ok(/Nothing seen yet/.test(text(empty.status)), String(/Nothing seen yet/));
  assert.ok(/never \(no registry run yet\)/.test(text(empty.status)), String(/never \(no registry run yet\)/));
  assert.ok(/class="packs-empty/.test(empty.challenges), String(/class="packs-empty/));
  assert.ok(/1 pack · 0 community/.test(text(empty.challenges)), String(/1 pack · 0 community/));
});

// --- Behaviour -------------------------------------------------------------------------------

function element(dataset = {}, textContent = "") {
  return {
    dataset, textContent, hidden: false, disabled: false, attributes: {}, listeners: {}, focused: false,
    focus() { this.focused = true; },
    setAttribute(key, value) { this.attributes[key] = value; },
    addEventListener(event, listener) { this.listeners[event] = listener; },
  };
}

function browser(clipboard, { pageSize } = {}) {
  const filters = ["all", "beginner", "intermediate", "community"].map((filter) => element({ filter }));
  const cards = [
    ["beginner debug python built-in", "last page pagination off-by-one patchground-examples"],
    ["intermediate debug python community", "cache ttl time demo-pack"],
    ["intermediate debug python built-in", "duplicate charges retries patchground-examples"],
  ].map(([facets, search]) => element({ facets, search }));
  const label = { hidden: true };
  const searchBox = { ...element(), value: "", closest: () => label };
  const elements = {
    ".filters": element(), "#catalog-count": element({ summary: "3 challenges in 2 packs" }, "3 challenges in 2 packs"),
    "#copy-hero-command": element(), "#hero-command": element({}, "uv tool install x\npgnd start y\n"), "#hero-copy-status": element(),
    "#copy-install-command": element(), "#install-command": element({}, "git clone x\nuv tool install .\n"), "#install-copy-status": element(),
    "#catalog-search": searchBox, "#catalog-empty": element(), "#pack-grid": null, "#pack-sort": null,
    ".catalog-pager": pageSize ? element({ pageSize: String(pageSize) }) : null,
    "#catalog-prev": element(), "#catalog-next": element(), "#catalog-page": element(), ".challenge-list": null,
  };
  elements[".filters"].hidden = elements["#copy-hero-command"].hidden = elements["#copy-install-command"].hidden = true;
  const all = { "[data-filter]": filters, "[data-facets]": cards };
  vm.runInNewContext(script, {
    navigator: { clipboard },
    document: { querySelectorAll: (selector) => all[selector], querySelector: (selector) => elements[selector] },
  });
  return { filters, cards, elements, searchBox, label };
}

test("facets and search combine; the empty note appears for zero matches; All + empty query restores the summary", () => {
  const { filters, cards, elements, searchBox, label } = browser();
  assert.equal(elements[".filters"].hidden, false);
  assert.equal(label.hidden, false);
  filters[1].listeners.click();
  assert.deepEqual(cards.map((c) => c.hidden), [false, true, true]);
  assert.equal(elements["#catalog-count"].textContent, "1 challenge · beginner");
  filters[3].listeners.click();
  assert.deepEqual(cards.map((c) => c.hidden), [true, false, true]);
  assert.equal(elements["#catalog-count"].textContent, "1 challenge · community");
  filters[0].listeners.click();
  searchBox.value = "  Cache ";
  searchBox.listeners.input();
  assert.deepEqual(cards.map((c) => c.hidden), [true, false, true]);
  assert.equal(elements["#catalog-count"].textContent, "1 challenge · “cache”");
  assert.equal(elements["#catalog-empty"].hidden, true);
  searchBox.value = "nothing-here";
  searchBox.listeners.input();
  assert.ok(cards.every((c) => c.hidden));
  assert.equal(elements["#catalog-empty"].hidden, false);
  searchBox.value = "";
  searchBox.listeners.input();
  assert.ok(cards.every((c) => !c.hidden));
  assert.equal(elements["#catalog-count"].textContent, "3 challenges in 2 packs");
  assert.equal(filters.filter((b) => b.attributes["aria-pressed"] === "true").length, 1);
});

test("the list shows one page at a time; filters and search reset to page one; one page hides the pager", () => {
  const { filters, cards, elements, searchBox } = browser(undefined, { pageSize: 2 });
  const [pager, prev, next, label] = [".catalog-pager", "#catalog-prev", "#catalog-next", "#catalog-page"].map((s) => elements[s]);
  assert.deepEqual(cards.map((c) => c.hidden), [false, false, true]);
  assert.equal(pager.hidden, false);
  assert.equal(label.textContent, "Page 1 of 2");
  assert.equal(prev.disabled, true);
  assert.equal(next.disabled, false);
  next.listeners.click();
  assert.deepEqual(cards.map((c) => c.hidden), [true, true, false]);
  assert.equal(label.textContent, "Page 2 of 2");
  assert.equal(label.attributes["aria-live"], "polite");
  assert.equal(next.disabled, true);
  assert.equal(prev.focused, true, "focus leaves the button that became disabled");
  assert.equal(elements["#catalog-count"].textContent, "3 challenges in 2 packs");
  filters[2].listeners.click();
  assert.deepEqual(cards.map((c) => c.hidden), [true, false, false]);
  assert.equal(pager.hidden, true);
  filters[0].listeners.click();
  next.listeners.click();
  searchBox.value = "patchground";
  searchBox.listeners.input();
  assert.deepEqual(cards.map((c) => c.hidden), [false, true, false]);
  assert.equal(label.textContent, "Page 1 of 1");
  assert.equal(pager.hidden, true);
});

test("copy uses the exact visible command block and reports only after the clipboard resolves", async () => {
  let copied;
  let finish;
  const { elements } = browser({ writeText(value) { copied = value; return new Promise((resolve) => { finish = resolve; }); } });
  const button = elements["#copy-install-command"];
  assert.equal(button.hidden, false);
  const pending = button.listeners.click();
  assert.equal(button.attributes["aria-disabled"], "true");
  assert.equal(button.disabled, false, "a disabled button would drop keyboard focus");
  assert.equal(elements["#install-copy-status"].textContent, "");
  assert.equal(copied, "git clone x\nuv tool install .");
  finish();
  await pending;
  assert.ok(/^Copied\./.test(elements["#install-copy-status"].textContent), String(/^Copied\./));
  assert.equal(button.attributes["aria-disabled"], "false");
});

test("the hero and install commands copy independently", async () => {
  let copied;
  const { elements } = browser({ writeText: async (value) => { copied = value; } });
  await elements["#copy-hero-command"].listeners.click();
  assert.equal(copied, "uv tool install x\npgnd start y");
  assert.ok(/^Copied\./.test(elements["#hero-copy-status"].textContent), String(/^Copied\./));
  assert.equal(elements["#install-copy-status"].textContent, "");
});

test("clipboard rejection offers manual copying; unavailable clipboard hides the control", async () => {
  const rejected = browser({ writeText: async () => { throw new Error("denied"); } });
  await rejected.elements["#copy-install-command"].listeners.click();
  assert.ok(/copy them manually/.test(rejected.elements["#install-copy-status"].textContent), String(/copy them manually/));
  assert.equal(rejected.elements["#copy-install-command"].attributes["aria-disabled"], "false");
  const none = browser();
  assert.equal(none.elements["#copy-install-command"].hidden, true);
  assert.equal(none.elements["#copy-hero-command"].hidden, true);
});

// --- Build output ----------------------------------------------------------------------------

test("the build ships only pages, the catalog, the favicon and hashed CSS/JS/font assets", async () => {
  assert.deepEqual((await readdir(dist)).sort(), ["_astro", "catalog.json", "challenges.html", "favicon.svg", "index.html", "status.html", "why.html"]);
  for (const name of assetNames) assert.match(name, /^[\w-]+\.[\w-]+\.(?:css|js|woff2)$/, name);
});
