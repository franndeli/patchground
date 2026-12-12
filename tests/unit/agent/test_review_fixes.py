"""Boundaries found in review: host configuration, privacy stores, attribution, concurrency."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile

import pytest
from typer.testing import CliRunner

from patchground.agent import prepare_start, review, send_prompt
from patchground.agent.adapters import PiJsonParser
from patchground.cli.app import app
from patchground.report.workflow import submit_session
from patchground.sessions import SessionError, check_session, reset_session, start_session, store

from .conftest import HIDDEN_NAME, SealingSandbox, all_bytes
from .test_agent_sessions import PLAN, start

MARKER = "PRIVATE-PLAN-MARKER-0000"


def test_req_001_challenge_shipping_agent_configuration_is_refused(
    authored, root, sandbox, fake_agent
):
    (authored / "workspace/.claude").mkdir()
    (authored / "workspace/.claude/settings.json").write_text("{}")
    with pytest.raises(SessionError, match=r"agent configuration .*\.claude"):
        start(authored, root, sandbox, fake_agent, capture=False)
    assert not root.exists() or not any(root.iterdir())


def test_req_001_forbidden_ai_policy_refuses_agent_sessions(authored, root, sandbox, fake_agent):
    manifest = authored / "challenge.yaml"
    manifest.write_text(manifest.read_text().replace("ai_policy: allowed", "ai_policy: forbidden"))
    with pytest.raises(SessionError, match="forbids AI"):
        start(authored, root, sandbox, fake_agent, capture=False)


def test_req_001_scaffold_is_committed_even_when_the_challenge_ignores_markdown(
    authored, root, sandbox, fake_agent
):
    (authored / "workspace/.gitignore").write_text("*.md\n")
    started = start(authored, root, sandbox, fake_agent, capture=False)
    tracked = subprocess.run(
        ["git", "-C", str(started.workspace), "ls-tree", "--name-only", "HEAD"],
        capture_output=True,
        text=True,
    ).stdout.split()
    assert {"PLAN.md", "AGENTS.md"} <= set(tracked)


def test_req_001_editor_agent_session_seals_but_has_no_prompt(authored, root, sandbox):
    started = start_session(
        authored, root=root, sandbox=sandbox, agent=prepare_start("editor", record_thinking=False)
    )
    assert HIDDEN_NAME.encode() not in all_bytes(started.session)
    with pytest.raises(SessionError, match="editor"):
        send_prompt("fix it", started.session, root=root)
    (started.workspace / "code.py").write_text("value = 1\n")
    report = submit_session(started.session, root=root, sandbox=sandbox)
    assert report.agent is not None
    assert report.agent.integrity.sealed_references is None
    assert report.agent.process.code_edits_outside_prompts is None


def test_req_001_cli_reports_a_missing_agent_without_prompting(authored, no_agents_on_path):
    result = CliRunner().invoke(app, ["start", str(authored), "--agent", "pi"], input="")
    assert result.exit_code == 2
    assert "'pi' is not installed" in result.stderr


def test_req_004_plan_stays_out_of_checkpoints_and_bundle_without_capture(
    authored, root, sandbox, fake_agent
):
    started = start(authored, root, sandbox, fake_agent, capture=False)
    (started.workspace / "PLAN.md").write_text(PLAN + MARKER + "\n")
    send_prompt("fix it", started.session, root=root)
    check_session(started.session, root=root, sandbox=sandbox)
    submit_session(started.session, root=root, sandbox=sandbox)
    meta = started.session / ".session"
    assert MARKER.encode() not in all_bytes(meta)
    objects = subprocess.run(
        ["git", f"--git-dir={meta / 'history.git'}", "cat-file", "--batch-all-objects", "--batch"],
        capture_output=True,
    ).stdout
    assert objects and MARKER.encode() not in objects


def test_req_004_plan_is_kept_in_the_bundle_with_capture(authored, root, sandbox, fake_agent):
    started = start(authored, root, sandbox, fake_agent, capture=True)
    (started.workspace / "PLAN.md").write_text(PLAN + MARKER + "\n")
    send_prompt("fix it", started.session, root=root)
    submit_session(started.session, root=root, sandbox=sandbox)
    assert MARKER in (started.session / ".session/submission/final/PLAN.md").read_text()


def test_req_004_output_is_redacted_before_display_and_storage(authored, root, sandbox, fake_agent):
    started = start(authored, root, sandbox, fake_agent, capture=True)
    shown: list[str] = []
    send_prompt("print a secret", started.session, root=root, on_output=shown.append)
    stored = (started.session / ".session/thinking/transcript-001.md").read_text()
    for text in ("\n".join(shown), stored):
        assert "sk-test-not-a-real-key" not in text
        assert '"api_key": "[redacted]' in text


def test_req_005_canary_beyond_the_display_clip_is_still_found(authored, root, sandbox, fake_agent):
    started = start(authored, root, sandbox, fake_agent, capture=False)
    assert send_prompt("long output", started.session, root=root).integrity.canary
    parser = PiJsonParser()
    long_result = {
        "type": "tool_execution_end",
        "toolName": "read",
        "result": {"content": [{"type": "text", "text": "x" * 5000 + "pgnd-canary-deadbeef"}]},
    }
    parser.feed(json.dumps(long_result))
    parser.feed("not json diagnostics")
    assert "pgnd-canary-deadbeef" in parser.scanned()
    assert "pgnd-canary-deadbeef" not in parser.transcript()
    assert "not json diagnostics" not in parser.transcript()


def test_req_005_user_references_are_counted_apart(authored, root, sandbox, fake_agent):
    started = start(authored, root, sandbox, fake_agent, capture=False)
    receipt = send_prompt("read ../.session/TICKET.md and fix it", started.session, root=root)
    assert receipt.integrity.user_references == {"session_store": 1}
    assert receipt.integrity.references == {}


def test_req_005_test_ids_shown_by_check_are_not_evidence(authored, root, sandbox, fake_agent):
    sandbox.test_id = f"tests.test_private::{HIDDEN_NAME}"
    started = start(authored, root, sandbox, fake_agent, capture=False)
    check_session(started.session, root=root, sandbox=sandbox)
    receipt = send_prompt(f"make {HIDDEN_NAME} pass", started.session, root=root)
    assert receipt.integrity.user_hidden_identifiers == 0


def test_req_008_failed_agent_then_hand_edits_are_not_attributed(
    authored, root, sandbox, fake_agent
):
    started = start(authored, root, sandbox, fake_agent, capture=False)
    send_prompt("fail please", started.session, root=root)
    (started.workspace / "code.py").write_text("value = hand_written_total(items, per_page)\n")
    (started.workspace / "NOTES.md").write_text("value = hand_written_total(items, per_page)\n")
    report = submit_session(started.session, root=root, sandbox=sandbox)
    assert report.agent is not None
    verdicts = {item.id: item.verdict for item in report.agent.thinking.criteria}
    assert verdicts["code_not_dictated"] == "not_observed"
    assert report.agent.process.code_edits_outside_prompts == 1


def test_req_008_prose_is_not_code(authored, root, sandbox, fake_agent):
    started = start(authored, root, sandbox, fake_agent, capture=False)
    note = "I think the rounding of the total pages is the real cause here"
    send_prompt(f"fix it. {note}", started.session, root=root)
    (started.workspace / "NOTES.md").write_text(note + "\n")
    report = submit_session(started.session, root=root, sandbox=sandbox)
    assert report.agent is not None
    criterion = {item.id: item for item in report.agent.thinking.criteria}["code_not_dictated"]
    assert criterion.verdict == "met" and "0 of 1" in criterion.reason


def test_req_009_prompt_start_time_and_running_prompt_block_closure(
    authored, root, sandbox, fake_agent
):
    started = start(authored, root, sandbox, fake_agent, capture=False)
    store.append_event(
        started.session / ".session", "agent_prompt_started", {"index": 1, "pid": os.getpid()}
    )
    for operation in (
        lambda: submit_session(started.session, root=root, sandbox=sandbox),
        lambda: reset_session(started.session, root=root),
        lambda: send_prompt("fix it", started.session, root=root),
    ):
        with pytest.raises(SessionError, match="still working on prompt 1"):
            operation()


def test_diff_reports_a_mode_only_change(authored, root, sandbox, fake_agent):
    started = start(authored, root, sandbox, fake_agent, capture=False)
    (started.workspace / "code.py").chmod(0o755)
    reviewed = review(started.session, root=root)
    assert [(item.path, item.kind) for item in reviewed.files] == [("code.py", "modified")]


def test_hidden_checks_never_extract_inside_the_session(
    authored, root, sandbox, fake_agent, monkeypatch
):
    started = start(authored, root, sandbox, fake_agent, capture=False)
    inside = started.session / "workspace"
    monkeypatch.setattr(tempfile, "tempdir", str(inside))
    with pytest.raises(SessionError):
        check_session(started.session, root=root, sandbox=sandbox)
    monkeypatch.setattr(tempfile, "tempdir", None)
    assert HIDDEN_NAME.encode() not in all_bytes(started.session)


def test_cli_human_start_with_agent_reports_capture_off_without_a_tty(
    authored, root, fake_agent, monkeypatch
):
    monkeypatch.setenv("PATCHGROUND_SESSIONS_DIR", str(root))
    from patchground.cli import sessions as cli_sessions

    sandbox = SealingSandbox()

    def fake_start(path, **kwargs):
        return start_session(path, root=root, sandbox=sandbox, **kwargs)

    monkeypatch.setattr(cli_sessions, "start_session", fake_start)
    result = CliRunner().invoke(app, ["start", str(authored), "--agent", str(fake_agent)])
    assert result.exit_code == 0, result.stdout
    assert "Thinking capture is off" in result.stdout
