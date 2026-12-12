"""Start agent sessions and send prompts through the user's own agent CLI."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import IO, Protocol

from patchground.agent import plan as plans
from patchground.agent.adapters import ADAPTERS, EDITOR, adapter_for
from patchground.agent.scan import prompt_integrity
from patchground.sessions import store
from patchground.sessions.agentmode import record_prompt, reserve_prompt, review_diff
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
- Run the visible tests in Patchground's container, not on this machine:
  `pgnd run -- <test command>` (for example `pgnd run -- python -m pytest -q`). It never includes
  the hidden checks.
"""

_LABEL = r"[\"']?(?i:api[_-]?key|access[_-]?token|auth[_-]?token|secret|password)[\"']?\s*[:=]\s*"
_SECRETS = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----"
    r"|\bsk-[A-Za-z0-9_-]{16,}"
    r"|\bgh[pousr]_[A-Za-z0-9]{20,}"
    r"|\bgithub_pat_[A-Za-z0-9_]{20,}"
    r"|\bAKIA[0-9A-Z]{16}\b"
    r"|\bxox[abprs]-[A-Za-z0-9-]{10,}"
    rf"|(?P<label>{_LABEL})(?P<quote>[\"']?)[^\s\"',}}]+",
    re.DOTALL,
)
_CONTROLS = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|[\x00-\x08\x0b-\x1f\x7f]")


class AgentUnavailable(SessionError):
    """The selected agent CLI is not installed or not executable."""


class Process(Protocol):
    stdout: IO[bytes] | None

    def wait(self) -> int: ...

    def terminate(self) -> None: ...

    @property
    def pid(self) -> int: ...


Launcher = Callable[..., Process]


def _redacted(match: re.Match[str]) -> str:
    label = match.group("label")
    return f"{label}{match.group('quote')}[redacted]" if label else "[redacted]"


def redact(text: str) -> str:
    return _SECRETS.sub(_redacted, text)


def _clean(text: str) -> str:
    return redact(_CONTROLS.sub("", text))


def _trusted_executable(name: str, excluded: Path) -> str:
    """Search only absolute PATH entries, outside the sessions folder, and resolve the target."""
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        directory = Path(entry)
        if not entry or not directory.is_absolute():
            continue
        candidate = directory / name
        if not (candidate.is_file() and os.access(candidate, os.X_OK)):
            continue
        target = candidate.resolve(strict=True)
        if excluded == target or excluded in target.parents:
            continue
        return str(target)
    raise AgentUnavailable(
        f"agent CLI '{name}' is not installed or not on PATH; install and log in to it, "
        "then start again"
    )


def _executable(agent: str, sessions_root: Path) -> str | None:
    if agent == EDITOR:
        return None
    if agent in ADAPTERS:
        return _trusted_executable(ADAPTERS[agent].executable, sessions_root)
    candidate = Path(agent)
    if not candidate.is_absolute():
        known = ", ".join([*sorted(ADAPTERS), EDITOR])
        raise AgentUnavailable(f"unknown agent '{agent}': use one of {known} or an absolute path")
    if not (candidate.is_file() and os.access(candidate, os.X_OK)):
        raise AgentUnavailable(f"agent command '{agent}' is not an executable file")
    return str(candidate.resolve(strict=True))


def _root(root: Path | None) -> Path:
    return (root if root is not None else store.default_root()).absolute()


def prepare_start(agent: str, *, record_thinking: bool, root: Path | None = None) -> AgentStart:
    """Resolve the agent before anything is built; refuse a missing CLI (REQ-001)."""
    return AgentStart(
        agent=agent,
        executable=_executable(agent, _root(root)),
        instruction_file=adapter_for(agent).instruction_file,
        instructions=INSTRUCTIONS,
        plan_template=plans.TEMPLATE,
        record_thinking=record_thinking,
    )


def _launchable(executable: str, sessions_root: Path) -> None:
    target = Path(executable)
    if not (target.is_absolute() and target.is_file() and os.access(target, os.X_OK)):
        raise AgentUnavailable(f"agent executable '{executable}' is no longer available")
    resolved = target.resolve(strict=True)
    if resolved != target or sessions_root in resolved.parents:
        raise AgentUnavailable(f"agent executable '{executable}' changed since the session started")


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
    sessions_root = _root(root)
    context = reserve_prompt(session, root=sessions_root)
    setup = context.setup
    if setup.executable is None:
        raise SessionError("this agent session has no agent CLI to run")
    adapter = adapter_for(setup.agent)
    parser = adapter.parser()
    argv = adapter.argv(setup.executable, prompt, continuing=context.index > 1)
    started = time.monotonic()
    exit_code: int | None = None
    try:
        _launchable(setup.executable, sessions_root)
        process = launcher(
            argv,
            cwd=context.workspace,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        try:
            if process.stdout is None:
                raise SessionError("the agent process has no output stream")
            for raw in process.stdout:
                for line in parser.feed(raw.decode("utf-8", errors="replace")):
                    on_output(_clean(line))
            exit_code = process.wait()
        except BaseException:
            process.terminate()
            process.wait()
            raise
    except OSError as exc:
        raise AgentUnavailable(f"could not launch the agent: {exc.strerror}") from exc
    finally:
        plan = context.plan
        user_text = prompt + "\n" + (plan or "")
        run = PromptRun(
            prompt=redact(prompt),
            plan=redact(plan) if plan is not None else None,
            transcript=_clean(parser.transcript()),
            exit_code=exit_code,
            duration_seconds=time.monotonic() - started,
            prompt_words=len(prompt.split()),
            plan_words=plans.word_count(plan),
            plan_digest=hashlib.sha256(plan.encode("utf-8")).hexdigest() if plan else None,
            plan_named_paths=tuple(
                sorted(plans.named_paths(plan, set(context.workspace_files))) if plan else ()
            ),
            user_line_hashes=line_hashes(prompt + "\n" + (plans.own_text(plan) if plan else "")),
            integrity=prompt_integrity(
                user_text, parser.scanned(), setup, context.disclosed_test_ids
            ),
        )
        receipt = record_prompt(context, run)
    return receipt


def review(session: Path | None = None, *, root: Path | None = None) -> DiffReview:
    return review_diff(session, root=_root(root))
