"""Deterministic Markdown rendering of facts, never source code or raw test output."""

from __future__ import annotations

import html

from patchground.report.models import VerifiedReport
from patchground.report.thinking import AgentEvidence

_VERDICTS = {"met": "met", "not_met": "not met", "not_observed": "not observed"}
_CRITERIA = {
    "plan_before_prompt": "Plan written before the first prompt",
    "plan_complete": "Plan covers problem, approach, steps and verification",
    "plan_locates_change": "Plan names the files the change touched",
    "code_not_dictated": "You directed rather than dictated the code",
}


def _yes(value: bool | None) -> str:
    return "not observed" if value is None else "yes" if value else "no"


def _sentence(text: str) -> str:
    return f"{text[:1].upper()}{text[1:]}."


def _value(value: float | None) -> str:
    return "not observed" if value is None else f"{value:g}"


def _counts(found: dict[str, int] | None) -> str:
    if found is None:
        return "not observed"
    return ", ".join(f"{kind} {count}" for kind, count in found.items()) or "none"


def _number(value: int | None) -> str:
    return "not observed" if value is None else str(value)


def _agent_lines(agent: AgentEvidence) -> list[str]:
    process, integrity = agent.process, agent.integrity
    lines = [
        "## Part 2: how you thought (rubric)",
        "",
        "A fixed rubric computed from your plan, prompt hashes and the final diff.",
        "No model scored it.",
        "",
    ]
    lines.extend(
        f"- {_CRITERIA[item.id]}: {_VERDICTS[item.verdict]}. {_sentence(item.reason)}"
        for item in agent.thinking.criteria
    )
    lines += [
        "",
        "## Part 3: how you worked (process signals)",
        "",
        f"- Prompts through pgnd: {process.prompts_sent}; agent runs that failed: "
        f"{process.agent_failures}.",
        f"- Plan revisions between prompts: {process.plan_revisions}.",
        f"- Code changes made outside pgnd prompt: {_number(process.code_edits_outside_prompts)}.",
        f"- Minutes before the first prompt: {_value(process.minutes_to_first_prompt)}.",
        f"- Practice checks: {process.practice_checks}; after the last prompt: "
        f"{_value(process.checks_after_last_prompt)}.",
        f"- Diff reviewed with pgnd diff after the last prompt: "
        f"{_yes(process.diff_reviewed_after_last_prompt)} ({process.diff_reviews} review(s)).",
        f"- Agent time: {process.agent_seconds}s.",
        "",
        "## Integrity",
        "",
        f"- Hidden checks sealed in a container image, outside the session folder: "
        f"{_yes(integrity.hidden_checks_sealed)}.",
        f"- Canary observed: {_yes(integrity.canary_observed)}.",
        f"- Paths or commands pointing at sealed locations, in "
        f"{integrity.transcripts_scanned} agent transcript(s): "
        f"{_counts(integrity.sealed_references)}; in your prompts and plan: "
        f"{_counts(integrity.user_sealed_references)}; in the final code: "
        f"{_counts(integrity.workspace_sealed_references)}.",
        f"- Hidden-check names not shown by pgnd check, in agent output: "
        f"{_number(integrity.agent_hidden_identifiers)}; in your prompts and plan: "
        f"{_number(integrity.user_hidden_identifiers)}; in the final code: "
        f"{integrity.workspace_hidden_identifiers}.",
        "Names can coincide and references are not proof of access; work done outside "
        "pgnd prompt is not observed.",
        "Thinking capture: "
        + ("on, stored only in this session folder." if agent.thinking_recorded else "off."),
        "",
    ]
    return lines


def _printable(value: str) -> str:
    return "".join(char if char.isprintable() else " " for char in value)


def _escaped(value: str) -> str:
    escaped = html.escape(_printable(value), quote=True)
    for char in ("\\", "`", "*", "_", "[", "]", "#", "|", "!"):
        escaped = escaped.replace(char, "\\" + char)
    return escaped


def render_markdown(report: VerifiedReport, *, terminal: bool = False) -> str:
    """The saved ``report.md``; ``terminal`` renders the same facts as plain text for a console,
    without Markdown or HTML escaping (control characters are still replaced)."""
    _text = _printable if terminal else _escaped
    checks = report.checks
    lines = [
        f"# Verified outcomes: {_text(report.challenge_id)}",
        "",
        f"Challenge version: {_text(report.challenge_version)}",
        f"Submitted: {report.submitted_at.isoformat()}",
        "",
        *(
            [
                f"Agent session ({_text(report.agent.agent)}): "
                "three separate parts, never combined.",
                "",
                "## Part 1: verified checks on the agent's code",
                "",
            ]
            if report.agent
            else []
        ),
        "## Checks",
        "",
        f"Outcome: {checks.outcome.value}; passing: {checks.passed}.",
        ", ".join(f"{name}: {count}" for name, count in sorted(checks.counts.items())),
    ]
    if checks.limit:
        lines.append(f"Resource limit: {checks.limit}.")
    lines.extend(f"- {test.status.value}: {_text(test.id)}" for test in checks.tests)
    lines += [
        "",
        "## Regression test",
        "",
        f"{report.regression.status}: {_text(report.regression.reason)}.",
    ]
    lines.extend(f"- Verified: {_text(test)}" for test in report.regression.verified_tests)
    lines += ["", "## Diff scope", ""]
    if not report.diff.expected_paths:
        lines.append("Expected paths were not declared.")
    if not report.diff.files:
        lines.append("No ordinary checked-file changes.")
    for change in report.diff.files:
        counts = (
            f"+{change.added_lines} -{change.removed_lines}"
            if change.added_lines is not None
            else "line counts not established (binary, non-UTF-8 or over 1 MiB)"
        )
        scope = "; outside expected paths" if change.outside_expected else ""
        lines.append(f"- {_text(change.path)}: {change.kind}, {counts}{scope}")
    lines += [
        "",
        "## Test structure",
        "",
        f"{report.test_structure.status}: {_text(report.test_structure.reason)}.",
        "Structural removals are not a judgment of semantic test strength.",
    ]
    lines.extend(f"- Removed file: {_text(path)}" for path in report.test_structure.removed_files)
    lines.extend(f"- Removed test: {_text(test)}" for test in report.test_structure.removed_tests)
    lines.extend(
        f"- Assertion count reduced: {_text(item.test)} ({item.before} → {item.after})"
        for item in report.test_structure.assertion_reductions
    )
    lines.extend(
        f"- Unsupported source: {_text(path)}" for path in report.test_structure.unsupported_files
    )
    effort = report.effort
    lines += ["", "## Time and effort", ""]
    if effort.elapsed_seconds is None:
        lines.append("Timer off; elapsed time not established.")
    else:
        lines.append(
            f"Elapsed at submission request: {int(effort.elapsed_seconds)}s / "
            f"{effort.timebox_minutes} minutes."
        )
    lines += [
        f"Practice checks: {effort.practice_checks}; hints revealed: {effort.hints_revealed}.",
        "Submission and regression verification runs are separate from practice-check counts.",
        "",
        *(_agent_lines(report.agent) if report.agent else []),
        "No overall score. This report is local evidence, not tamper-proof attestation.",
        "",
    ]
    return "\n".join(lines)
