---
id: patchground-web
type: module-design
status: active
title: Patchground public website
parent: patchground-architecture
implements: [patchground-contract-security]
---

## Responsibility

The public site presents the CLI as the product for one visitor: a developer deciding, in a few
seconds, whether to install it. The landing tells one story, "Code got cheap. Judgement didn't.":
writing code is no longer the scarce skill, so Patchground is where you practise planning a fix for
a real bug, directing your own AI agent, and letting sealed tests decide if it works.

The landing has four parts and nothing else, in this order:

1. **Hero**: the headline, one sentence that says what the CLI is, the install and start commands,
   and the flow in four steps (you write the plan, your agent writes the code, sealed tests decide,
   the report shows how you thought and worked).
2. **One real session**: the abridged output of a real agent session, from `pgnd start` to the
   three-part report printed by `pgnd submit`. It is recorded CLI output, not an illustration; lines
   may be omitted but never reworded, and the tests check its wording against the report renderer.
   It gives away the fix of the warm-up challenge it was recorded on, so the commands on the page
   start a different challenge.
3. **Why it is fair**: the hidden tests are sealed, no LLM grades you, and it is practice, not a
   proctored exam.
4. **Install**: the setup commands, what you need, what it costs, the release status, and a link
   to the optional guide skill for the visitor's own AI assistant (which explains the CLI and does
   not solve the challenge unless asked).

Everything else lives off the landing: the challenge catalog, packs and "publish your pack" on
`challenges.html`; the sourced public statements and the dated platform comparison on `why.html`;
the registry results on `status.html`; guides in the repository. The landing carries no feature
lists, statistics, testimonials or marketing sections.

The page states only what the CLI does today. Agent sessions are on an unreleased branch, so the
commands use the development install (`uv tool install git+https://github.com/franndeli/patchground@feat/ai-native`)
until the next release, and the page says so and names the stable PyPI install with its classic
sessions; when that release ships, `src/lib/site.mjs` returns to PyPI. The page names the agent
CLIs an agent session can launch and says which one has been tested end to end. The CLI has no
built-in AI and never calls a model or asks for an API key; sealed tests and probe scans are
described as evidence for practice, never as proctoring; the report is three separate parts and
never a score; difficulty is "not yet human-rated". No fabricated users, metrics, testimonials or
results: every number on the landing comes from the recorded session or the generated catalog.
Pinned pack installation by source is implemented; registry-name installation and the publish
helper are marked as planned.

Quotes on `why.html` are public statements, never testimonials: verbatim, with an ellipsis marking
every cut, attributed with the role the person held at the time, dated, linked to the source, and
labelled as not endorsing Patchground. The platform comparison states only facts taken from each
vendor's public pages, lists those pages, and carries the date they were checked; it names
alternatives worth using rather than disparaging them. Quotes, rows and sources live in
`src/lib/compare.mjs` so they are reviewed as data, and the tests require a source and date for each.

The look is light and typographic: black type on white in self-hosted Bricolage Grotesque, with
dark terminal blocks in Geist Mono for commands and recorded output, and the orange patch reserved
for the brand mark and for the visitor's own part of the flow. The headline carries the story in
its weight: "Code got cheap." is set light and grey, "Judgement didn't." heavy and black. The brand
is a geometric mark, a square with its missing corner set back in ("the patch"), inline in every
page header and footer and as the favicon. Everything is inline SVG or CSS; no images.

## Boundary

`web/` is an Astro project independent of the Python package. Astro, Tailwind CSS and the font
packages are build-time dependencies (locked in `package-lock.json`); the output has no runtime
dependencies: static HTML/CSS, bundled font files and small progressive-enhancement JavaScript
(copy-to-clipboard on the landing; facet filtering, search, paging and pack sorting on the
challenges page). No React or other client framework. Everything is readable and navigable without
JavaScript. No remote fonts, scripts, images, analytics or browser storage. The build output is
only the four pages, `catalog.json`, the favicon and hashed CSS/JS/font assets; it never publishes
sources or tests.
`patchground-architecture` owns the public-site data boundary; `patchground-contract-security`
owns the privacy constraints.

## Catalog generation

The challenges page, the challenge count on the landing, `catalog.json` and `status.html` are
rendered at build time by `src/lib/catalog.mjs` and the Astro pages from two inputs: `examples/*/challenge.yaml` (the built-in pack) and
`registry/index.json` / `status.json` (community packs verified by `patchground-registry`). Those
are the only places the site touches challenge data. Cards show a pack chip and a *built-in* or
*verified · date* badge; a *community* facet, search over title/summary/tags/pack, and pack sorting
(stars, recently verified, newest, challenge count; built-in first) are client-side over the
generated HTML. With JavaScript the challenge list shows five rows per page with Previous/Next and a
"Page x of y" label; filters and search act on the whole catalog and return to page one, and the
pager hides when the matches fit on one page. Without JavaScript every challenge is listed. Every
challenge count on the site is generated; a test rejects a hardcoded count in the page copy. With no community pack the sections render an explicit empty state. A *Publish
your pack* section describes the publish-and-appear steps and marks the CLI helpers as planned. For examples the script
reads an explicit allowlist of public fields (id, title, summary, type, languages, tags, difficulty,
timebox, provenance) and never opens `workspace/`, `checks/`, `solution/` or `debrief/`, so
hidden checks, hints and reference solutions cannot reach the page. Card links go to public
tickets. Filters are bounded facets (difficulty; type and language once more than one exists)
rather than one control per tag, so the toolbar stays usable as the collection grows; tags stay
on the cards and are matched by the search box. Nothing generated is committed, so the site cannot
drift from its inputs: a change to the manifests or the registry index appears on the next build.
`PATCHGROUND_SITE_DATA` points a build at another repository root (used by the tests). When packs exist,
the generator reads their indexes with the same HTML/JSON contract. Registry data is untrusted:
every value is HTML-escaped by Astro, links must be plain `https://` URLs (anything else falls back to the
status page or plain text) and host counts are coerced to non-negative integers.

## Interaction and accessibility

Filters and pager buttons are native buttons with pressed or disabled state and an announced live
count and page label. Copy uses the visible command block, reports success only after the clipboard
resolves, offers manual copying on rejection, and hides itself when the clipboard is unavailable. A
type scale with an 11px floor, visible focus, a skip link, live regions and reduced-motion styling
apply throughout. The only motion is one finite pass of the patch along the hero flow, which is off
under `prefers-reduced-motion`. Layouts hold from 320px up with no horizontal scrolling; recorded
output wraps instead of scrolling. A test-only Playwright smoke checks the real clipboard round
trip, keyboard navigation, responsive widths on every page, and the no-JavaScript paths; it ships no
browser runtime dependency to visitors.
