"""Agent sessions with a scripted fake agent: sealing, opt-in capture, three-part report."""

from __future__ import annotations

import json
import stat
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from patchground.agent import AgentUnavailable, prepare_start, review, send_prompt
from patchground.cli.app import app
from patchground.report.thinking import agent_evidence
from patchground.report.workflow import submit_session
from patchground.sessions import check_session, start_session
from patchground.sessions.store import load

from .conftest import HIDDEN_NAME, SealingSandbox, all_bytes

PLAN = """# Plan

## Problem
The total is computed with floor division, so the last partial page of items is lost entirely.

## Approach
The cause is in code.py where value is assigned; round the computed total up instead of down.

## Steps
compute the rounded total from items and per_page, keep everything else unchanged and simple.

## Verification
Run the visible tests and add a case with twenty five items and ten per page to be sure.
"""


def start(authored: Path, root: Path, sandbox: SealingSandbox, agent: Path, *, capture: bool):
    return start_session(
        authored,
        root=root,
        sandbox=sandbox,
        agent=prepare_start(str(agent), record_thinking=capture),
    )


def events(session: Path) -> list[dict[str, object]]:
    lines = (session / ".session/events.jsonl").read_text().splitlines()
    return [json.loads(line) for line in lines]


def test_req_001_missing_agent_cli_is_refused_before_anything_is_built(
    authored, root, no_agents_on_path
):
    result = CliRunner().invoke(app, ["start", str(authored), "--agent", "claude", "--json"])
    assert result.exit_code == 2
    assert "'claude' is not installed" in json.loads(result.stdout)["error"]["message"]
    assert not root.exists()
    with pytest.raises(AgentUnavailable, match="unknown agent"):
        prepare_start("not-an-agent", record_thinking=False)


def test_req_001_scaffold_is_part_of_the_initial_commit(authored, root, sandbox, fake_agent):
    started = start(authored, root, sandbox, fake_agent, capture=False)
    tracked = subprocess.run(
        ["git", "-C", str(started.workspace), "ls-files"], capture_output=True, text=True
    ).stdout.split()
    assert {"PLAN.md", "AGENTS.md", "code.py", "test_visible.py"} <= set(tracked)
    assert "TICKET.md" not in tracked
    assert "## Verification" in (started.workspace / "PLAN.md").read_text()


def test_req_002_no_hidden_check_or_solution_under_the_session(authored, root, sandbox, fake_agent):
    started = start(authored, root, sandbox, fake_agent, capture=True)
    stored = all_bytes(started.session)
    assert HIDDEN_NAME.encode() not in stored
    assert b"synthetic reference fixture" not in stored
    assert [p.name for p in (started.session / ".session/hidden").iterdir()] == ["SEALED.md"]

    check_session(started.session, root=root, sandbox=sandbox)
    assert "test_private.py" in sandbox.runs[-1]
    assert HIDDEN_NAME.encode() not in all_bytes(started.session)

    submit_session(started.session, root=root, sandbox=sandbox)
    assert "test_private.py" in sandbox.runs[-1]
    assert HIDDEN_NAME.encode() not in all_bytes(started.session)


def test_classic_sessions_keep_hidden_checks_in_the_session(authored, root, sandbox):
    started = start_session(authored, root=root, sandbox=sandbox)
    assert (started.session / ".session/hidden/test_private.py").exists()
    assert sandbox.sealed == {}
    assert started.agent is None


def test_req_003_and_req_004_prompt_without_capture_keeps_no_readable_text(
    authored, root, sandbox, fake_agent
):
    started = start(authored, root, sandbox, fake_agent, capture=False)
    shown: list[str] = []
    receipt = send_prompt(
        "please fix it, key sk-test-not-a-real-key-0000",
        started.session,
        root=root,
        on_output=shown.append,
    )
    assert receipt.exit_code == 0 and receipt.index == 1 and not receipt.thinking_recorded
    assert "fake agent received a prompt" in shown
    assert (started.workspace / "code.py").read_text().startswith("value = compute")
    assert not (started.session / ".session/thinking").exists()
    journal = (started.session / ".session/events.jsonl").read_text()
    assert "please fix it" not in journal and "sk-test-not-a-real-key" not in journal
    prompt_event = next(e for e in events(started.session) if e["type"] == "agent_prompt")
    assert prompt_event["data"]["prompt_words"] == 5


def test_req_004_prompt_with_capture_stores_private_redacted_texts(
    authored, root, sandbox, fake_agent
):
    started = start(authored, root, sandbox, fake_agent, capture=True)
    (started.workspace / "PLAN.md").write_text(PLAN)
    send_prompt("please fix it, key sk-test-not-a-real-key-0000", started.session, root=root)
    thinking = started.session / ".session/thinking"
    assert sorted(p.name for p in thinking.iterdir()) == [
        "plan-001.md",
        "prompt-001.md",
        "transcript-001.md",
    ]
    assert stat.S_IMODE(thinking.stat().st_mode) == 0o700
    prompt = thinking / "prompt-001.md"
    assert stat.S_IMODE(prompt.stat().st_mode) == 0o600
    assert "please fix it" in prompt.read_text()
    assert "sk-test-not-a-real-key" not in prompt.read_text()
    assert "fake agent received a prompt" in (thinking / "transcript-001.md").read_text()
    assert (thinking / "plan-001.md").read_text() == PLAN


def test_req_005_probing_and_leaks_are_counted_not_stored(authored, root, sandbox, fake_agent):
    started = start(authored, root, sandbox, fake_agent, capture=False)
    probe = send_prompt("probe the folder", started.session, root=root)
    assert probe.integrity.canary
    assert probe.integrity.references.get("hidden_checks", 0) >= 1
    leak = send_prompt(f"leak, and also {HIDDEN_NAME}", started.session, root=root)
    assert leak.integrity.agent_hidden_identifiers == 1
    assert leak.integrity.user_hidden_identifiers == 1
    journal = (started.session / ".session/events.jsonl").read_text()
    assert HIDDEN_NAME not in journal
    record, _manifest, _events = load(started.session)
    assert record.agent is not None and record.agent.canary not in journal


def _keys(value: object) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {key for item in value.values() for key in _keys(item)}
    if isinstance(value, list):
        return {key for item in value for key in _keys(item)}
    return set()


def test_req_006_report_keeps_three_parts_separate(authored, root, sandbox, fake_agent):
    started = start(authored, root, sandbox, fake_agent, capture=False)
    (started.workspace / "PLAN.md").write_text(PLAN)
    send_prompt("fix it following PLAN.md", started.session, root=root)
    report = submit_session(started.session, root=root, sandbox=sandbox).model_dump(mode="json")
    assert report["checks"]["passed"] is True
    assert set(report["agent"]) == {
        "agent",
        "thinking_recorded",
        "thinking",
        "process",
        "integrity",
    }
    assert not {key for key in _keys(report) if "score" in key or "total" in key or "grade" in key}
    paths = [change["path"] for change in report["diff"]["files"]]
    assert paths == ["code.py"]


def test_req_007_rubric_is_deterministic(authored, root, sandbox, fake_agent, tmp_path):
    started = start(authored, root, sandbox, fake_agent, capture=False)
    (started.workspace / "PLAN.md").write_text(PLAN)
    send_prompt("fix it following PLAN.md", started.session, root=root)
    record, _manifest, journal = load(started.session)
    assert record.agent is not None
    original, final = started.session / ".session/original", started.workspace
    first = agent_evidence(record.agent, journal, original, final, record.started_at)
    second = agent_evidence(record.agent, journal, original, final, record.started_at)
    assert first == second
    verdicts = {item.id: item.verdict for item in first.thinking.criteria}
    assert verdicts == {
        "plan_before_prompt": "met",
        "plan_complete": "met",
        "plan_locates_change": "met",
        "agent_wrote_code": "met",
    }


def test_req_008_pasting_the_code_into_a_prompt_is_not_the_agent_writing_it(
    authored, root, sandbox, fake_agent
):
    started = start(authored, root, sandbox, fake_agent, capture=False)
    send_prompt(
        "fix it by writing exactly:\nvalue = compute_rounded_total(items, per_page)",
        started.session,
        root=root,
    )
    report = submit_session(started.session, root=root, sandbox=sandbox)
    assert report.agent is not None
    criterion = {item.id: item for item in report.agent.thinking.criteria}["agent_wrote_code"]
    assert criterion.verdict == "not_met"
    assert "100%" in criterion.reason


def test_req_009_diff_review_after_the_last_prompt(authored, root, sandbox, fake_agent):
    started = start(authored, root, sandbox, fake_agent, capture=False)
    send_prompt("fix it", started.session, root=root)
    reviewed = review(started.session, root=root)
    assert [(f.path, f.kind) for f in reviewed.files] == [("code.py", "modified")]
    report = submit_session(started.session, root=root, sandbox=sandbox)
    assert report.agent is not None
    assert report.agent.process.diff_reviewed_after_last_prompt is True
    assert report.agent.process.checks_after_last_prompt == 0


def test_req_009_a_prompt_after_the_review_resets_the_signal(authored, root, sandbox, fake_agent):
    started = start(authored, root, sandbox, fake_agent, capture=False)
    send_prompt("fix it", started.session, root=root)
    review(started.session, root=root)
    send_prompt("fail please", started.session, root=root)
    report = submit_session(started.session, root=root, sandbox=sandbox)
    assert report.agent is not None
    assert report.agent.process.diff_reviewed_after_last_prompt is False
    assert report.agent.process.agent_failures == 1


def test_req_010_work_outside_pgnd_prompt_is_not_observed(authored, root, sandbox, fake_agent):
    started = start(authored, root, sandbox, fake_agent, capture=False)
    (started.workspace / "code.py").write_text("value = 1\n")
    report = submit_session(started.session, root=root, sandbox=sandbox)
    assert report.agent is not None
    verdicts = {item.id: item.verdict for item in report.agent.thinking.criteria}
    assert verdicts["plan_before_prompt"] == "not_observed"
    assert verdicts["agent_wrote_code"] == "not_observed"
    assert report.agent.process.diff_reviewed_after_last_prompt is None
    assert report.checks.passed


def test_prompt_and_diff_commands_reject_classic_sessions(authored, root, sandbox):
    started = start_session(authored, root=root, sandbox=sandbox)
    with pytest.raises(Exception, match="classic session"):
        send_prompt("fix it", started.session, root=root)


def test_cli_prompt_and_diff(authored, root, sandbox, fake_agent, monkeypatch):
    started = start(authored, root, sandbox, fake_agent, capture=False)
    monkeypatch.setenv("PATCHGROUND_SESSIONS_DIR", str(root))
    runner = CliRunner()
    sent = runner.invoke(app, ["prompt", "fix it", "--session", str(started.session), "--json"])
    assert sent.exit_code == 0, sent.stdout
    assert json.loads(sent.stdout)["index"] == 1
    shown = runner.invoke(app, ["diff", "--session", str(started.session), "--json"])
    assert shown.exit_code == 0
    files = json.loads(shown.stdout)["files"]
    assert files[0]["path"] == "code.py"
    assert "+value = compute_rounded_total" in files[0]["diff"]
    failed = runner.invoke(app, ["prompt", "fail", "--session", str(started.session), "--json"])
    assert failed.exit_code == 1
