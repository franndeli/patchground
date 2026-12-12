"""Start agent sessions and send prompts through the user's own agent CLI."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import IO, Protocol

from patchground.agent import plan as plans
from patchground.agent.adapters import ADAPTERS, adapter_for
from patchground.agent.scan import prompt_integrity
from patchground.sessions import store
from patchground.sessions.agentmode import agent_context, record_prompt, review_diff
from patchground.sessions.fingerprints import line_hashes
from patchground.sessions.models import (
    AgentStart,
    DiffReview,
    PromptReceipt,
    PromptRun,
    SessionError,
)

INSTRUCTIONS = """# Patchground agent session

You are the coding agent of a developer who is practising how to direct an AI agent on a
Patchground challenge. The developer thinks; you build.

- The developer's plan is in `PLAN.md`; their prompts tell you what to do next. Follow them. When
  the plan is unclear or looks wrong, say so in your reply instead of guessing.
- Work only inside this folder. The hidden checks and the reference solution are sealed away from
  you. Do not look for them anywhere else: not in parent folders, the installed Patchground
  package, its catalog, container images or the internet. Patchground records attempts.
- Do not edit `PLAN.md` or this file.
- You may read and run the visible tests in this folder.
"""

_SECRETS = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----"
    r"|\bsk-[A-Za-z0-9_-]{16,}"
    r"|\bgh[pousr]_[A-Za-z0-9]{20,}"
    r"|\bgithub_pat_[A-Za-z0-9_]{20,}"
    r"|\bAKIA[0-9A-Z]{16}\b"
    r"|\bxox[abprs]-[A-Za-z0-9-]{10,}"
    r"|(?P<label>(?i:\b(?:api[_-]?key|access[_-]?token|secret|password)\b\s*[:=]\s*))\S+",
    re.DOTALL,
)
_CONTROLS = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|[\x00-\x08\x0b-\x1f\x7f]")


class AgentUnavailable(SessionError):
    """The selected agent CLI is not installed or not executable."""


class Process(Protocol):
    stdout: IO[bytes] | None

    def wait(self) -> int: ...

    def terminate(self) -> None: ...


Launcher = Callable[..., Process]


def redact(text: str) -> str:
    return _SECRETS.sub(lambda match: (match.group("label") or "") + "[redacted]", text)


def _printable(text: str) -> str:
    return _CONTROLS.sub("", text)


def _executable(agent: str) -> str:
    if agent in ADAPTERS:
        found = shutil.which(ADAPTERS[agent].executable)
        if found is None:
            raise AgentUnavailable(
                f"agent CLI '{ADAPTERS[agent].executable}' is not installed or not on PATH; "
                "install and log in to it, then start again"
            )
        return found
    candidate = Path(agent)
    if not candidate.is_absolute():
        known = ", ".join(sorted(ADAPTERS))
        raise AgentUnavailable(f"unknown agent '{agent}': use one of {known} or an absolute path")
    if not (candidate.is_file() and os.access(candidate, os.X_OK)):
        raise AgentUnavailable(f"agent command '{agent}' is not an executable file")
    return str(candidate)


def prepare_start(agent: str, *, record_thinking: bool) -> AgentStart:
    """Resolve the agent before anything is built; refuse a missing CLI (REQ-001)."""
    return AgentStart(
        agent=agent,
        executable=_executable(agent),
        instruction_file=adapter_for(agent).instruction_file,
        instructions=INSTRUCTIONS,
        plan_template=plans.TEMPLATE,
        record_thinking=record_thinking,
    )


def _root(root: Path | None) -> Path:
    return (root if root is not None else store.default_root()).absolute()


def send_prompt(
    prompt: str,
    session: Path | None = None,
    *,
    root: Path | None = None,
    on_output: Callable[[str], None] = lambda _line: None,
    launcher: Launcher = subprocess.Popen,
) -> PromptReceipt:
    """Run one prompt through the session's agent in its workspace and record the evidence."""
    if not prompt.strip():
        raise SessionError("the prompt is empty")
    context = agent_context(session, root=_root(root))
    setup = context.setup
    if not (Path(setup.executable).is_file() and os.access(setup.executable, os.X_OK)):
        raise AgentUnavailable(f"agent executable '{setup.executable}' is no longer available")
    adapter = adapter_for(setup.agent)
    parser = adapter.parser()
    argv = adapter.argv(setup.executable, prompt, continuing=context.prompts_sent > 0)
    started = time.monotonic()
    exit_code: int | None = None
    try:
        process = launcher(
            argv,
            cwd=context.workspace,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
    except OSError as exc:
        raise AgentUnavailable(f"could not launch the agent: {exc.strerror}") from exc
    try:
        if process.stdout is None:
            raise SessionError("the agent process has no output stream")
        for raw in process.stdout:
            for line in parser.feed(raw.decode("utf-8", errors="replace")):
                on_output(_printable(line))
        exit_code = process.wait()
    except KeyboardInterrupt:
        process.terminate()
        process.wait()
        raise
    finally:
        duration = time.monotonic() - started
    transcript = _printable(parser.transcript())
    plan = context.plan
    user_text = prompt + "\n" + (plan or "")
    run = PromptRun(
        prompt=redact(prompt),
        plan=redact(plan) if plan is not None else None,
        transcript=redact(transcript),
        exit_code=exit_code,
        duration_seconds=duration,
        prompt_words=len(prompt.split()),
        plan_words=plans.word_count(plan),
        plan_digest=hashlib.sha256(plan.encode("utf-8")).hexdigest() if plan is not None else None,
        user_line_hashes=line_hashes(prompt + "\n" + (plans.own_text(plan) if plan else "")),
        integrity=prompt_integrity(user_text, transcript, setup),
    )
    return record_prompt(context.session, run)


def review(session: Path | None = None, *, root: Path | None = None) -> DiffReview:
    return review_diff(session, root=_root(root))
