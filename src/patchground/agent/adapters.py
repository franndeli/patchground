"""Known agent CLIs: how to run one prompt headless and how to read what it printed."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol

InstructionFile = Literal["AGENTS.md", "CLAUDE.md", "GEMINI.md"]
TOOL_RESULT_LIMIT = 2000


class OutputParser(Protocol):
    def feed(self, line: str) -> list[str]: ...

    def transcript(self) -> str: ...

    def scanned(self) -> str: ...


class TextParser:
    """Plain output: every line is shown and kept as it is."""

    def __init__(self) -> None:
        self._lines: list[str] = []

    def feed(self, line: str) -> list[str]:
        text = line.rstrip("\n")
        self._lines.append(text)
        return [text]

    def transcript(self) -> str:
        return "\n".join(self._lines) + ("\n" if self._lines else "")

    def scanned(self) -> str:
        return self.transcript()


def _clip(text: str) -> str:
    return text if len(text) <= TOOL_RESULT_LIMIT else text[:TOOL_RESULT_LIMIT] + " […]"


def _text_parts(content: object) -> list[str]:
    if isinstance(content, str):
        return [content]
    if not isinstance(content, list):
        return []
    return [
        str(item.get("text", ""))
        for item in content
        if isinstance(item, dict) and item.get("type") == "text"
    ]


class _JsonEventParser:
    """Shared shape for JSON-lines agents: agent text, tool calls and clipped tool results."""

    def __init__(self) -> None:
        self._sections: list[str] = []
        self._scanned: list[str] = []

    def _agent(self, text: str) -> list[str]:
        if not text.strip():
            return []
        self._sections.append(f"### Agent\n\n{text.strip()}\n")
        self._scanned.append(text)
        return text.strip().splitlines()

    def _tool_call(self, name: str, arguments: object) -> list[str]:
        rendered = json.dumps(arguments, ensure_ascii=False, sort_keys=True)
        self._sections.append(f"### Tool call: {name}\n\n{_clip(rendered)}\n")
        self._scanned.append(rendered)
        return [f"→ {name} {_clip(rendered)[:200]}"]

    def _tool_result(self, name: str, text: str) -> None:
        self._sections.append(f"### Tool result: {name}\n\n{_clip(text)}\n")
        self._scanned.append(text)

    def _event(self, event: dict[str, object]) -> list[str]:
        raise NotImplementedError

    def feed(self, line: str) -> list[str]:
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            stripped = line.rstrip("\n")
            self._scanned.append(stripped)
            return [stripped] if stripped else []
        return self._event(event) if isinstance(event, dict) else []

    def transcript(self) -> str:
        return "\n".join(self._sections)

    def scanned(self) -> str:
        return "\n".join(self._scanned)


class PiJsonParser(_JsonEventParser):
    """``pi --mode json``: assistant messages, tool executions; the system prompt is skipped."""

    def _event(self, event: dict[str, object]) -> list[str]:
        kind = event.get("type")
        if kind == "message_end":
            message = event.get("message")
            if not isinstance(message, dict) or message.get("role") != "assistant":
                return []
            shown: list[str] = []
            content = message.get("content")
            for item in content if isinstance(content, list) else []:
                if not isinstance(item, dict):
                    continue
                if item.get("type") == "text":
                    shown += self._agent(str(item.get("text", "")))
                elif item.get("type") == "toolCall":
                    shown += self._tool_call(str(item.get("name")), item.get("arguments"))
            return shown
        if kind == "tool_execution_end":
            result = event.get("result")
            content = result.get("content") if isinstance(result, dict) else None
            self._tool_result(str(event.get("toolName")), "\n".join(_text_parts(content)))
        return []


class ClaudeStreamParser(_JsonEventParser):
    """``claude -p --output-format stream-json``: assistant blocks and tool results."""

    def _event(self, event: dict[str, object]) -> list[str]:
        message = event.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        shown: list[str] = []
        for item in content if isinstance(content, list) else []:
            if not isinstance(item, dict):
                continue
            if event.get("type") == "assistant" and item.get("type") == "text":
                shown += self._agent(str(item.get("text", "")))
            elif event.get("type") == "assistant" and item.get("type") == "tool_use":
                shown += self._tool_call(str(item.get("name")), item.get("input"))
            elif event.get("type") == "user" and item.get("type") == "tool_result":
                self._tool_result("tool", "\n".join(_text_parts(item.get("content"))))
        return shown


@dataclass(frozen=True)
class Adapter:
    name: str
    executable: str
    instruction_file: InstructionFile
    verified_here: bool
    first: Callable[[str, str], list[str]]
    follow_up: Callable[[str, str], list[str]]
    parser: Callable[[], OutputParser]

    def argv(self, executable: str, prompt: str, *, continuing: bool) -> list[str]:
        return (self.follow_up if continuing else self.first)(executable, prompt)


ADAPTERS: dict[str, Adapter] = {
    "pi": Adapter(
        "pi",
        "pi",
        "AGENTS.md",
        True,
        lambda exe, prompt: [exe, "-p", "--mode", "json", prompt],
        lambda exe, prompt: [exe, "-p", "--mode", "json", "-c", prompt],
        PiJsonParser,
    ),
    "claude": Adapter(
        "claude",
        "claude",
        "CLAUDE.md",
        False,
        lambda exe, prompt: [
            exe,
            "-p",
            "--output-format",
            "stream-json",
            "--verbose",
            "--permission-mode",
            "acceptEdits",
            prompt,
        ],
        lambda exe, prompt: [
            exe,
            "-p",
            "-c",
            "--output-format",
            "stream-json",
            "--verbose",
            "--permission-mode",
            "acceptEdits",
            prompt,
        ],
        ClaudeStreamParser,
    ),
    "codex": Adapter(
        "codex",
        "codex",
        "AGENTS.md",
        False,
        lambda exe, prompt: [exe, "exec", "--sandbox", "workspace-write", prompt],
        lambda exe, prompt: [exe, "exec", "resume", "--last", prompt],
        TextParser,
    ),
    "gemini": Adapter(
        "gemini",
        "gemini",
        "GEMINI.md",
        False,
        lambda exe, prompt: [exe, "--approval-mode", "auto_edit", "-p", prompt],
        lambda exe, prompt: [exe, "--approval-mode", "auto_edit", "-p", prompt],
        TextParser,
    ),
    "cursor": Adapter(
        "cursor",
        "cursor-agent",
        "AGENTS.md",
        False,
        lambda exe, prompt: [exe, "-p", "--output-format", "text", prompt],
        lambda exe, prompt: [exe, "-p", "--output-format", "text", prompt],
        TextParser,
    ),
}

COMMAND = Adapter(
    "command",
    "",
    "AGENTS.md",
    False,
    lambda exe, prompt: [exe, prompt],
    lambda exe, prompt: [exe, prompt],
    TextParser,
)


EDITOR = "editor"


def adapter_for(agent: str) -> Adapter:
    """A known agent by name; an absolute executable path is a custom command agent."""
    return ADAPTERS.get(agent, COMMAND)
