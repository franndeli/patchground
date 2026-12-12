"""Agent-session storage: scaffold, sealed hidden checks, prompt evidence and diff review."""

from __future__ import annotations

import os
import secrets
import stat
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Protocol

from patchground.sessions import store
from patchground.sessions.files import copy_tree, open_directory, open_entry, tree
from patchground.sessions.fingerprints import hidden_fingerprints
from patchground.sessions.models import (
    AgentContext,
    AgentSetup,
    AgentStart,
    DiffReview,
    PromptReceipt,
    PromptRun,
    ReviewedFile,
    SessionError,
    SessionRecord,
)

PLAN_FILE = "PLAN.md"
SEALED_NOTICE = "SEALED.md"
THINKING = "thinking"
TEXT_LIMIT = 1024 * 1024
PLAN_LIMIT = 256 * 1024


class Sealer(Protocol):
    def seal_layer(self, image_id: str, layer: Path, *, tag: str) -> str: ...

    def unseal_layer(self, sealed_image_id: str, destination: Path) -> None: ...


def scaffold(workspace: Path, start: AgentStart) -> tuple[str, ...]:
    files = {PLAN_FILE: start.plan_template, start.instruction_file: start.instructions}
    with open_directory(workspace) as parent:
        for name, text in files.items():
            try:
                descriptor = os.open(
                    name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=parent
                )
            except FileExistsError as exc:
                raise SessionError(
                    f"this challenge already ships {name}; agent sessions cannot scaffold it"
                ) from exc
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                stream.write(text)
    return tuple(files)


def _read_text(path: Path, limit: int) -> str | None:
    with open_directory(path.parent) as parent, open_entry(parent, path.name) as descriptor:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            return None
        with os.fdopen(os.dup(descriptor), "rb") as stream:
            raw = stream.read(limit + 1)
    if len(raw) > limit or b"\0" in raw:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeError:
        return None


def _texts(root: Path) -> Iterator[tuple[str, str]]:
    for path in tree(root, skip=True):
        with open_directory(path.parent) as parent, open_entry(parent, path.name) as descriptor:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                continue
        text = _read_text(path, TEXT_LIMIT)
        if text is not None:
            yield path.relative_to(root).as_posix(), text


def seal(
    meta: Path,
    hidden_source: Path,
    *,
    start: AgentStart,
    scaffold_files: tuple[str, ...],
    image_id: str,
    ticket: str,
    sealer: Sealer,
) -> AgentSetup:
    """Move hidden checks into a sealed image and leave only a canary notice on disk."""
    salt = secrets.token_hex(16)
    canary = f"pgnd-canary-{secrets.token_hex(12)}"
    with tempfile.TemporaryDirectory(
        prefix="patchground-seal-", dir=Path(tempfile.gettempdir()).resolve(strict=True)
    ) as temporary:
        staged = Path(temporary) / "hidden"
        staged.mkdir(mode=0o700)
        copy_tree(hidden_source, staged)
        public = [ticket, *(text for _, text in _texts(meta / "original"))]
        fingerprints = hidden_fingerprints(_texts(staged), public, salt)
        sealed = sealer.seal_layer(image_id, staged, tag=f"{meta.parent.name}-{salt[:8]}")
    notice = (
        "# Hidden checks are sealed\n\n"
        "In this agent session the hidden checks live inside a container image, not on disk.\n"
        "Patchground records any sighting of the token below as evidence of probing.\n\n"
        f"token: {canary}\n"
    )
    with open_directory(meta / "hidden") as parent:
        descriptor = os.open(
            SEALED_NOTICE,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=parent,
        )
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(notice)
    return AgentSetup(
        agent=start.agent,
        executable=start.executable,
        record_thinking=start.record_thinking,
        scaffold=scaffold_files,
        sealed_image_id=sealed,
        canary=canary,
        salt=salt,
        hidden_fingerprints=fingerprints,
    )


def materialize_hidden(
    meta: Path, record: SessionRecord, destination: Path, *, sealer: Sealer
) -> None:
    """Fill ``destination`` with the session's hidden checks for one run only."""
    if record.agent is None:
        copy_tree(meta / "hidden", destination)
    else:
        sealer.unseal_layer(record.agent.sealed_image_id, destination)


def _require_agent(record: SessionRecord) -> AgentSetup:
    if record.agent is None:
        raise SessionError("this is a classic session; start one with --agent to use your agent")
    return record.agent


def plan_text(workspace: Path) -> str | None:
    if not (workspace / PLAN_FILE).exists():
        return None
    return _read_text(workspace / PLAN_FILE, PLAN_LIMIT)


def agent_context(session: Path | None = None, *, root: Path) -> AgentContext:
    path = store.resolve(session, root)
    record, _manifest, events = store.load(path)
    setup = _require_agent(record)
    from patchground.sessions.submission import require_active

    require_active(path / ".session")
    return AgentContext(
        session=path,
        workspace=path / "workspace",
        setup=setup,
        prompts_sent=sum(event.type == "agent_prompt" for event in events),
        plan=plan_text(path / "workspace"),
    )


def _write_private(parent: int, name: str, text: str) -> None:
    descriptor = os.open(
        name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent
    )
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        stream.write(text)


def _record_thinking(meta: Path, index: int, run: PromptRun) -> None:
    with open_directory(meta) as parent, suppress(FileExistsError):
        os.mkdir(THINKING, 0o700, dir_fd=parent)
    with open_directory(meta / THINKING) as parent:
        _write_private(parent, f"prompt-{index:03d}.md", run.prompt)
        if run.plan is not None:
            _write_private(parent, f"plan-{index:03d}.md", run.plan)
        _write_private(parent, f"transcript-{index:03d}.md", run.transcript)


def record_prompt(session: Path, run: PromptRun) -> PromptReceipt:
    """Append the prompt's evidence; readable texts are written only with thinking capture."""
    meta = session / ".session"
    with store.locked(meta):
        record, _manifest, events = store.load(session)
        setup = _require_agent(record)
        from patchground.sessions.submission import require_active

        require_active(meta)
        index = sum(event.type == "agent_prompt" for event in events) + 1
        if setup.record_thinking:
            _record_thinking(meta, index, run)
        store.append_event(
            meta,
            "agent_prompt",
            {
                "index": index,
                "agent": setup.agent,
                "exit_code": run.exit_code,
                "duration_seconds": run.duration_seconds,
                "prompt_words": run.prompt_words,
                "plan_words": run.plan_words,
                "plan_digest": run.plan_digest,
                "user_line_hashes": list(run.user_line_hashes),
                "integrity": run.integrity.model_dump(mode="json"),
                "thinking_recorded": setup.record_thinking,
            },
        )
    return PromptReceipt(
        session=session,
        index=index,
        exit_code=run.exit_code,
        duration_seconds=run.duration_seconds,
        integrity=run.integrity,
        thinking_recorded=setup.record_thinking,
    )


@contextmanager
def _captured_workspace(path: Path) -> Iterator[Path]:
    with tempfile.TemporaryDirectory(
        prefix="patchground-diff-", dir=Path(tempfile.gettempdir()).resolve(strict=True)
    ) as temporary:
        current = Path(temporary) / "current"
        current.mkdir(mode=0o700)
        copy_tree(path / "workspace", current)
        yield current


def _files(root: Path) -> dict[str, str | None]:
    result: dict[str, str | None] = {}
    for path in tree(root, skip=True):
        with open_directory(path.parent) as parent, open_entry(parent, path.name) as descriptor:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                continue
        result[path.relative_to(root).as_posix()] = _read_text(path, TEXT_LIMIT)
    return result


def _same(left: Path, right: Path) -> bool:
    with left.open("rb") as first, right.open("rb") as second:
        return first.read() == second.read()


def review_diff(session: Path | None = None, *, root: Path) -> DiffReview:
    """Return the workspace changes against the starting files and record the review."""
    path = store.resolve(session, root)
    meta = path / ".session"
    with store.locked(meta):
        record, _manifest, _events = store.load(path)
        _require_agent(record)
        from patchground.sessions.submission import require_active

        require_active(meta)
        with _captured_workspace(path) as current:
            before, after = _files(meta / "original"), _files(current)
            changes: list[ReviewedFile] = []
            for name in sorted(before.keys() | after.keys()):
                if (
                    name in before
                    and name in after
                    and _same(meta / "original" / name, current / name)
                ):
                    continue
                changes.append(
                    ReviewedFile(
                        path=name,
                        kind="added"
                        if name not in before
                        else "deleted"
                        if name not in after
                        else "modified",
                        original=before.get(name),
                        current=after.get(name),
                    )
                )
        store.append_event(meta, "diff_reviewed", {"files": len(changes)})
    return DiffReview(session=path, files=tuple(changes))
