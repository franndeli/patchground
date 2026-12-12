"""The PLAN.md template and the purely textual facts the rubric reads from a plan."""

from __future__ import annotations

import re

SECTIONS = ("Problem", "Approach", "Steps", "Verification")

TEMPLATE = """# Plan

<!-- Patchground agent session. Write your thinking here before you prompt your agent.
Pseudocode and plain words are both fine. Your agent reads this file; it must not edit it. -->

## Problem

<!-- What is wrong or missing, in your own words, and how you would reproduce it. -->

## Approach

<!-- Your hypothesis about the cause and where the change belongs: name the files. -->

## Steps

<!-- The steps or pseudocode your agent should follow. -->

## Verification

<!-- How you will know it works: which test proves it, which cases you will check. -->
"""

_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s*(.*?)\s*#*\s*$")
_WORD = re.compile(r"[^\W_][\w'./-]*", re.UNICODE)
_PATHISH = re.compile(r"[\w./-]*[\w-]+\.[A-Za-z0-9]{1,6}\b")


def own_text(plan: str) -> str:
    """The plan without template guidance comments and headings."""
    kept = [line for line in _COMMENT.sub("", plan).splitlines() if not _HEADING.match(line)]
    return "\n".join(kept)


def word_count(plan: str | None) -> int:
    return 0 if plan is None else len(_WORD.findall(own_text(plan)))


def section_words(plan: str) -> dict[str, int]:
    """Own words under each template section; sections the user removed count zero."""
    counts = dict.fromkeys(SECTIONS, 0)
    current: str | None = None
    for line in _COMMENT.sub("", plan).splitlines():
        heading = _HEADING.match(line)
        if heading:
            title = heading.group(1).strip().lower()
            current = next((name for name in SECTIONS if title.startswith(name.lower())), None)
            continue
        if current is not None:
            counts[current] += len(_WORD.findall(line))
    return counts


def named_paths(plan: str, candidates: set[str]) -> set[str]:
    """Workspace paths the plan names, by full relative path or by unique file name."""
    text = own_text(plan)
    mentioned = {match.strip("./") for match in _PATHISH.findall(text)}
    by_name: dict[str, list[str]] = {}
    for path in candidates:
        by_name.setdefault(path.rsplit("/", 1)[-1], []).append(path)
    found: set[str] = set()
    for item in mentioned:
        if item in candidates:
            found.add(item)
        elif len(by_name.get(item, ())) == 1:
            found.add(by_name[item][0])
    return found
