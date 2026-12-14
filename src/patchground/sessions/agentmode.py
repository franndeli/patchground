"""Agent-session storage: scaffold, sealed hidden checks, prompt evidence and diff review."""

from __future__ import annotations

import hashlib
import os
import secrets
import stat
import tempfile
from collections.abc import Iterator, Sequence
from contextlib import contextmanager, suppress
from pathlib import Path, PurePosixPath
from typing import Protocol

from patchground.sessions import store
from patchground.sessions.files import copy_tree, open_directory, open_entry, tree
from patchground.sessions.fingerprints import hidden_fingerprints
from patchground.sessions.models import (
    AgentContext,
    AgentSetup,
    AgentStart,
    DiffReview,
    Event,
    PromptReceipt,
    PromptRun,
    ReviewedFile,
    SessionError,
    SessionRecord,
    now,
)

PLAN_FILE = "PLAN.md"
SEALED_NOTICE = "SEALED.md"
THINKING = "thinking"
TEXT_LIMIT = 1024 * 1024
PLAN_LIMIT = 256 * 1024
AGENT_CONFIGURATION = (".claude", ".mcp.json", ".codex", ".gemini", ".cursor", ".pi", ".vscode")
GENERATED_DIRECTORIES = frozenset(
    {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", "node_modules", ".venv"}
)


class Sealer(Protocol):
    def seal_layer(self, image_id: str, layer: Path, *, tag: str) -> str: ...

    def unseal_layer(self, sealed_image_id: str, destination: Path) -> None: ...


def generated(path: str) -> bool:
    """Tool caches an agent's local test runs leave behind; never evidence of thinking."""
    return any(part in GENERATED_DIRECTORIES for part in PurePosixPath(path).parts)


def refuse_agent_configuration(workspace: Path) -> None:
    """A challenge must not ship configuration an agent CLI would execute on the host."""
    present = {entry.name for entry in workspace.iterdir()}
    shipped = sorted(present.intersection(AGENT_CONFIGURATION))
    if shipped:
        raise SessionError(
            "this challenge ships agent configuration that could run on your machine "
            f"({', '.join(shipped)}); agent sessions refuse it"
        )


def scaffold(workspace: Path, start: AgentStart) -> tuple[str, ...]:
    refuse_agent_configuration(workspace)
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


def _entry(path: Path, limit: int) -> tuple[str, str | None] | None:
    """Digest (with the executable bit) and bounded UTF-8 text of a regular file, read once."""
    with open_directory(path.parent) as parent, open_entry(parent, path.name) as descriptor:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode):
            return None
        digest = hashlib.sha256(b"executable:" if info.st_mode & 0o111 else b"ordinary:")
        kept = bytearray()
        size = 0
        with os.fdopen(os.dup(descriptor), "rb") as stream:
            while chunk := stream.read(65536):
                digest.update(chunk)
                size += len(chunk)
                if size <= limit:
                    kept += chunk
    if size > limit or b"\0" in kept:
        return digest.hexdigest(), None
    try:
        return digest.hexdigest(), kept.decode("utf-8")
    except UnicodeError:
        return digest.hexdigest(), None


def _read_text(path: Path, limit: int) -> str | None:
    entry = _entry(path, limit)
    return entry[1] if entry else None


def _entries(root: Path) -> dict[str, tuple[str, str | None]]:
    result: dict[str, tuple[str, str | None]] = {}
    for path in tree(root, skip=True):
        entry = _entry(path, TEXT_LIMIT)
        if entry is not None:
            result[path.relative_to(root).as_posix()] = entry
    return result


def _texts(root: Path) -> Iterator[tuple[str, str]]:
    for name, (_digest, text) in _entries(root).items():
        if text is not None:
            yield name, text


def workspace_digest(root: Path, scaffold_files: Sequence[str]) -> str:
    """One digest of the code files: the plan, instruction file and tool caches are left out."""
    digest = hashlib.sha256()
    for name, (entry, _text) in sorted(_entries(root).items()):
        if name not in scaffold_files and not generated(name):
            digest.update(f"{name}\0{entry}\n".encode())
    return digest.hexdigest()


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
    with _scratch(meta.parent, "patchground-seal-") as temporary:
        staged = temporary / "hidden"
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
        _write_private(parent, SEALED_NOTICE, notice)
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


def scratch_base(session: Path) -> Path:
    """The system temporary folder, refused when it lies inside the session tree."""
    base = Path(tempfile.gettempdir()).resolve(strict=True)
    owner = session.resolve(strict=True)
    if base == owner or owner in base.parents:
        raise SessionError(
            "the system temporary folder is inside the session; set TMPDIR elsewhere"
        )
    return base


@contextmanager
def _scratch(session: Path, prefix: str) -> Iterator[Path]:
    """A private temporary folder that is guaranteed to lie outside the session tree."""
    with tempfile.TemporaryDirectory(prefix=prefix, dir=scratch_base(session)) as temporary:
        yield Path(temporary)


def materialize_hidden(
    meta: Path, record: SessionRecord, destination: Path, *, sealer: Sealer
) -> None:
    """Fill ``destination`` with the session's hidden checks for one run only."""
    if record.agent is None:
        copy_tree(meta / "hidden", destination)
        return
    owner = meta.parent.resolve(strict=True)
    if owner in destination.resolve(strict=True).parents:
        raise SessionError("hidden checks can never be extracted inside the session folder")
    sealer.unseal_layer(record.agent.sealed_image_id, destination)


def plan_private(record: SessionRecord) -> str | None:
    """The plan file to keep out of checkpoints and bundles when thinking capture is off."""
    if record.agent is None or record.agent.record_thinking:
        return None
    return PLAN_FILE


def drop_private_plan(record: SessionRecord, captured: Path) -> None:
    name = plan_private(record)
    if name is None:
        return
    with open_directory(captured) as parent, suppress(FileNotFoundError):
        os.unlink(name, dir_fd=parent)


def _require_agent(record: SessionRecord) -> AgentSetup:
    if record.agent is None:
        raise SessionError("this is a classic session; start one with --agent to use your agent")
    return record.agent


def plan_text(workspace: Path) -> str | None:
    if not (workspace / PLAN_FILE).exists():
        return None
    return _read_text(workspace / PLAN_FILE, PLAN_LIMIT)


def _alive(pid: object) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def running_prompt(events: Sequence[Event]) -> int | None:
    """The index of a reserved prompt whose agent process is still alive, if any."""
    finished = {event.data.get("index") for event in events if event.type == "agent_prompt"}
    for event in reversed(events):
        if event.type != "agent_prompt_started":
            continue
        index = event.data.get("index")
        if index not in finished and _alive(event.data.get("pid")):
            return int(str(index))
    return None


def require_no_running_prompt(events: Sequence[Event]) -> None:
    index = running_prompt(events)
    if index is not None:
        raise SessionError(
            f"your agent is still working on prompt {index}; wait for it or stop it first"
        )


def _disclosed(events: Sequence[Event]) -> tuple[str, ...]:
    ids: set[str] = set()
    for event in events:
        tests = event.data.get("tests") if event.type == "check_run" else None
        for test in tests if isinstance(tests, list) else ():
            if isinstance(test, dict) and isinstance(test.get("id"), str):
                ids.add(test["id"])
    return tuple(sorted(ids))


def disclosed_test_ids(events: Sequence[Event]) -> tuple[str, ...]:
    """Test IDs the user already saw in practice-check output; never evidence of probing."""
    return _disclosed(events)


def reserve_prompt(
    session: Path | None = None, *, root: Path, pid: int | None = None
) -> AgentContext:
    """Journal the prompt's index and start under the lock before the agent runs (REQ-003)."""
    path = store.resolve(session, root)
    meta = path / ".session"
    with store.locked(meta):
        record, _manifest, events = store.load(path)
        setup = _require_agent(record)
        if setup.executable is None:
            raise SessionError(
                "this agent session uses your editor's agent; prompts there are not observed, "
                "so there is nothing to send through pgnd prompt"
            )
        from patchground.sessions.submission import require_active

        require_active(meta)
        require_no_running_prompt(events)
        index = sum(event.type == "agent_prompt_started" for event in events) + 1
        started_at = now()
        workspace = path / "workspace"
        before = workspace_digest(workspace, setup.scaffold)
        files = tuple(
            name
            for name in sorted(_entries(workspace))
            if name not in setup.scaffold and not generated(name)
        )
        store.append_event(
            meta,
            "agent_prompt_started",
            {
                "index": index,
                "pid": pid if pid is not None else os.getpid(),
                "workspace_before": before,
            },
        )
    return AgentContext(
        session=path,
        workspace=workspace,
        setup=setup,
        index=index,
        started_at=started_at,
        plan=plan_text(workspace),
        workspace_files=files,
        disclosed_test_ids=_disclosed(events),
    )


def _write_private(parent: int, name: str, text: str) -> None:
    descriptor = os.open(
        name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent
    )
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        stream.write(text)


def _record_thinking(meta: Path, index: int, run: PromptRun) -> bool:
    try:
        with open_directory(meta) as parent, suppress(FileExistsError):
            os.mkdir(THINKING, 0o700, dir_fd=parent)
        with open_directory(meta / THINKING) as parent:
            _write_private(parent, f"prompt-{index:03d}.md", run.prompt)
            if run.plan is not None:
                _write_private(parent, f"plan-{index:03d}.md", run.plan)
            _write_private(parent, f"transcript-{index:03d}.md", run.transcript)
    except (OSError, SessionError):
        return False
    return True


def record_prompt(context: AgentContext, run: PromptRun) -> PromptReceipt:
    """Complete the reserved prompt; readable texts are written only with thinking capture."""
    meta = context.session / ".session"
    with store.locked(meta):
        record, _manifest, _events = store.load(context.session)
        setup = _require_agent(record)
        recorded = setup.record_thinking and _record_thinking(meta, context.index, run)
        store.append_event(
            meta,
            "agent_prompt",
            {
                "index": context.index,
                "agent": "custom command" if setup.agent.startswith("/") else setup.agent,
                "started_at": context.started_at.isoformat(),
                "exit_code": run.exit_code,
                "duration_seconds": run.duration_seconds,
                "prompt_words": run.prompt_words,
                "plan_words": run.plan_words,
                "plan_digest": run.plan_digest,
                "plan_named_paths": list(run.plan_named_paths),
                "user_line_hashes": list(run.user_line_hashes),
                "workspace_after": workspace_digest(context.workspace, setup.scaffold),
                "integrity": run.integrity.model_dump(mode="json"),
                "thinking_recorded": recorded,
            },
        )
    return PromptReceipt(
        session=context.session,
        index=context.index,
        exit_code=run.exit_code,
        duration_seconds=run.duration_seconds,
        integrity=run.integrity,
        thinking_recorded=recorded,
    )


def review_diff(session: Path | None = None, *, root: Path) -> DiffReview:
    """Return the workspace changes against the starting files and record the review."""
    path = store.resolve(session, root)
    meta = path / ".session"
    with store.locked(meta):
        record, _manifest, _events = store.load(path)
        _require_agent(record)
        from patchground.sessions.submission import require_active

        require_active(meta)
        with _scratch(path, "patchground-diff-") as temporary:
            current = temporary / "current"
            current.mkdir(mode=0o700)
            copy_tree(path / "workspace", current)
            before, after = _entries(meta / "original"), _entries(current)
        changes: list[ReviewedFile] = []
        for name in sorted(before.keys() | after.keys()):
            old, new = before.get(name), after.get(name)
            if old is not None and new is not None and old[0] == new[0]:
                continue
            changes.append(
                ReviewedFile(
                    path=name,
                    kind="added" if old is None else "deleted" if new is None else "modified",
                    original=old[1] if old else None,
                    current=new[1] if new else None,
                )
            )
        store.append_event(meta, "diff_reviewed", {"files": len(changes)})
    return DiffReview(session=path, files=tuple(changes))
