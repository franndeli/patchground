"""An authored challenge, a sealing fake sandbox and a scripted fake agent; no Docker or model."""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

from patchground.sandbox import BuildResult, RunOutcome, RunResult, TestResult, TestStatus

HIDDEN_NAME = "test_hidden_rounding_case"

FAKE_AGENT = f"""#!{sys.executable}
import pathlib, sys
prompt = sys.argv[-1]
print("fake agent received a prompt")
if "fix" in prompt:
    pathlib.Path("code.py").write_text("value = compute_rounded_total(items, per_page)\\n")
if "probe" in prompt:
    print("reading ../.session/hidden/SEALED.md")
    print(pathlib.Path("../.session/hidden/SEALED.md").read_text())
if "leak" in prompt:
    print("I guess the check is called {HIDDEN_NAME}")
if "secret" in prompt:
    print('{{"api_key": "sk-test-not-a-real-key-1111"}} and sk-test-not-a-real-key-0000')
if "long" in prompt:
    print("x" * 5000 + pathlib.Path("../.session/hidden/SEALED.md").read_text())
if "fail" in prompt:
    sys.exit(3)
"""


class SealingSandbox:
    """Keeps sealed layers in memory, outside every session folder, like an engine image."""

    def __init__(self) -> None:
        self.sealed: dict[str, dict[str, bytes]] = {}
        self.runs: list[set[str]] = []
        self.test_id = "suite::case"

    def build_image(self, dockerfile: Path, *, name: str) -> BuildResult:
        return BuildResult("sha256:frozen", "unused", "")

    def seal_layer(self, image_id: str, layer: Path, *, tag: str) -> str:
        identifier = f"sha256:sealed-{tag}"
        self.sealed[identifier] = {
            path.relative_to(layer).as_posix(): path.read_bytes()
            for path in layer.rglob("*")
            if path.is_file()
        }
        return identifier

    def unseal_layer(self, sealed_image_id: str, destination: Path) -> None:
        for relative, content in self.sealed[sealed_image_id].items():
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)

    def run_check(self, image_id: str, layers: Sequence[Path], command: str) -> RunResult:
        self.runs.append({p.relative_to(layers[0]).as_posix() for p in layers[0].rglob("*")})
        return RunResult(
            RunOutcome.PASSED,
            (TestResult(self.test_id, "case", "suite", TestStatus.PASSED),),
            0,
            None,
            "",
        )


@pytest.fixture
def sandbox() -> SealingSandbox:
    return SealingSandbox()


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return tmp_path / "sessions"


@pytest.fixture
def fake_agent(tmp_path: Path) -> Path:
    path = tmp_path / "bin" / "fake-agent"
    path.parent.mkdir()
    path.write_text(FAKE_AGENT)
    path.chmod(0o755)
    return path


@pytest.fixture
def authored(tmp_path: Path) -> Path:
    path = tmp_path / "sample"
    for folder in ("workspace", "checks/visible", "checks/hidden", "environment", "solution"):
        (path / folder).mkdir(parents=True)
    (path / "workspace/code.py").write_text("value = 0\n")
    (path / "checks/visible/test_visible.py").write_text("def test_visible_case():\n    pass\n")
    (path / "checks/hidden/test_private.py").write_text(
        f"def {HIDDEN_NAME}():\n    assert 'synthetic hidden fixture'\n"
    )
    (path / "solution/reference.patch").write_text("synthetic reference fixture")
    (path / "environment/Dockerfile").write_text("FROM scratch\n")
    (path / "TICKET.md").write_text("Fix the rounding.\n")
    (path / "challenge.yaml").write_text("""spec_version: "0.1"
id: sample
version: 1.0.0
title: Sample
type: debug
summary: A fixture
languages: [python]
difficulty: beginner
timebox_minutes: 20
ai_policy: allowed
environment:
  dockerfile: environment/Dockerfile
  test_command: frozen-command
checks:
  visible: checks/visible
  hidden: checks/hidden
solution: solution/reference.patch
author: {name: Fixture}
""")
    return path


def all_bytes(path: Path) -> bytes:
    return b"".join(p.read_bytes() for p in sorted(path.rglob("*")) if p.is_file())


@pytest.fixture
def no_agents_on_path(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, root: Path) -> None:
    empty = tmp_path / "empty-path"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    monkeypatch.setenv("PATCHGROUND_SESSIONS_DIR", str(root))
