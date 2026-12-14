"""Thin local-session commands; only structured results, never sandbox output."""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any

import typer
from rich.console import Console
from rich.text import Text
from typer.core import TyperCommand

from patchground.agent import prepare_start
from patchground.cli.consent import emit_required, with_consent
from patchground.cli.render import (
    EXIT_ERROR,
    EXIT_FAILED,
    EXIT_INTERRUPTED,
    EXIT_OK,
    emit,
    emit_error,
)
from patchground.packs.models import ConsentRequired
from patchground.sessions import (
    CheckResult,
    ResetResult,
    SessionError,
    SessionStatus,
    StartedSession,
    check_session,
    reset_session,
    session_status,
    start_session,
)
from patchground.sessions.models import AgentStart, SnapshotStatus

Result = StartedSession | CheckResult | SessionStatus | ResetResult
JsonOption = Annotated[bool, typer.Option("--json", help="Print one JSON document.")]
SessionOption = Annotated[Path | None, typer.Option("--session", help="Select a session path.")]


class SessionCommand(TyperCommand):
    """Keep argument-parsing failures inside the session JSON output contract."""

    def parse_args(self, ctx: Any, args: list[str]) -> list[str]:
        json_mode = "--json" in args
        try:
            return super().parse_args(ctx, args)
        except typer.Exit:
            raise
        except Exception as exc:
            if not json_mode:
                raise
            emit_error("environment", "invalid session command arguments", True)
            raise typer.Exit(EXIT_ERROR) from exc


def _human(console: Console, result: Result) -> None:
    if isinstance(result, StartedSession):
        console.print(Text(f"started {result.challenge_id}"))
        if result.pack is not None:
            console.print(Text(f"unofficial pack: {result.pack.name} @ {result.pack.commit}"))
        console.print(Text(str(result.workspace)))
        if result.agent is not None:
            _agent_notes(console, result)
        if result.history is not None:
            _history(console, result.history)
        console.print(Text(result.ticket))
        console.print(Text("Next steps:", style="bold"))
        console.print(Text(f"  cd {result.workspace}"))
        if result.agent is not None:
            _agent_next_steps(console, result)
        else:
            console.print(Text("  pgnd check     run the checks, including hidden ones"))
            console.print(Text("  pgnd hint      reveal the next authored hint"))
            console.print(Text("  pgnd submit    finish with a verified-outcomes report"))
        console.print(
            Text(
                "Running a command from another folder? Add --session " + str(result.session) + "."
            )
        )
    elif isinstance(result, ResetResult):
        console.print(Text(f"reset {result.challenge_id}; timer and history preserved"))
    elif isinstance(result, SessionStatus):
        console.print(Text(f"session {result.challenge_id}: {result.state}"))
        if result.timer:
            console.print(
                Text(f"elapsed {int(result.elapsed_seconds)}s / {result.timebox_minutes} minutes")
            )
        else:
            console.print(Text("timer off"))
        console.print(Text(f"last check: {result.last_outcome or 'not run'}"))
        if result.last_check is not None:
            _human(console, result.last_check)
    else:
        console.print(Text(f"check: {result.outcome.value}"))
        for test in result.tests:
            console.print(Text(f"{test.status.value}  {test.id}"))
        console.print(Text("  ".join(f"{key}: {value}" for key, value in result.counts.items())))
        if result.limit is not None:
            console.print(Text(f"limit exceeded: {result.limit}"))
        if not result.passed:
            console.print(
                Text(
                    "Test output is not shown. To see visible-test details, run your test command "
                    "with: pgnd run -- <command>",
                    style="dim",
                )
            )
        if result.history is not None:
            _history(console, result.history)


def _agent_next_steps(console: Console, result: StartedSession) -> None:
    console.print(Text("  write PLAN.md   your problem, approach, steps and verification"))
    console.print(Text('  pgnd prompt "…" your agent builds it, with your own login'))
    console.print(Text("  pgnd check      hidden checks on the agent's code"))
    console.print(Text("  pgnd diff       review what the agent changed"))
    console.print(Text("  pgnd submit     verified checks, thinking rubric, process signals"))


def _agent_notes(console: Console, result: StartedSession) -> None:
    console.print(
        Text(
            f"Agent session with {result.agent}. The ticket is not in the workspace: tell your "
            "agent what matters through PLAN.md and your prompts. Hidden checks are sealed in a "
            "container image, away from the agent.",
            style="dim",
        )
    )
    console.print(
        Text(
            "Thinking capture is on: prompts, plan snapshots and agent transcripts stay in this "
            "session folder and are never uploaded."
            if result.record_thinking
            else "Thinking capture is off: only counts, hashes and timings are kept.",
            style="dim",
        )
    )


def _history(console: Console, history: SnapshotStatus) -> None:
    console.print(Text(f"history: {history.state}"))
    if history.detail:
        console.print(
            Text(f"{history.detail}; optional checkpoints only, checks are unaffected", style="dim")
        )


def _invoke(call: Callable[[], Result], json_mode: bool) -> None:
    try:
        result = call()
    except ConsentRequired as exc:
        emit_required(exc, json_mode)
        raise typer.Exit(EXIT_ERROR) from exc
    except SessionError as exc:
        emit_error("environment", str(exc), json_mode)
        raise typer.Exit(EXIT_ERROR) from exc
    except KeyboardInterrupt as exc:
        emit_error("interrupted", "interrupted", json_mode)
        raise typer.Exit(EXIT_INTERRUPTED) from exc
    except Exception as exc:
        # Exception text can itself contain untrusted logs or hidden source.
        emit_error("internal", "session operation failed unexpectedly", json_mode)
        raise typer.Exit(EXIT_ERROR) from exc
    emit(result.model_dump(mode="json"), lambda console: _human(console, result), json_mode)
    raise typer.Exit(
        EXIT_FAILED if isinstance(result, CheckResult) and not result.passed else EXIT_OK
    )


def start(
    path: Annotated[
        str,
        typer.Argument(help="Local folder, built-in ID, installed ID or pack-name:challenge-id."),
    ],
    yes: Annotated[
        bool, typer.Option("--yes", help="Approve the exact selected pack revision.")
    ] = False,
    no_timer: Annotated[bool, typer.Option("--no-timer")] = False,
    no_history: Annotated[
        bool, typer.Option("--no-history", help="Disable checkpoint history.")
    ] = False,
    agent: Annotated[
        str | None,
        typer.Option(
            "--agent",
            help="Start an agent session with your own agent CLI: claude, codex, gemini, "
            "cursor, pi, an absolute path to a command, or editor for an editor extension "
            "(prompts not observed).",
        ),
    ] = None,
    record_thinking: Annotated[
        bool | None,
        typer.Option(
            "--record-thinking/--no-record-thinking",
            help="Keep readable prompts, plan snapshots and agent transcripts in the local "
            "session folder. Off unless you opt in; never uploaded.",
        ),
    ] = None,
    json_mode: JsonOption = False,
) -> None:
    """Start a challenge: a built-in ID, a local folder or an approved installed pack ID."""
    prepared: AgentStart | None = None
    if agent is not None:
        try:
            prepared = prepare_start(agent, record_thinking=bool(record_thinking))
        except SessionError as exc:
            emit_error("environment", str(exc), json_mode)
            raise typer.Exit(EXIT_ERROR) from exc
        if record_thinking is None and not json_mode and sys.stdin.isatty():
            prepared = prepared.model_copy(update={"record_thinking": _ask_thinking_capture()})

    def operation(approved: bool, identity: str | None) -> StartedSession:
        return start_session(
            path,
            timer=not no_timer,
            history=not no_history,
            yes=approved,
            expected_identity=identity,
            agent=prepared,
        )

    _invoke(lambda: with_consent(operation, yes=yes, json_mode=json_mode), json_mode)


def _ask_thinking_capture() -> bool:
    try:
        return typer.confirm(
            "Record your prompts, plan snapshots and the agent's transcript in this session "
            "folder? They stay on this machine and are never uploaded",
            default=False,
        )
    except (KeyboardInterrupt, EOFError, typer.Abort) as exc:
        emit_error("interrupted", "start cancelled", False)
        raise typer.Exit(EXIT_INTERRUPTED) from exc


def check(session: SessionOption = None, json_mode: JsonOption = False) -> None:
    """Run checks on a temporary copy of the selected workspace."""
    _invoke(lambda: check_session(session), json_mode)


def reset(
    session: SessionOption = None,
    yes: Annotated[bool, typer.Option("--yes", help="Confirm destructive reset.")] = False,
    json_mode: JsonOption = False,
) -> None:
    """Restore starting files, preserving Git and credential-pattern entries."""
    if not yes:
        if json_mode:
            emit_error("environment", "reset requires --yes in JSON mode", True)
            raise typer.Exit(EXIT_ERROR)
        try:
            confirmed = typer.confirm(
                "Discard workspace edits and ordinary added files? "
                "Git, credential-pattern files, timer and history are preserved. "
                "Filesystem errors may leave a partial reset",
                default=False,
            )
        except (KeyboardInterrupt, EOFError, typer.Abort) as exc:
            emit_error("interrupted", "reset cancelled", False)
            raise typer.Exit(EXIT_INTERRUPTED) from exc
        if not confirmed:
            emit_error("interrupted", "reset cancelled", False)
            raise typer.Exit(EXIT_INTERRUPTED)
    _invoke(lambda: reset_session(session), json_mode)


def status(session: SessionOption = None, json_mode: JsonOption = False) -> None:
    """Show the selected session without requiring Docker."""
    _invoke(lambda: session_status(session), json_mode)
