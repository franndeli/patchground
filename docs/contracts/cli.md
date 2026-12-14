---
id: patchground-contract-cli
type: architecture-design
status: draft
title: "Contract: CLI"
parent: patchground-architecture
depends-on: [patchground-contract-execution, patchground-contract-security, patchground-contract-feedback]
---

# CLI

The binary is `patchground` with the alias `pgnd` (not `pg`, which developers read as Postgres).

## Global rules

- Every command supports `--json`: exactly one JSON document on stdout, nothing else; human output
  (Rich) otherwise. Prompts never appear in `--json` mode — a command that needs consent fails with a
  clear error unless `--yes` is given.
- Manifest errors name the file and line.
- The CLI never prints the reference solution or hidden test sources.
- Exit codes: `0` success; `1` a check/validation failed, a diagnostic command failed or exceeded a
  recognized limit, or a listing contains invalid candidates — for `validate` this includes an invalid
  manifest, which is a validation result; `2` a usage error, an environment problem (engine
  unreachable, git missing, unwritable folder) or an internal error. A `--json` command that cannot
  produce its result prints `{"error": {"kind": "environment" | "internal" | "interrupted" | "consent_required",
  "message": ...}}`. Ctrl-C exits `130`.
- Commands that act on a session use the session containing the current working directory or an
  explicit `--session <path>`. Outside a session, require selection rather than silently choosing
  the latest attempt.

## Implemented commands

The local practice loop implements `validate <reference> [--yes]`,
`start <reference> [--yes] [--no-timer] [--no-history]`,
`check [--session <path>]`, `status [--session <path>]` and
`reset [--session <path>] [--yes]`, `doctor`, `list [directory]`, `show <path>` and
`new <id> [--type debug] [--lang python]`, `submit [--session <path>]` and
`report [--session <path>]`, `hint [--session <path>]`, `history [--session <path>]`,
`sessions` and `run [--session <path>] -- <command> [arguments]`,
each with `--json`, together with `pack add <source> [--ref REV]`, `pack list`,
`pack update <name> [--ref REV] [--yes]`, `pack remove <name> [--yes]`, `list --installed` and
`list --builtin`. Start accepts local paths, installed references or built-in IDs; it freezes check
inputs and builds, without applying the reference solution. Human start output ends with the next
commands to run from the workspace. Sessions are created under `~/patchground/sessions/`, or under
`PATCHGROUND_SESSIONS_DIR` when it is set to an absolute path; a relative value is an environment
error, and doctor reports it as `invalid_setting`.
Status needs no container engine. Checks with no tests or any skipped test do not count as passing.

Local discovery reads immediate challenge folders only; it never builds, runs, installs, resolves
IDs or grants trust. `list` returns matching metadata and all invalid candidates; `show` returns
metadata and ticket. `list --installed` selects installed discovery, cannot combine with a directory,
and exposes qualified references. `list --builtin` lists the curated catalog bundled with the CLI;
a directory, `--installed` and `--builtin` are mutually exclusive. When plain `list` finds nothing,
human output points to `list --builtin` and `new`; JSON is unchanged. Start/show/validate resolve
unique installed IDs or `pack-name:challenge-id`, then built-in IDs; existing local folders and
explicit paths retain local behavior. Validating a built-in challenge never writes into the catalog. Invalid challenge results exit `1`; invalid command arguments or inaccessible
directories exit `2`. An empty listing succeeds. Doctor probes engine reachability/version, Git and
session-disk availability, exits `0` if healthy and `2` otherwise; it does not measure Docker VM disk.

Authoring `new` creates `<current-directory>/<id>` from packaged runnable assets for
`--type debug|feature` and `--lang python|typescript`. The ID follows the manifest slug rules.
Defaults remain debug/python; unsupported combinations exit `2` before writing. Any existing destination, including a dangling symlink, is refused. There
is no overwrite option, Git initialization or automatic container execution. Success exits `0`;
JSON returns `{id, path, type, language, files}` with relative paths, never source contents.
Creation failures exit `2`; safe rollback may leave concurrent additions/replacements intact.

`submit` runs fresh checks against captured input and saves a final report, even for an unsuccessful
solution. It exits `0` for passing checks, `1` for nonpassing checks and `2` for environment/storage
problems. Missing regression evidence does not block finalization. Repeated submission returns the
same frozen result without rerunning. Further check/reset/hint/run operations are rejected on a submitted
session; the workspace remains user-owned and editable. `report` reads a saved report without Docker
and exits `0` even when it describes failed checks; an active session has no final report (exit `2`).
Both select the current session or explicit `--session`, never an implicit latest session.
Built-in AI remains deferred; agent-session prompts and transcripts are described below. Status exposes active/submitted state and stops the timer at
submission request time.

`hint` reveals the next hint from frozen authored metadata and records its one-based index, not the
hint text. No hints or exhaustion succeeds with an explicit empty result and no new event; the result
includes `total`, so "this challenge has no hints" is distinguishable from "all revealed".
`sessions` lists local attempts newest first without Docker or implicit selection; invalid candidates
are reported and cause exit `1`. An empty listing succeeds; inaccessible storage exits `2`. The
result names its `root`, and human output says the list covers every attempt there. Commands that
need a session and cannot select one point to `pgnd sessions`; there is still no implicit fallback.
Human `list --builtin` output omits installed-catalog paths (JSON keeps them).

`run` requires the `--` boundary. Arguments after it are literal container argv, including flags such
as `--json`; shell syntax requires an explicit container `sh -c`. Patchground options go before it.
Only an editable-workspace copy is supplied, never frozen hidden checks; container edits are discarded.
Output is a sanitized combined tail of at most 64 KiB, always labelled tail-only. JSON returns
`exit_code`, `limit`, `duration_seconds`, `output_tail`, `output_tail_only`; command exit codes remain
data while the CLI exits `0` for success, `1` for nonzero/limited execution, `2` for infrastructure or
usage failure, and `130` for interruption. No JUnit or correctness claim is involved. Arguments and
output are never persisted in session events, and parse failures never echo command arguments.

New sessions capture initial and completed-check checkpoints by default; `--no-history` disables
capture. Existing sessions without history configuration remain unchanged. Capture failure reports
`history.state=unavailable` without invalidating check evidence. `history` reads private checkpoint
metadata without Docker, including after submission; no restore operation is provided. Periodic
background capture is deferred. Checkpoints never modify the learner's Git repository.

Agent sessions (REQ-001 to REQ-010 in `patchground-goal`): `start --agent <name|absolute path>`
accepts `claude`, `codex`, `gemini`, `cursor`, `pi`, `editor` (sealed session for editor extensions,
no `prompt`) or an executable path, and refuses a missing CLI with exit `2` before resolving or
building anything; `ai_policy: forbidden` challenges are refused. `--record-thinking/--no-record-thinking` sets
opt-in thinking capture; human start asks only on a terminal (default no), otherwise and in JSON
it defaults to off. `prompt <text> [--session]` runs the session's agent headless in the workspace,
streams its readable output in human mode, and returns `{session, index, exit_code,
duration_seconds, integrity, thinking_recorded}`; it exits `0` when the agent exits `0`, `1` when the
agent fails and `2` for a classic, editor-only or submitted session, a prompt already running, a
missing agent or storage problems. `reset` and `submit` exit `2` while a prompt runs.
`diff [--session]` returns `{session, files: [{path, kind, diff}]}` against the starting files and
records a review; binary or over-1-MiB files are named without content. Both reject classic and
submitted sessions. `submit` adds the agent parts to the report of agent sessions.

Pack add imports committed files without execution. Start/validate require exact-version consent
before installed builds, including through cache paths. Missing consent exits `2` with a structured
`consent_required` error plus `review`; JSON never prompts. Interactive confirmation shows complete
recipes and binds the retry to the reviewed identity. `--yes` explicitly approves the selected
version. Update reviews changed challenges and recipes before activation. Remove requires confirmation
and preserves sessions. Installed validation uses disposable verified copies and never writes a
cache verification record. All installed packs are labelled unofficial.

The table below also describes planned commands and options; it is not a claim that they all exist.

## Commands

| Command | Behavior |
| --- | --- |
| `list [directory] [--builtin] [--installed] [--type] [--lang] [--difficulty] [--tag]` | Local immediate-folder discovery by default; `--builtin` selects the bundled curated catalog; `--installed` selects pinned pack challenges. |
| `show <reference>` | Local or verified installed metadata and ticket; never the solution. |
| `start <challenge> [--agent <agent>] [--record-thinking] [--no-timer] [--no-history]` | Consent if untrusted, build the image, create the session and workspace, print the ticket and workspace path. |
| `check` | Run visible and hidden checks; report pass/fail per test. Never touches the user's git state. |
| `reset` | Restore ordinary workspace files after confirmation; preserve Git, credential-pattern files, timer and history. `--json` requires `--yes`. |
| `status` | Current session: elapsed time vs timebox, last check result. |
| `hint` | Reveal the next hint; logged. |
| `run -- <cmd>` | Run a command in the challenge container on the internal network. |
| `prompt <text> [--session <path>]` | Agent sessions: run the user's agent CLI headless in the workspace and record prompt evidence. |
| `diff [--session <path>]` | Agent sessions: show workspace changes against the starting files and record the review. |
| `submit [--session <path>]` | Finalize captured evidence and write verified outcomes; agent sessions add the rubric, process signals and integrity. |
| `report [--session <path>]` | Read an immutable final report without Docker. |
| `sessions` | List local attempts newest first and report invalid entries, without Docker. |
| `history [--session <path>]` | Read private, privacy-filtered initial/check checkpoint metadata; never restore files. |
| `new <id> [--type debug] [--lang python]` | Create a runnable starter in a new folder from packaged templates; never overwrite or execute. |
| `validate <path> [--no-write]` | Run `patchground-contract-verification`; CI-friendly. Progress goes to stderr; `--no-write` leaves `verification.json` untouched. |
| `doctor` | Check Docker (or Podman), git, disk; print exact fixes (WSL2 on Windows). |
| `pack add <source> [--ref REV]`, `pack list\|update\|remove` | Public HTTPS/local committed packs, pinned by identity with explicit consent. |
| `pack publish`, `pack add <name>` | **Planned.** Validate a pack and mark its repository discoverable; resolve a bare name through the public registry index (`patchground-registry`). Not implemented. |
| `config set <key> <value>` | **Planned, not implemented.** Defaults: provider, model, editor command. |
| `debrief --ai [--provider] [--yes]` | **Deferred from launch.** Experimental AI coaching on a submitted session; not shipped. |
| `generate ...` | **Deferred from launch.** Exists only once a generator experiment succeeds. |

`cli` contains no business logic: each command parses arguments, calls one module entry point, and
renders its result.
