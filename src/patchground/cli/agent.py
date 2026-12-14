"""Agent-session commands: send a prompt through the user's agent and review its changes."""

from __future__ import annotations

import difflib
from collections.abc import Callable
from typing import Annotated, Any

import typer
from rich.console import Console
from rich.text import Text

from patchground.agent import review, send_prompt
from patchground.cli.render import (
    EXIT_ERROR,
    EXIT_FAILED,
    EXIT_INTERRUPTED,
    emit,
    emit_error,
    stdout_console,
)
from patchground.cli.sessions import JsonOption, SessionOption
from patchground.sessions import SessionError
from patchground.sessions.models import DiffReview, PromptReceipt, ReviewedFile


def _guard[T](call: Callable[[], T], json_mode: bool) -> T:
    try:
        return call()
    except SessionError as exc:
        emit_error("environment", str(exc), json_mode)
        raise typer.Exit(EXIT_ERROR) from exc
    except KeyboardInterrupt as exc:
        emit_error("interrupted", "interrupted", json_mode)
        raise typer.Exit(EXIT_INTERRUPTED) from exc
    except Exception as exc:
        emit_error("internal", "agent operation failed unexpectedly", json_mode)
        raise typer.Exit(EXIT_ERROR) from exc


def _receipt(console: Console, receipt: PromptReceipt) -> None:
    status = "finished" if receipt.exit_code == 0 else f"exited with {receipt.exit_code}"
    console.print(
        Text(f"prompt {receipt.index}: agent {status} in {receipt.duration_seconds:.0f}s")
    )
    integrity = receipt.integrity
    for seen, message in (
        (integrity.canary, "the canary token from the sealed-checks notice appeared"),
        (bool(integrity.references), "the agent output mentioned sealed locations"),
        (bool(integrity.agent_hidden_identifiers), "the agent output named hidden checks"),
    ):
        if seen:
            console.print(Text(f"recorded: {message}", style="yellow"))
    if integrity.user_hidden_identifiers or integrity.user_references:
        console.print(
            Text(
                "recorded: your prompt or plan named hidden checks or sealed locations",
                style="yellow",
            )
        )
    console.print(Text("Next: pgnd check, then pgnd diff to review the changes.", style="dim"))


def prompt(
    text: Annotated[str, typer.Argument(help="What you want your agent to do next.")],
    session: SessionOption = None,
    json_mode: JsonOption = False,
) -> None:
    """Send a prompt to this session's agent CLI, headless, in the workspace."""
    console = stdout_console()

    def show(line: str) -> None:
        if not json_mode:
            console.print(Text(line), markup=False)

    receipt = _guard(lambda: send_prompt(text, session, on_output=show), json_mode)
    emit(receipt.model_dump(mode="json"), lambda out: _receipt(out, receipt), json_mode)
    if receipt.exit_code != 0:
        raise typer.Exit(EXIT_FAILED)


def _unified(change: ReviewedFile) -> list[str]:
    if (change.kind != "added" and change.original is None) or (
        change.kind != "deleted" and change.current is None
    ):
        return [f"Binary or large file {change.kind}: {change.path}"]
    if change.kind == "modified" and change.original == change.current:
        return [f"File mode changed: {change.path}"]
    return list(
        difflib.unified_diff(
            (change.original or "").splitlines(),
            (change.current or "").splitlines(),
            f"a/{change.path}" if change.kind != "added" else "/dev/null",
            f"b/{change.path}" if change.kind != "deleted" else "/dev/null",
            lineterm="",
        )
    )


def _show_diff(console: Console, result: DiffReview) -> None:
    if not result.files:
        console.print(Text("No changes against the starting files."))
    for change in result.files:
        for line in _unified(change):
            style = (
                "green"
                if line.startswith("+") and not line.startswith("+++")
                else "red"
                if line.startswith("-") and not line.startswith("---")
                else None
            )
            console.print(Text(line, style=style or ""), markup=False)
    console.print(Text(f"{len(result.files)} file(s) changed; review recorded.", style="dim"))


def diff(session: SessionOption = None, json_mode: JsonOption = False) -> None:
    """Show the workspace changes against the starting files and record the review."""
    result = _guard(lambda: review(session), json_mode)
    document: dict[str, Any] = {
        "session": str(result.session),
        "files": [
            {"path": change.path, "kind": change.kind, "diff": "\n".join(_unified(change))}
            for change in result.files
        ],
    }
    emit(document, lambda console: _show_diff(console, result), json_mode)
