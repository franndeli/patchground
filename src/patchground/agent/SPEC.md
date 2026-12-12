---
id: patchground-agent
type: module-design
title: "Module: agent"
status: draft
parent: patchground-architecture
depends-on: [patchground-sessions]
implements: [patchground-contract-security, patchground-contract-cli]
---

# agent

Runs agent sessions on the user's side of the boundary: the user's own agent CLI, launched headless
in the workspace with the user's environment and login. It never calls a model, holds a key or
imports an AI SDK. Requirements: REQ-001, REQ-003 to REQ-005 and REQ-010 in `patchground-goal`.

## Owns

- **Adapters** (`adapters.py`): per agent, the executable, the instruction file it reads, the argv
  for a first and a follow-up prompt, and an output parser. pi uses `--mode json` and keeps agent
  text, tool calls and tool results clipped to 2,000 characters, never the system prompt; Claude Code
  uses `stream-json` with the same shape; Codex, Gemini and Cursor are read as plain text. An absolute
  executable path is a custom agent that receives the prompt as its last argument. Only pi has been
  exercised end to end.
- **Start preparation** (`prepare_start`): resolve the executable before anything is built and hand
  `sessions` the instruction text and `PLAN.md` template as an `AgentStart`.
- **Prompt runs** (`send_prompt`): `sessions.reserve_prompt` journals the index, process and a
  workspace digest under the lock; the agent then runs outside the lock (so it can call `pgnd run`),
  its output is redacted before it is shown, and word counts, the plan digest, the files the plan
  names, hashes of the user's substantive lines and integrity counts over the full, unclipped output
  go to `sessions.record_prompt`, also when the run fails or is interrupted. Named CLIs resolve only
  from absolute PATH entries outside the sessions folder; `editor` sessions have no executable.
- **Plan parsing** (`plan.py`) and **integrity scans** (`scan.py`): pure functions shared with
  `report`. References to sealed locations are counted only in agent output; hidden-check names are
  counted separately in agent output and in the user's own prompt and plan.
- **Diff review** (`review`): delegates to `sessions.review_diff`; rendering stays in `cli`.

## Boundary

Imports `sessions` only. `report` imports `plan` and `scan`; nothing else imports this module except
`cli`. It never touches the container engine or session storage directly.
