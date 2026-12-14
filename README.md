<p align="center">
  <img src="https://raw.githubusercontent.com/franndeli/patchground/main/web/public/favicon.svg" width="72" height="72" alt="">
</p>

<h1 align="center">Patchground</h1>

<p align="center"><em>Real code. Real problems. Your tools.</em></p>

<p align="center">
  <a href="https://github.com/franndeli/patchground/actions/workflows/ci.yml"><img src="https://github.com/franndeli/patchground/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/franndeli/patchground/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="License: Apache-2.0"></a>
  <img src="https://img.shields.io/badge/python-3.12%2B-blue" alt="Python 3.12+">
  <a href="https://patchground.dev"><img src="https://img.shields.io/badge/website-patchground.dev-0a7" alt="Website"></a>
</p>

Patchground is an open-source, local-first CLI (`patchground`, short alias `pgnd`) for practising
real software engineering the way it is done now: you think, your AI types. You get a small but
realistic repository with a bug to find or a feature to finish. In an **agent session** you write
your plan or pseudocode in `PLAN.md` and direct **your own** AI agent, the one you already pay for,
to build the fix without it seeing the hidden checks or the reference solution. Patchground runs
the hidden checks on the agent's code in Docker and reports, in three separate parts, what the checks
verified, how you thought and how you worked.

- **Bring your own AI.** `pgnd prompt` runs your agent CLI (Claude Code, Codex CLI, Gemini CLI,
  Cursor CLI or pi) headless with your own login. Patchground never calls a model and never asks for
  an API key; your agent's own plan or billing applies, so a subscription login needs no extra key.
- **Hidden checks stay hidden.** In agent sessions they are sealed inside a container image, not
  anywhere in the session folder. Patchground leaves a canary where they used to be and scans the
  agent's output for probing. It is evidence for practice, not proctoring.
- **Verified, not graded.** Part 1 is test facts. Part 2 is a fixed, deterministic rubric over your
  plan and prompts; no model scores you. Part 3 is process signals. Nothing combines them into a score.
- **Local-first.** No account, no hosted execution, no telemetry. Readable prompts and transcripts
  are stored only if you opt in, only in the session folder, and are never uploaded.

> **Status: early release.** Curated Python and TypeScript challenges ship with the CLI:
> debugging, feature work and architecture. `pgnd list --builtin` or the
> [catalog](https://patchground.dev) shows the current set. Difficulty is not yet
> human-rated.

## Quick start

You need Python 3.12+, [uv](https://docs.astral.sh/uv/), Git and a running Docker engine (Docker
Desktop on macOS, Docker Engine on Linux, WSL2 on Windows).

```sh
uv tool install patchground       # or: pipx install patchground
pgnd doctor                       # checks Docker, Git and disk space, and prints exact fixes
pgnd list --builtin               # the curated challenges bundled with the CLI
pgnd show pagination-last-page    # read the ticket first
pgnd start pagination-last-page   # builds the image and creates your session workspace
```

To try unreleased changes, install with
`uv tool install git+https://github.com/franndeli/patchground` instead. Agent sessions are not in the
0.2.0 release yet; until the next release, install them with
`uv tool install git+https://github.com/franndeli/patchground@adfb8014bd059cb0418a6ce4cd34f3f4ac8810cc`.

## Agent sessions: you plan, your agent builds

You need one agent CLI installed and logged in: `claude`, `codex`, `gemini`, `cursor-agent` or `pi`.

```sh
pgnd start pagination-last-page --agent claude --record-thinking
cd <printed workspace>
# 1. Write PLAN.md: the problem in your words, your hypothesis and the files involved,
#    the steps or pseudocode, and how you will verify it.
pgnd prompt "Implement PLAN.md. Write the failing regression test first."
pgnd check     # hidden checks, run in Docker on the agent's code
pgnd diff      # read what the agent changed; the review is recorded
pgnd prompt "The partial last page still fails for 11 items; re-check the rounding."
pgnd submit
```

- **The ticket is not in the workspace.** It is printed by `start` and kept in the session
  metadata. Your agent learns the problem from your plan and prompts, which is the skill being
  practised. The workspace gets a `PLAN.md` template and the instruction file your agent reads
  (`CLAUDE.md`, `GEMINI.md` or `AGENTS.md`), telling it to stay in the folder and not hunt for checks.
- **Your agent, your login.** `pgnd prompt` runs the agent CLI in the workspace with your
  environment. For pi, Claude Code and Codex CLI, follow-up prompts ask the CLI to continue the
  same conversation; Gemini CLI and Cursor CLI start fresh each time. `--agent /absolute/path/to/command`
  runs any other CLI with the prompt as its last argument. Only the pi adapter has been exercised end
  to end so far; the others follow each vendor's documented headless mode and are unverified.
- **Editor extensions work too.** `pgnd start <id> --agent editor` seals the checks without needing
  a CLI; use Copilot, Cursor or any extension in the workspace. Patchground cannot see those prompts,
  so prompt-based signals read "not observed"; sealing, checks and the workspace scan still apply.
- **What Patchground refuses.** Agent sessions refuse challenges whose author set
  `ai_policy: forbidden`, and challenges that ship agent configuration your CLI could execute
  (`.claude`, `.mcp.json`, `.codex`, `.gemini`, `.cursor`, `.pi`, `.vscode`). The agent is told to run
  visible tests with `pgnd run`, inside the container; what it runs on your machine is still up to
  it and you, as in any editor.
- **Thinking capture is opt-in.** With `--record-thinking`, each prompt, the plan at that moment and
  the agent's transcript (obvious credentials redacted) go to `.session/thinking/` in the session
  folder. Without it, only counts, hashes and timings are kept. Nothing is uploaded either way.
  Interactive `start` asks; `--json` never prompts and defaults to off.
- **Sealed checks.** Start builds the challenge image, then commits the hidden checks into a
  `patchground-sealed:<session>` image and leaves `.session/hidden/SEALED.md` with a canary token.
  Check and submit copy the checks out of that image into a private temporary folder outside the
  session for the run. This is not read isolation from your own user: the checks are still in the
  installed catalog, the container image and this public repository. Reaching them means leaving the
  workspace on purpose, and the report says when that was seen. Test IDs that `pgnd check` shows you
  are never counted as probing.

The submitted report has three parts:

1. **Verified checks on the agent's code**: per-test results, the regression test, diff scope (the
   plan and instruction files are excluded), test structure, time.
2. **How you thought**: four criteria, each met, not met or not observed, with the reason:
   a plan of at least 30 own words before the first prompt; all four plan sections written; the plan
   names the files the change really touched (from the plans captured at prompt time); at most 30% of
   the added lines in code files appear verbatim in your plan or prompts (you directed rather than
   dictated the code). The plan checks are structural; they do not judge whether your reasoning was
   right.
3. **How you worked**: prompts, failed agent runs, plan revisions, code changes made outside
   `pgnd prompt`, checks and `pgnd diff` reviews
   after the last prompt, hints, time to the first prompt and agent time. An integrity section adds
   whether the canary was seen, references to sealed locations in the agent's transcripts and
   hidden-check names in its output, your prompts and the final workspace. Names can coincide; these
   are facts to look at, not verdicts.

Why no model grades you, and why Patchground launches your CLI instead of calling an API with a key:
[research notes](https://github.com/franndeli/patchground/blob/main/docs/research/ai-native-evaluation.md).

## Classic sessions: you edit the code

Start without `--agent` to solve the challenge yourself, with or without AI help. Open the printed
workspace in your editor. From that workspace:

```sh
pgnd status
pgnd check
# Edit the code, then run pgnd check again.
# To discard edits and try again:
pgnd reset
```

Outside a session directory, select it explicitly with `pgnd check --session <session-path>` or
`pgnd status --session <session-path>`. There is no implicit latest-session fallback. All commands
support `--json`; `start` also accepts `--no-timer` and `--no-history`. `reset --json` requires `--yes`.

`list --builtin` shows the curated challenges bundled with the CLI; `pgnd start <id>` and
`pgnd show <id>` accept their IDs. `list [directory]` scans only immediate challenge folders
(default: the current directory), and `list --installed` shows pinned packs. All of them take
`--type`, `--lang`, `--difficulty` and `--tag` filters. Invalid candidates are reported even when
filters are active. Discovery never builds, runs or grants trust. A bare ID resolves to an existing
local folder first, then a unique installed pack challenge, then a built-in challenge.

Reset restores ordinary starting files and removes ordinary additions, but preserves `.git`,
credential-pattern entries (`.env*`, `*.pem`, `*.key`, `id_*`), the timer and event history. Stop
editors/agents from writing while resetting. Unsafe paths or protected-file collisions are rejected;
filesystem failure can leave a partial reset. Status keeps the last historical check; run a new check
for the restored workspace. There is no undo or automatic backup.

Doctor probes engine reachability/version, Git, and at least 1 GiB free on the session disk. It does
not measure the Docker VM disk or guarantee enough space for every image. It never builds or runs a
challenge. Follow its suggested fixes before starting.

See [the first-session guide](https://github.com/franndeli/patchground/blob/main/docs/first-session.md)
for the full loop and troubleshooting, and [challenge packs](https://github.com/franndeli/patchground/blob/main/docs/packs.md)
for installing third-party challenges.

Sessions live under `~/patchground/sessions/`; set `PATCHGROUND_SESSIONS_DIR` to an absolute path
to keep them elsewhere. Each gets a new Git repository with an initial
baseline commit. Checks never change its HEAD, branches or staging area. The manifest and hidden
checks are frozen in private session metadata outside the editable workspace; removing the original
challenge folder does not break the attempt. The reference solution is never copied.

Image builds can use the network; checks run on an internal Docker network with resource limits.
Start validates structure and builds—it does not run the reference-validation gate. Use
`pgnd validate <challenge-path>` when authoring. Only start local challenges you authored or reviewed:
opening a workspace in your editor can execute project tooling outside Patchground's sandbox.

A check exits `0` only when it has tests and all pass, `1` for nonpassing results (including skipped
checks), and `2` for invalid input or infrastructure problems. Raw test output is never printed.
Status works without Docker. A removed session image must be restored or a new session started;
check does not silently rebuild or pull it. Multi-container services remain deferred; challenges
must use `environment.services: []`.

## Use your AI assistant as a guide to the CLI

The optional [Patchground skill](https://github.com/franndeli/patchground/blob/main/skills/patchground/SKILL.md) helps your assistant explain commands,
find your next step, and interpret results. It guides you without solving the challenge unless you ask.
It does not install the CLI or require a Patchground account or API key.

To install it, download or clone this repository, review `skills/patchground/SKILL.md`, and copy the
whole `skills/patchground` directory into your assistant's skill directory. For assistants that support
the shared Agent Skills location, run this from the repository root:

```sh
mkdir -p ~/.agents/skills
mkdir ~/.agents/skills/patchground && cp -R skills/patchground/. ~/.agents/skills/patchground/
```

The second command refuses an existing destination, including a symlink, rather than overwriting
an installed skill. Review and manage an existing installation separately. If your assistant uses
another skill directory, use that location instead. Restart it or reload its
skills, then ask "Help me get started with Patchground" or "What should I do next in this session?"
The skill works outside this repository and consults installed CLI help and public documentation.
Your assistant's usual permissions and data-sharing settings still apply.

## Practice tools

```sh
pgnd hint
pgnd run -- python -m pytest tests/test_pagination.py
pgnd history
pgnd sessions
```

Hints come from frozen authored metadata; exhaustion succeeds without another event. `run` executes
literal arguments in a disposable container copy with no hidden checks and no host environment
forwarding. Container edits are discarded. It displays only a sanitized output tail (up to 64 KiB),
not verification evidence, and saves neither arguments nor output in session events. Put Patchground
options before `--`, for example `pgnd run --json -- python --version`. Use explicit `sh -c` only
when you want shell syntax inside the container.

New sessions capture initial and completed-check checkpoints in private session Git storage, never
in your branches or staging area. `start --no-history` opts out; older sessions are not migrated.
History skips credential patterns and Git-ignored files, and reports unavailable capture separately
from passing/failing tests. It is filtered history, not a complete replay of ignored files used by
checks or frozen submission evidence. `history` is read-only and remains available after submission;
periodic capture and snapshot restoration are not implemented. Reset still restores originals.
Unsupported or unsafe ignore contexts—including Git includes, linked-worktree metadata, relative
exclusion paths and unsupported Git environment overrides—make history unavailable rather than
silently retaining ignored files; checks remain usable.

## Finish an attempt

```sh
pgnd submit
pgnd report
# Outside the workspace:
pgnd report --session <session-path> --json
```

Submit captures the checked ordinary files, runs fresh checks and saves an immutable local report.
It can finalize a failed attempt (exit `1`); missing regression evidence is explicit, not a pass or
submission gate. Repeating submit returns the same result without rerunning. Further check/reset/hint/run
operations are rejected; start a new session to practice again. Your workspace remains editable,
but later edits cannot change the saved report. Report reads need no Docker.

For supported conventional pytest tests, regression evidence selects genuinely new/changed test
definitions and requires them to fail on original code and pass on final code. Pre-existing failures,
skips, missing tests, collection problems and unsupported/changed harnesses do not count as proof.
The report also records changed checked files (including ordinary Git-ignored files), expected-path
scope, structural test removals, elapsed time and practice-check/hint counts. Binary/non-UTF-8 or
over-1-MiB line counts are unestablished. Assertion-count reductions are facts, not judgments about
semantic test strength. There is no overall score or AI judgment.

Infrastructure errors before finalization leave the attempt open. If a failure occurs after the
bundle is published, retry submit to verify/reconcile it rather than assuming rollback. This is
local evidence, not tamper-proof attestation. See [the feedback contract](https://github.com/franndeli/patchground/blob/main/docs/contracts/feedback.md).

## Author a challenge

```sh
pgnd new my-challenge
pgnd validate my-challenge
```

`new` defaults to `--type debug --lang python` and creates a runnable teaching starter in the
current directory. It refuses any existing destination and never builds or runs automatically.
Choose `--type debug|feature` and `--lang python|typescript` for any of the four starters. The starter includes an intentional defect,
checks and a reference patch; replace them together rather than changing only the ticket.
See [the authoring guide](https://github.com/franndeli/patchground/blob/main/docs/authoring.md) for the full workflow and safety limits.

The curated challenges live in `examples/` and ship inside the package as the built-in catalog. They
are Docker-validated, not yet human-rated for difficulty or realism.

## Validate an authored challenge

`pgnd validate <path>` builds once, proves the broken state fails and the reference passes, then
checks determinism across three runs each of visible-only, combined and reference checks (nine
check containers for this part). Test IDs, statuses, occurrence counts and outcomes must agree; ordering
and timing may differ. A mismatch fails at `determinism`. Only structured results are reported.

Success writes a local `verification.json`; failure removes an earlier Patchground record.
Use `--no-write` for read-only validation. Three stable runs are bounded evidence, not a guarantee
that a challenge can never be flaky.

For supported Python/pytest layouts, `anti_gaming` then probes an empty diff, deletion of editable
test modules, and skipping those modules (three more containers, twelve total). Hidden test IDs,
counts and statuses must match the broken baseline exactly. Mutations use disposable copies and
never change authored files or hidden checks. Conventional `test_*.py` / `*_test.py` modules with
static `test_*` functions or methods in `Test*` classes are supported; helper-only modules are kept.

Other runners/layouts, absent editable tests, or ineffective mutations are explicitly `not_run`,
not passed. A `valid` result means all executed gates passed: inspect step statuses before claiming
anti-gaming coverage. This bounded probe does not prevent malicious test runners, forged results,
custom discovery/plugin bypasses or local cheating.

## Website

The product homepage, [patchground.dev](https://patchground.dev), lives in `web/`. Preview it locally with
`npm --prefix web run dev`, then open `http://127.0.0.1:4173`. The landing tells one story (code got cheap,
judgement did not) with a real recorded session; the challenge catalog and the platform comparison
have their own pages. It does not host execution.
It is a static Astro site (`npm --prefix web ci` first); the challenge catalog is rendered at build
time from `examples/*/challenge.yaml` and the registry index. See the web README for checks, the
static build, and the separate deployment approval gate.

## Develop

```sh
git clone https://github.com/franndeli/patchground && cd patchground
uv sync
uv run pgnd validate examples/pagination-last-page
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run pytest                 # Docker tests are skipped if no engine is reachable
PATCHGROUND_REQUIRE_DOCKER=1 uv run pytest -m docker  # require integration tests to run
```

One-time setup per clone: `brew install gitleaks && git config core.hooksPath .githooks`.

Specs: `goal-and-requirements.md`, `architecture.md`, `docs/contracts/`, `src/patchground/*/SPEC.md`.

## Contributing and security

Bug reports, challenge feedback and pull requests are welcome; see
[CONTRIBUTING](https://github.com/franndeli/patchground/blob/main/.github/CONTRIBUTING.md).
Please report vulnerabilities privately, as described in the
[security policy](https://github.com/franndeli/patchground/blob/main/.github/SECURITY.md).

## License

Apache-2.0 for the CLI. Each challenge declares its own `content_license`.
