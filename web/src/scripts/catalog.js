"use strict";

// Progressive enhancement only. Without JavaScript every challenge, pack and link is visible.

// --- Challenge filtering and search ----------------------------------------------------------

const filters = [...document.querySelectorAll("[data-filter]")];
const challenges = [...document.querySelectorAll("[data-facets]")];
const count = document.querySelector("#catalog-count");
const filterGroup = document.querySelector(".filters");
const searchBox = document.querySelector("#catalog-search");
const emptyNote = document.querySelector("#catalog-empty");
const pager = document.querySelector(".catalog-pager");
const prevButton = document.querySelector("#catalog-prev");
const nextButton = document.querySelector("#catalog-next");
const pageLabel = document.querySelector("#catalog-page");

if (filterGroup && count && challenges.length && filters.length) {
  const summary = count.dataset.summary || count.textContent;
  const pageSize = Number(pager?.dataset.pageSize) || Infinity;
  let facet = "all";
  let query = "";
  let page = 0;

  const apply = () => {
    const matching = challenges.filter((challenge) => {
      const facets = (challenge.dataset.facets || "").split(/\s+/);
      const haystack = challenge.dataset.search || "";
      return (facet === "all" || facets.includes(facet)) && (query === "" || haystack.includes(query));
    });
    const visible = matching.length;
    const pages = Math.max(1, Math.ceil(visible / pageSize));
    page = Math.min(page, pages - 1);
    const shown = new Set(matching.slice(page * pageSize, (page + 1) * pageSize));
    for (const challenge of challenges) challenge.hidden = !shown.has(challenge);
    if (pager && prevButton && nextButton && pageLabel) {
      pager.hidden = pages === 1;
      prevButton.disabled = page === 0;
      nextButton.disabled = page === pages - 1;
      pageLabel.textContent = `Page ${page + 1} of ${pages}`;
    }
    if (emptyNote) emptyNote.hidden = visible !== 0;
    const parts = [];
    if (facet !== "all") parts.push(facet);
    if (query) parts.push(`“${query}”`);
    count.textContent = parts.length
      ? `${visible} ${visible === 1 ? "challenge" : "challenges"} · ${parts.join(" · ")}`
      : summary;
  };

  for (const button of filters) {
    button.addEventListener("click", () => {
      facet = button.dataset.filter;
      page = 0;
      for (const other of filters) other.setAttribute("aria-pressed", String(other === button));
      apply();
    });
  }
  filterGroup.hidden = false;

  const turn = (step, button, other) => {
    page += step;
    apply();
    if (button.disabled) other.focus();
    const list = document.querySelector(".challenge-list");
    if (list && list.getBoundingClientRect().top < 0) list.scrollIntoView({ block: "start" });
  };
  prevButton?.addEventListener("click", () => turn(-1, prevButton, nextButton));
  nextButton?.addEventListener("click", () => turn(1, nextButton, prevButton));
  apply();
  // Announce page changes, not the initial page.
  pageLabel?.setAttribute("aria-live", "polite");

  if (searchBox) {
    searchBox.closest("label").hidden = false;
    searchBox.addEventListener("input", () => {
      query = searchBox.value.trim().toLowerCase();
      page = 0;
      apply();
    });
  }
}

// --- Pack sorting ----------------------------------------------------------------------------

const packGrid = document.querySelector("#pack-grid");
const packSort = document.querySelector("#pack-sort");

if (packGrid && packSort) {
  const cards = [...packGrid.querySelectorAll(".pack-card")];
  const keys = {
    stars: (c) => Number(c.dataset.stars),
    verified: (c) => Date.parse(c.dataset.verified) || 0,
    newest: (c) => Date.parse(c.dataset.firstSeen) || 0,
    count: (c) => Number(c.dataset.count),
  };
  const sort = () => {
    const key = keys[packSort.value] || keys.stars;
    // Built-in packs have no host stats; they keep their place at the top for every sort.
    const sorted = cards.slice().sort((a, b) => {
      if (a.dataset.kind !== b.dataset.kind) return a.dataset.kind === "built-in" ? -1 : 1;
      return key(b) - key(a);
    });
    for (const card of sorted) packGrid.append(card);
    const empty = packGrid.querySelector(".packs-empty");
    if (empty) packGrid.append(empty);
  };
  packSort.closest("label").hidden = false;
  packSort.addEventListener("change", sort);
}
