"""Agent-session evidence: a deterministic thinking rubric, process signals and integrity facts.

Nothing here calls a model or combines the three parts into a number (REQ-006, REQ-007).
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Literal

from pydantic import Field

from patchground.agent import plan as plans
from patchground.agent.scan import canary_seen, hidden_identifiers
from patchground.report.analysis import Fact, _content, _file_paths
from patchground.sessions.agentmode import PLAN_FILE
from patchground.sessions.fingerprints import line_hash, substantive_lines
from patchground.sessions.models import AgentSetup, Event

PLAN_WORDS_BEFORE_PROMPT = 30
SECTION_WORDS = 8
NAMED_PRECISION = 0.5
COPIED_SHARE_LIMIT = 0.30

Verdict = Literal["met", "not_met", "not_observed"]


class Criterion(Fact):
    id: Literal["plan_before_prompt", "plan_complete", "plan_locates_change", "agent_wrote_code"]
    verdict: Verdict
    reason: str


class ThinkingEvidence(Fact):
    criteria: tuple[Criterion, ...]


class ProcessEvidence(Fact):
    prompts_sent: int = Field(ge=0)
    agent_failures: int = Field(ge=0)
    plan_revisions: int = Field(ge=0)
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
    sealed_references: dict[str, int]
    agent_hidden_identifiers: int = Field(ge=0)
    user_hidden_identifiers: int = Field(ge=0)
    workspace_hidden_identifiers: int = Field(ge=0)
    transcripts_scanned: int = Field(ge=0)


class AgentEvidence(Fact):
    agent: str
    thinking_recorded: bool
    thinking: ThinkingEvidence
    process: ProcessEvidence
    integrity: IntegrityEvidence


def _lines(path: Path | None) -> list[str] | None:
    return _content(path)[1]


def _added_lines(before: list[str] | None, after: list[str] | None) -> list[str]:
    if after is None:
        return []
    old = before or []
    added: list[str] = []
    for operation, _i, _j, start, end in SequenceMatcher(None, old, after).get_opcodes():
        if operation in ("replace", "insert"):
            added.extend(after[start:end])
    return added


def _plan_before_prompt(prompts: Sequence[Event]) -> Criterion:
    if not prompts:
        return Criterion(
            id="plan_before_prompt",
            verdict="not_observed",
            reason="no prompt went through pgnd prompt",
        )
    words = int(str(prompts[0].data.get("plan_words", 0)))
    return Criterion(
        id="plan_before_prompt",
        verdict="met" if words >= PLAN_WORDS_BEFORE_PROMPT else "not_met",
        reason=f"PLAN.md had {words} own words at the first prompt "
        f"(at least {PLAN_WORDS_BEFORE_PROMPT} needed)",
    )


def _plan_complete(plan: str | None) -> Criterion:
    if plan is None:
        return Criterion(
            id="plan_complete", verdict="not_met", reason="PLAN.md is missing or unreadable"
        )
    thin = [name for name, words in plans.section_words(plan).items() if words < SECTION_WORDS]
    if thin:
        return Criterion(
            id="plan_complete",
            verdict="not_met",
            reason=f"fewer than {SECTION_WORDS} own words in: {', '.join(thin)}",
        )
    return Criterion(
        id="plan_complete",
        verdict="met",
        reason="problem, approach, steps and verification are all written",
    )


def _plan_locates_change(plan: str | None, changed: set[str], candidates: set[str]) -> Criterion:
    if not changed:
        return Criterion(
            id="plan_locates_change", verdict="not_observed", reason="no code file changed"
        )
    if plan is None:
        return Criterion(
            id="plan_locates_change", verdict="not_met", reason="PLAN.md is missing or unreadable"
        )
    named = plans.named_paths(plan, candidates)
    hits = named & changed
    met = bool(hits) and len(hits) / len(named) >= NAMED_PRECISION
    return Criterion(
        id="plan_locates_change",
        verdict="met" if met else "not_met",
        reason=f"the plan names {len(named)} workspace file(s); {len(hits)} of them changed, "
        f"out of {len(changed)} changed file(s)",
    )


def _agent_wrote_code(prompts: Sequence[Event], added: list[str], plan: str | None) -> Criterion:
    if not prompts:
        return Criterion(
            id="agent_wrote_code",
            verdict="not_observed",
            reason="no prompt went through pgnd prompt",
        )
    substantive = substantive_lines("\n".join(added))
    if not substantive:
        return Criterion(
            id="agent_wrote_code",
            verdict="not_observed",
            reason="no substantive added code lines",
        )
    user: set[str] = set()
    for event in prompts:
        hashes = event.data.get("user_line_hashes", [])
        user |= {str(item) for item in hashes} if isinstance(hashes, list) else set()
    if plan is not None:
        user |= {line_hash(line) for line in substantive_lines(plans.own_text(plan))}
    copied = sum(line_hash(line) in user for line in substantive)
    share = copied / len(substantive)
    return Criterion(
        id="agent_wrote_code",
        verdict="met" if share <= COPIED_SHARE_LIMIT else "not_met",
        reason=f"{copied} of {len(substantive)} substantive added lines ({share:.0%}) appear "
        "verbatim in your plan or prompts",
    )


def _process(events: Sequence[Event], started_at: datetime) -> ProcessEvidence:
    prompts = [event for event in events if event.type == "agent_prompt"]
    last = max((i for i, event in enumerate(events) if event.type == "agent_prompt"), default=None)
    digests = [event.data.get("plan_digest") for event in prompts]
    after = events[last + 1 :] if last is not None else []
    durations = [event.data.get("duration_seconds", 0) for event in prompts]
    return ProcessEvidence(
        prompts_sent=len(prompts),
        agent_failures=sum(event.data.get("exit_code") != 0 for event in prompts),
        plan_revisions=sum(1 for a, b in itertools.pairwise(digests) if a != b),
        practice_checks=sum(event.type == "check_run" for event in events),
        checks_after_last_prompt=sum(event.type == "check_run" for event in after)
        if last is not None
        else None,
        diff_reviews=sum(event.type == "diff_reviewed" for event in events),
        diff_reviewed_after_last_prompt=any(event.type == "diff_reviewed" for event in after)
        if last is not None
        else None,
        hints_revealed=sum(event.type == "hint_revealed" for event in events),
        minutes_to_first_prompt=round((prompts[0].ts - started_at).total_seconds() / 60, 1)
        if prompts
        else None,
        agent_seconds=round(
            sum(float(value) for value in durations if isinstance(value, int | float)), 1
        ),
    )


def _integrity(prompts: Sequence[Event], final_text: str, setup: AgentSetup) -> IntegrityEvidence:
    references: dict[str, int] = {}
    canary = canary_seen(final_text, setup)
    agent_ids = user_ids = 0
    for event in prompts:
        data = event.data.get("integrity")
        if not isinstance(data, dict):
            continue
        canary = canary or bool(data.get("canary"))
        agent_ids += int(data.get("agent_hidden_identifiers", 0))
        user_ids += int(data.get("user_hidden_identifiers", 0))
        found = data.get("references", {})
        for kind, count in found.items() if isinstance(found, dict) else ():
            references[str(kind)] = references.get(str(kind), 0) + int(count)
    return IntegrityEvidence(
        hidden_checks_sealed=True,
        canary_observed=canary,
        sealed_references=dict(sorted(references.items())),
        agent_hidden_identifiers=agent_ids,
        user_hidden_identifiers=user_ids,
        workspace_hidden_identifiers=hidden_identifiers(final_text, setup),
        transcripts_scanned=len(prompts),
    )


def agent_evidence(
    setup: AgentSetup,
    events: Sequence[Event],
    original: Path,
    final: Path,
    started_at: datetime,
) -> AgentEvidence:
    """Compute the three agent-session parts from frozen inputs only (REQ-007)."""
    prompts = [event for event in events if event.type == "agent_prompt"]
    before, after = _file_paths(original), _file_paths(final)
    scaffold = set(setup.scaffold)
    plan_lines = _lines(after.get(PLAN_FILE))
    plan = "".join(plan_lines) if plan_lines is not None else None
    changed: set[str] = set()
    added: list[str] = []
    final_texts: list[str] = []
    for name in sorted((before.keys() | after.keys()) - scaffold):
        old_hash, old_lines = _content(before.get(name))
        new_hash, new_lines = _content(after.get(name))
        if new_lines:
            final_texts.append("".join(new_lines))
        if old_hash != new_hash:
            changed.add(name)
            added.extend(_added_lines(old_lines, new_lines))
    candidates = (before.keys() | after.keys()) - scaffold
    final_text = "\n".join(final_texts)
    return AgentEvidence(
        agent="custom command" if setup.agent.startswith("/") else setup.agent,
        thinking_recorded=setup.record_thinking,
        thinking=ThinkingEvidence(
            criteria=(
                _plan_before_prompt(prompts),
                _plan_complete(plan),
                _plan_locates_change(plan, changed, set(candidates)),
                _agent_wrote_code(prompts, added, plan),
            )
        ),
        process=_process(events, started_at),
        integrity=_integrity(prompts, final_text, setup),
    )
