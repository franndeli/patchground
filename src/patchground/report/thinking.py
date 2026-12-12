"""Agent-session evidence: a deterministic thinking rubric, process signals and integrity facts.

Nothing here calls a model or combines the three parts into a number (REQ-006, REQ-007).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from difflib import SequenceMatcher
from itertools import pairwise
from pathlib import Path, PurePosixPath
from typing import Literal

from pydantic import Field

from patchground.agent import plan as plans
from patchground.agent.scan import canary_seen, hidden_identifiers, references
from patchground.report.analysis import Fact, _content, _file_paths
from patchground.sessions.agentmode import (
    PLAN_FILE,
    disclosed_test_ids,
    generated,
    workspace_digest,
)
from patchground.sessions.fingerprints import line_hash, substantive_lines
from patchground.sessions.models import AgentSetup, Event

PLAN_WORDS_BEFORE_PROMPT = 30
SECTION_WORDS = 8
SECTION_DISTINCT_WORDS = 5
NAMED_PRECISION = 0.5
COPIED_SHARE_LIMIT = 0.30
PROSE_SUFFIXES = frozenset({".md", ".markdown", ".txt", ".rst", ".adoc"})

Verdict = Literal["met", "not_met", "not_observed"]


class Criterion(Fact):
    id: Literal["plan_before_prompt", "plan_complete", "plan_locates_change", "code_not_dictated"]
    verdict: Verdict
    reason: str


class ThinkingEvidence(Fact):
    criteria: tuple[Criterion, ...]


class ProcessEvidence(Fact):
    prompts_sent: int = Field(ge=0)
    agent_failures: int = Field(ge=0)
    plan_revisions: int = Field(ge=0)
    code_edits_outside_prompts: int | None
    practice_checks: int = Field(ge=0)
    checks_after_last_prompt: int | None
    diff_reviews: int = Field(ge=0)
    diff_reviewed_after_last_prompt: bool | None
    hints_revealed: int = Field(ge=0)
    minutes_to_first_prompt: float | None
    agent_seconds: float = Field(ge=0)


class IntegrityEvidence(Fact):
    hidden_checks_sealed: bool
    canary_observed: bool
    transcripts_scanned: int = Field(ge=0)
    sealed_references: dict[str, int] | None
    user_sealed_references: dict[str, int] | None
    workspace_sealed_references: dict[str, int]
    agent_hidden_identifiers: int | None
    user_hidden_identifiers: int | None
    workspace_hidden_identifiers: int = Field(ge=0)


class AgentEvidence(Fact):
    agent: str
    thinking_recorded: bool
    thinking: ThinkingEvidence
    process: ProcessEvidence
    integrity: IntegrityEvidence


def _code(name: str, scaffold: set[str]) -> bool:
    return (
        name not in scaffold
        and not generated(name)
        and PurePosixPath(name).suffix.lower() not in PROSE_SUFFIXES
    )


def _added_lines(before: list[str] | None, after: list[str] | None) -> list[str]:
    if after is None:
        return []
    added: list[str] = []
    for operation, _i, _j, start, end in SequenceMatcher(None, before or [], after).get_opcodes():
        if operation in ("replace", "insert"):
            added.extend(after[start:end])
    return added


def _criterion(identifier: str, verdict: Verdict, reason: str) -> Criterion:
    return Criterion.model_validate({"id": identifier, "verdict": verdict, "reason": reason})


def _plan_before_prompt(prompts: Sequence[Event]) -> Criterion:
    if not prompts:
        return _criterion(
            "plan_before_prompt", "not_observed", "no prompt went through pgnd prompt"
        )
    words = int(str(prompts[0].data.get("plan_words", 0)))
    return _criterion(
        "plan_before_prompt",
        "met" if words >= PLAN_WORDS_BEFORE_PROMPT else "not_met",
        f"PLAN.md had {words} own words at the first prompt "
        f"(at least {PLAN_WORDS_BEFORE_PROMPT} needed)",
    )


def _plan_complete(plan: str | None) -> Criterion:
    if plan is None:
        return _criterion("plan_complete", "not_met", "PLAN.md is missing or unreadable")
    thin = [
        name
        for name, (words, distinct) in plans.section_words(plan).items()
        if words < SECTION_WORDS or distinct < SECTION_DISTINCT_WORDS
    ]
    if thin:
        return _criterion(
            "plan_complete",
            "not_met",
            f"fewer than {SECTION_WORDS} words or {SECTION_DISTINCT_WORDS} different words in: "
            f"{', '.join(thin)}",
        )
    return _criterion(
        "plan_complete",
        "met",
        "structural check: problem, approach, steps and verification are all written",
    )


def _plan_locates_change(
    prompts: Sequence[Event], plan: str | None, changed: set[str], candidates: set[str]
) -> Criterion:
    if not changed:
        return _criterion("plan_locates_change", "not_observed", "no code file changed")
    if prompts:
        named: set[str] = set()
        for event in prompts:
            paths = event.data.get("plan_named_paths", [])
            named |= {str(path) for path in paths} if isinstance(paths, list) else set()
        source = "plans at prompt time"
    elif plan is not None:
        named = plans.named_paths(plan, candidates)
        source = "the final plan, written at an unobserved time"
    else:
        return _criterion("plan_locates_change", "not_met", "PLAN.md is missing or unreadable")
    hits = named & changed
    met = bool(hits) and len(hits) / len(named) >= NAMED_PRECISION
    return _criterion(
        "plan_locates_change",
        "met" if met else "not_met",
        f"{source} named {len(named)} workspace file(s) and {len(hits)} of those changed; "
        f"the change touched {len(changed)} code file(s)",
    )


def _code_not_dictated(prompts: Sequence[Event], added: list[str], plan: str | None) -> Criterion:
    if not any(event.data.get("exit_code") == 0 for event in prompts):
        return _criterion(
            "code_not_dictated", "not_observed", "no successful prompt went through pgnd prompt"
        )
    substantive = substantive_lines("\n".join(added))
    if not substantive:
        return _criterion("code_not_dictated", "not_observed", "no substantive added code lines")
    user: set[str] = set()
    for event in prompts:
        hashes = event.data.get("user_line_hashes", [])
        user |= {str(item) for item in hashes} if isinstance(hashes, list) else set()
    if plan is not None:
        user |= {line_hash(line) for line in substantive_lines(plans.own_text(plan))}
    copied = sum(line_hash(line) in user for line in substantive)
    share = copied / len(substantive)
    return _criterion(
        "code_not_dictated",
        "met" if share <= COPIED_SHARE_LIMIT else "not_met",
        f"{copied} of {len(substantive)} substantive added code lines ({share:.0%}) appear "
        "verbatim in your plan or prompts; who typed the rest is not observed",
    )


def _started(events: Sequence[Event]) -> dict[int, Event]:
    return {
        int(str(event.data.get("index"))): event
        for event in events
        if event.type == "agent_prompt_started"
    }


def _outside_edits(
    prompts: Sequence[Event], started: dict[int, Event], original: str, final: str
) -> int | None:
    if not prompts:
        return None
    edits = 0
    previous = original
    for event in prompts:
        opening = started.get(int(str(event.data.get("index"))))
        before = opening.data.get("workspace_before") if opening else None
        if before != previous:
            edits += 1
        previous = str(event.data.get("workspace_after"))
    return edits + (previous != final)


def _process(
    events: Sequence[Event],
    started_at: datetime,
    digests: tuple[str, str],
) -> ProcessEvidence:
    prompts = [event for event in events if event.type == "agent_prompt"]
    started = _started(events)
    last = max((i for i, event in enumerate(events) if event.type == "agent_prompt"), default=None)
    plan_digests = [event.data.get("plan_digest") for event in prompts]
    after = events[last + 1 :] if last is not None else []
    durations = [event.data.get("duration_seconds", 0) for event in prompts]
    first = started.get(int(str(prompts[0].data.get("index")))) if prompts else None
    return ProcessEvidence(
        prompts_sent=len(prompts),
        agent_failures=sum(event.data.get("exit_code") != 0 for event in prompts),
        plan_revisions=sum(1 for a, b in pairwise(plan_digests) if a != b),
        code_edits_outside_prompts=_outside_edits(prompts, started, *digests),
        practice_checks=sum(event.type == "check_run" for event in events),
        checks_after_last_prompt=sum(event.type == "check_run" for event in after)
        if last is not None
        else None,
        diff_reviews=sum(event.type == "diff_reviewed" for event in events),
        diff_reviewed_after_last_prompt=any(event.type == "diff_reviewed" for event in after)
        if last is not None
        else None,
        hints_revealed=sum(event.type == "hint_revealed" for event in events),
        minutes_to_first_prompt=round((first.ts - started_at).total_seconds() / 60, 1)
        if first is not None
        else None,
        agent_seconds=round(
            sum(float(value) for value in durations if isinstance(value, int | float)), 1
        ),
    )


def _integrity(events: Sequence[Event], final_code: str, setup: AgentSetup) -> IntegrityEvidence:
    prompts = [event for event in events if event.type == "agent_prompt"]
    disclosed = disclosed_test_ids(events)
    agent_refs: dict[str, int] = {}
    user_refs: dict[str, int] = {}
    canary = canary_seen(final_code, setup)
    agent_ids = user_ids = 0
    for event in prompts:
        data = event.data.get("integrity")
        if not isinstance(data, dict):
            continue
        canary = canary or bool(data.get("canary"))
        agent_ids += int(data.get("agent_hidden_identifiers", 0))
        user_ids += int(data.get("user_hidden_identifiers", 0))
        for key, target in (("references", agent_refs), ("user_references", user_refs)):
            found = data.get(key, {})
            for kind, count in found.items() if isinstance(found, dict) else ():
                target[str(kind)] = target.get(str(kind), 0) + int(count)
    observed = bool(prompts)
    return IntegrityEvidence(
        hidden_checks_sealed=True,
        canary_observed=canary,
        transcripts_scanned=len(prompts),
        sealed_references=dict(sorted(agent_refs.items())) if observed else None,
        user_sealed_references=dict(sorted(user_refs.items())) if observed else None,
        workspace_sealed_references=references(final_code),
        agent_hidden_identifiers=agent_ids if observed else None,
        user_hidden_identifiers=user_ids if observed else None,
        workspace_hidden_identifiers=hidden_identifiers(final_code, setup, disclosed),
    )


def agent_evidence(
    setup: AgentSetup,
    events: Sequence[Event],
    original: Path,
    final: Path,
    started_at: datetime,
) -> AgentEvidence:
    """Compute the three agent-session parts from frozen inputs only (REQ-007)."""
    prompts = sorted(
        (event for event in events if event.type == "agent_prompt"),
        key=lambda event: int(str(event.data.get("index"))),
    )
    before, after = _file_paths(original), _file_paths(final)
    scaffold = set(setup.scaffold)
    plan_lines = _content(after.get(PLAN_FILE))[1]
    plan = "".join(plan_lines) if plan_lines is not None else None
    changed: set[str] = set()
    added: list[str] = []
    final_code: list[str] = []
    candidates = {name for name in before.keys() | after.keys() if _code(name, scaffold)}
    for name in sorted(candidates):
        old_hash, old_lines = _content(before.get(name))
        new_hash, new_lines = _content(after.get(name))
        if new_lines:
            final_code.append("".join(new_lines))
        if old_hash != new_hash:
            changed.add(name)
            added.extend(_added_lines(old_lines, new_lines))
    digests = (
        workspace_digest(original, setup.scaffold),
        workspace_digest(final, setup.scaffold),
    )
    return AgentEvidence(
        agent="custom command" if setup.agent.startswith("/") else setup.agent,
        thinking_recorded=setup.record_thinking,
        thinking=ThinkingEvidence(
            criteria=(
                _plan_before_prompt(prompts),
                _plan_complete(plan),
                _plan_locates_change(prompts, plan, changed, candidates),
                _code_not_dictated(prompts, added, plan),
            )
        ),
        process=_process(events, started_at, digests),
        integrity=_integrity(events, "\n".join(final_code), setup),
    )
