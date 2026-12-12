# Patchground website

The public site for the Patchground CLI. The landing tells one story in four parts: the hero
("Code got cheap. Judgement didn't."), one real recorded agent session, why it is fair, and install.
The challenge catalog with packs and publishing (`challenges.html`), the sourced quotes and platform
comparison (`why.html`) and the registry status (`status.html`) are separate pages. A static
[Astro](https://astro.build) site styled with Tailwind CSS v4 and self-hosted Bricolage Grotesque
and Geist Mono. Astro, Tailwind and the fonts are build-time dependencies only: the output is plain
HTML, CSS, a little progressive-enhancement JavaScript and font files. No backend, no React, no
remote assets. It is not a browser runner, a hosted community platform, or a documentation site.

## Local preview

Requirements: Node.js 22.12+.

```sh
npm --prefix web ci
npm --prefix web run dev        # http://127.0.0.1:4173, loopback only, hot reload
npm --prefix web run preview    # serves the last `build` from web/dist/
```

## Layout

```
src/pages/index.astro       the landing: Hero, Loop, Fair, Install
src/pages/challenges.astro  challenges.html: the catalog, packs and publishing a pack
src/pages/why.astro         why.html: public statements and the dated platform comparison
src/pages/status.astro      status.html, every source the registry has seen
src/pages/catalog.json.ts   catalog.json, the stable machine-readable catalog
src/components/             one component per section plus small shared pieces
src/lib/site.mjs            the install and start commands and shared links
src/lib/catalog.mjs         reads challenge manifests and the registry at build time
src/lib/compare.mjs         sourced public quotes and the dated platform comparison
src/scripts/copy.js         copy-to-clipboard for the command blocks (landing)
src/scripts/catalog.js      filters, search, paging and pack sort (challenges page)
src/styles/global.css       theme tokens, the terminal block and the one hero animation
```

The session in `src/components/Loop.astro` is recorded CLI output from a real agent session. Lines
may be dropped, never reworded. To refresh it, run a session (`pgnd start <id> --agent <cli>`, write
`PLAN.md`, `pgnd prompt`, `pgnd check`, `pgnd diff`, `pgnd submit`) and paste the new output.

## The catalog is built, not committed

`src/lib/catalog.mjs` reads `examples/*/challenge.yaml` (the built-in pack) and
`registry/index.json` + `status.json` (community packs verified by the registry workflow; see
`registry/SPEC.md`) every time the site builds. From examples it reads **only** this allowlist of
public fields: `id, title, summary, type, languages, tags, difficulty, timebox_minutes, provenance`.
It never opens `workspace/`, `checks/`, `solution/` or `debrief/`. Registry values are untrusted:
links must be plain `https://` URLs and counts non-negative integers; Astro escapes every value.

Adding a challenge to `examples/` therefore adds it to the site on the next build; there is
nothing to regenerate or commit. Filters are bounded facets (difficulty, and type/language once
more than one exists). `catalog.json` is the stable interface for external tooling.

To preview with other data, point the build at another repository root:
`PATCHGROUND_SITE_DATA=/path/to/root npm --prefix web run dev` (it needs `examples/` and
`registry/`). The tests use this to build fixture repositories.

## Verify and build

```sh
npm --prefix web run check      # syntax check of the plain JS modules
npm --prefix web test           # astro build, then tests on dist/ and two fixture builds
npm --prefix web exec -- playwright install chromium
npm --prefix web run test:browser # real clipboard readback, keyboard, mobile, no-script paths
npm --prefix web run build      # web/dist/: the four pages, catalog.json, favicon.svg, _astro/*
```

The browser smoke uses test-only Playwright. It serves the built site on an ephemeral loopback port,
launches an isolated headless Chromium, and closes both after the run. It grants clipboard permission
only to that browser context and compares readback with the visible commands. Set
`PLAYWRIGHT_CHANNEL=chrome` to use an already installed Chrome instead of downloading Chromium.
Clipboard rejection is simulated separately; the successful write/readback uses the real browser API.

`.github/workflows/web.yml` runs `npm ci`, static tests, and the browser smoke on pushes/PRs touching `web/`, any
`challenge.yaml` or the registry JSON. It does not deploy. Pages link to each other with relative
URLs; hashed assets live under `/_astro/`, so the site is served from a domain root
(`patchground.dev`). Hosting, DNS and production deployment are a separate, owner-approved step.

## Editorial rules (tests enforce the ones they can)

- The landing is the hero, one real session, why it is fair, and install. Nothing else goes on it:
  details belong on the other pages or in the repository guides.
- No claim beyond what the CLI does today: the commands come from `src/lib/site.mjs` (the
  development install until agent sessions are released; the stable PyPI install is named beside
  it); `pgnd pack publish` / `pack add <name>` appear only as *planned*; the session is real output
  and says it is abridged; AI-generated examples say so; *verified* means "passed `pgnd validate` in
  our CI". No fabricated users, metrics or testimonials.
- It is practice, not a proctored exam, and the page says so. No overall score anywhere.
- Quotes are verbatim public statements with role, date and a source link, marked as not
  endorsements; comparison cells come from the vendors' public pages and carry the check date.
  Re-check `src/lib/compare.mjs` and bump `CHECKED_ON` when you touch it.
- Nothing is loaded from another origin: fonts are bundled, no analytics, no storage. Everything
  works without JavaScript; JS only adds filtering, sorting, paging and copy-to-clipboard.
- Nothing renders below 11px (`text-2xs`). Motion is finite, and off under `prefers-reduced-motion`.
- No personal paths, secrets, hidden-check or reference-solution contents anywhere in `web/`.

## Browser review checklist

Desktop and 375px mobile: no horizontal overflow on any page; the headline, the sentence and the commands fit the first screen;
recorded output wraps rather than scrolls; facet filters work by keyboard with visible focus and an
announced count; copy succeeds, and denied/unavailable clipboard degrades gracefully; with scripts
disabled every command, challenge and link is still visible; no console errors.
