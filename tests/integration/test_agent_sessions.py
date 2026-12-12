"""Agent sessions against a real engine: sealed hidden checks still verify the agent's code."""

from __future__ import annotations

import sys
from pathlib import Path

import docker
import pytest

from patchground.agent import prepare_start, send_prompt
from patchground.report.workflow import submit_session
from patchground.sandbox import build_image, seal_layer, unseal_layer
from patchground.sessions import check_session, start_session

pytestmark = pytest.mark.docker

FIXING_AGENT = f"""#!{sys.executable}
import pathlib
path = pathlib.Path("src/catalog/pagination.py")
path.write_text(path.read_text().replace(
    "max(1, len(items) // per_page)", "max(1, -(-len(items) // per_page))"))
print("rounded the page count up")
"""


def test_seal_and_unseal_round_trip(tmp_path: Path) -> None:
    environment = tmp_path / "environment"
    environment.mkdir()
    (environment / "Dockerfile").write_text("FROM python:3.12-slim\n")
    image = build_image(environment / "Dockerfile", name="seal-test")
    layer = tmp_path / "layer"
    (layer / "tests").mkdir(parents=True)
    (layer / "tests/test_sealed.py").write_text("def test_sealed():\n    pass\n")
    sealed = seal_layer(image.image_id, layer, tag="integration-test")
    try:
        restored = tmp_path / "restored"
        restored.mkdir()
        unseal_layer(sealed, restored)
        assert (restored / "tests/test_sealed.py").read_text() == "def test_sealed():\n    pass\n"
    finally:
        docker.from_env().images.remove(sealed, force=True)


def test_req_002_agent_session_on_a_builtin_challenge(tmp_path: Path) -> None:
    agent = tmp_path / "fixing-agent"
    agent.write_text(FIXING_AGENT)
    agent.chmod(0o755)
    root = tmp_path / "sessions"
    started = start_session(
        "pagination-last-page",
        root=root,
        agent=prepare_start(str(agent), record_thinking=False),
    )
    stored = b"".join(p.read_bytes() for p in started.session.rglob("*") if p.is_file())
    assert b"test_partial_last_page_is_reachable" not in stored
    assert not check_session(started.session, root=root).passed

    send_prompt("round the page count up", started.session, root=root)
    checked = check_session(started.session, root=root)
    assert checked.passed
    assert any("hidden" in test.id for test in checked.tests)

    report = submit_session(started.session, root=root)
    assert report.checks.passed and report.agent is not None
    assert report.agent.integrity.hidden_checks_sealed
    assert not report.agent.integrity.canary_observed
