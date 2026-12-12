---
id: patchground-goal
type: goal-and-requirements
status: draft
title: Patchground — Goal and Requirements
---

# Patchground

*Real code. Real problems. Your tools.*

## Overview

Patchground is an open-source, local-first engine for practicing real software engineering the way
it is now done: the engineer thinks, the AI types. A CLI (`patchground`, alias `pgnd`) drops the user
into a broken or incomplete repository. In an **agent session** they write a plan or pseudocode in
their own editor and direct **their own** AI agent (the subscription, CLI or editor extension they
already pay for) to build the solution, without that agent seeing the hidden checks or the reference
solution. Patchground runs the hidden checks on the agent's code in a container and reports three
separate things: what the checks verified, how the user thought (a fixed rubric over their plan and
prompts) and how they worked (process signals).

It is an engineering practice engine built around the user's AI, not an AI-powered platform: the
project pays for no inference, hosts no models, holds no API key and ships no coding assistant.
Classic sessions, where the user edits the code themselves, remain available.

It has two layers that stay separate, like Docker and Docker Hub:

- **The format and the runner** — how a challenge is packaged, run and verified. This is the product.
- **The packs** — git repositories of challenges that make them shareable. This is where the
  community lives.

## Problem Statement

Technical interviews are moving from algorithm puzzles to realistic work: debugging unfamiliar code,
adding features to existing repos, reviewing PRs, and using AI tools under scrutiny. There is no
standard, free way to practice these formats:

- **No structured path.** For live-debug or pair-programming rounds the advice is "fix a random
  open-source issue": unstructured, ungraded, no feedback.
- **Paywalls on API wrappers.** Realistic-practice products charge subscriptions largely to cover AI
  and hosted sandboxes the user could run themselves.
- **Output, not judgment.** Practice platforms grade output; employers increasingly look at process —
  navigation, hypotheses, testing, and catching an AI tool's mistakes.

## Target Users

In priority order:

1. Engineers preparing for practical or AI-assisted interview rounds, and engineers learning to
   direct and validate coding agents (the core users; the author is one).
2. Junior developers learning to work in codebases they did not write.
3. Experienced engineers sharpening a specific skill (concurrency, debugging, review, a new stack).
4. Challenge authors — anyone writing a challenge against the open format without knowing the engine.

The product is framed as engineering practice; interview prep is the entry point, and the format must
not be limited to it.

## Jobs to Be Done

- When I have a practical interview coming, I want a realistic broken repo to fix under a timebox in
  my own setup, so I can rehearse the round instead of grinding puzzles.
- When I finish an attempt, I want to know what is verifiably true about my work (checks, whether my
  test really catches the bug, scope of my diff), so I can tell skill from luck.
- When my real job is directing an AI agent, I want to practise turning a ticket into a plan and
  prompts that make my own agent produce a correct fix without it peeking at the tests, so I learn to
  think and verify rather than type.
- When I know a good bug from my own work, I want to package it as a challenge and prove it is sound,
  so others can practice on it.

## Key User Story

Ana has an AI-assisted round next week and a Claude subscription. She runs
`pgnd start duplicate-charges-on-retry --agent claude --record-thinking`, opens the workspace, reads
the ticket and writes in `PLAN.md` what she thinks causes the double charge, where it lives and how
she would prove the fix. She sends `pgnd prompt "Implement PLAN.md; add a regression test first"`;
her own Claude Code does the work with her subscription. `pgnd check` shows two hidden checks red, so
she sharpens the plan and prompts again, reads the agent's changes with `pgnd diff`, and checks again:
14/14. `pgnd submit` reports, in three separate parts, the hidden checks passing on the agent's code,
a rubric (plan written before the first prompt, it named the file the fix touched, Ana did not
dictate the code) and process signals (two prompts, one plan revision, diff reviewed). The agent
never had the hidden checks in reach, and no probing was observed. No account, no extra key.

## Goals

- A new user installs with one command and completes a challenge in their own editor without help.
- Every predefined challenge is fully playable offline, with no API key, after its image is built.
- Someone other than the author can write a challenge from the docs alone and pass `pgnd validate`.
- Every published challenge is proven in its container: the broken state fails and a reference
  solution passes, deterministically. Reusable in-repository CI automation applies that same verifier
  to committed changes with explicit execution consent, factual JSON and no checkout mutation.

## Principles

Hard constraints; when a feature conflicts with one, the principle wins.

1. **Local-first.** Everything core runs on the user's machine. No account, server or subscription.
2. **Bring your own AI.** Agent sessions require the user's own agent and use its existing login.
   Patchground never calls a model, never asks for a key and ships no AI SDK; the core installs and
   runs without the `[ai]` extra, and classic sessions need no AI at all.
3. **Bring your own tools.** The user works in their real editor and real agent.
4. **Verified or it doesn't ship.** A challenge must show in its container that its broken state fails
   and a reference passes. That shows consistency, not completeness or realism; an LLM's opinion is no
   evidence.
5. **Outcomes first, then coaching.** Verified facts, the thinking rubric and process signals are
   reported apart and never combined; "not observed" beats guessing; no overall score.
6. **Format before platform.** The challenge format is the product; the CLI is its reference
   implementation.
7. **Quality over quantity.** Five excellent challenges beat fifty generated ones.
8. **Honest about safety.** Challenge commands never intentionally run on the host; untrusted packs
   need explicit consent before anything is built or run.
9. **Privacy by default.** Nothing leaves the machine through Patchground. The user's agent talks to
   its own provider under its own policy. Readable prompts, plan snapshots and agent transcripts are
   stored only with explicit opt-in, only inside the session folder, and never uploaded.

## Glossary

Code, docs and CLI output use exactly these terms.

| Term | Meaning |
| --- | --- |
| Challenge | One self-contained exercise in one folder: starting codebase, ticket, checks, reference solution, optional debrief questions. |
| Challenge type | `debug`, `feature`, `review`, `refactor`, `architecture` (format v0.1); `incident`, `ai-validation`, `design` are reserved. |
| Pack | A versioned collection of challenges, distributed as a git repository with a `pack.yaml` index. |
| Session | One attempt at a challenge by one user: its workspace, timer, event log and report. |
| Workspace | The git repo the user edits, created fresh per session outside the pack. |
| Check | Running a challenge's verification against the workspace, inside a container. |
| Debrief | The end-of-session report: verified outcomes first, then optional AI coaching. |
| Agent session | A session started with `--agent`: the user's own agent builds the solution from the user's plan and prompts, and hidden checks are sealed from it. Sessions without it are classic sessions. |
| Plan | `PLAN.md` in an agent session's workspace: the user's problem statement, approach, pseudocode steps and verification plan. |
| Thinking capture | Opt-in local storage of readable prompts, plan snapshots and agent transcripts under `.session/thinking/`. |
| Stage | Reserved; progressive requirements inside one challenge. Not in the format until a model exists that builds on any valid earlier solution. |

## Capabilities

- **Public documentation and challenge catalog** at `patchground.dev`, supporting discovery,
  installation and authoring without accounts or hosted execution. The CLI remains the runner.
- **Open challenge format** with a published JSON Schema and precise, file-and-line errors
  (`patchground-contract-challenge-format`).
- **Play a challenge:** list and show challenges, start a session (build image, create workspace,
  print ticket), check, reset, status, progressive hints, and running commands in the challenge
  container (`patchground-contract-cli`). Browse local attempts and read optional privacy-filtered
  initial/check checkpoint history without changing learner Git state; diagnostic container edits
  are discarded.
- **Isolated verification:** every check runs in a container on an internal-only network with
  resource limits (`patchground-contract-execution`).
- **Challenge validation and scaffolding:** `pgnd new` supports Python/TypeScript debugging and
  feature starters; `pgnd validate` is CI-friendly (`patchground-contract-verification`). The curated
  catalog covers both languages and types. TypeScript correctness means runtime test results, not
  static type correctness; bounded additional evidence explicitly reports unsupported syntax.
- **Verified-outcomes report** on submit, including whether the user's regression test fails before
  and passes after (`patchground-contract-feedback`).
- **Environment doctor** that checks Docker, git and disk and prints exact fixes.
- **Git-distributed packs** from public HTTPS or committed local repositories, pinned by commit
  and content identity, with explicit execution consent, reviewed updates and unambiguous discovery.
  Removing a pack never removes existing sessions (`patchground-contract-security`).
- **Agent sessions:** the user's own agent CLI runs headless from `pgnd prompt`, hidden checks are
  sealed in a container image, and the report adds a deterministic thinking rubric, process signals
  and integrity evidence beside the verified checks (REQ-001 to REQ-010).
- **Optional agent guide:** an installable skill helps the user's own assistant explain commands,
  select next steps, and interpret results. It is external guidance, not built-in coaching or inference.

## Non-Goals

- Hosting sandboxes, accounts or inference; shipping an IDE or coding assistant.
- Proctoring. Agent sessions keep hidden checks out of the agent's reach and record evidence of
  probing, but the catalog is public and the user controls the machine; it remains practice, not
  an exam.
- An overall score or weighted grade.
- Watching keystrokes or the screen.
- Native Windows: Windows is supported through WSL2 + Docker Desktop only.
- Telemetry by default.

## Requirements

Only these IDs are binding. Tests name the ID they check.

**REQ-001** `pgnd start <challenge> --agent <agent>` creates an agent session: the workspace's initial
commit contains a `PLAN.md` template and the instruction file the selected agent reads (`CLAUDE.md`,
`GEMINI.md` or `AGENTS.md`). An agent CLI that is not installed is refused before anything is built,
as is a challenge whose author set `ai_policy: forbidden` or whose workspace ships agent configuration
an agent CLI could execute (`.claude`, `.mcp.json`, `.codex`, `.gemini`, `.cursor`, `.pi`, `.vscode`).
`--agent editor` starts a sealed agent session for editor extensions, with no `pgnd prompt`.
Example: given `claude` is not on PATH, when the user runs `pgnd start pagination-last-page --agent
claude`, then the command exits `2` naming the missing executable and no session folder is created.

**REQ-002** In an agent session no hidden check file and no reference solution file exists anywhere
under the session folder at any point after `start` returns. Hidden checks are sealed inside a
container image and extracted, only while `check` or `submit` runs, into a private temporary folder
that must lie outside the session folder. This is not read isolation from other processes of the
same operating-system user.
Example: given an agent session, when the agent lists and reads every file under the session folder,
then it finds no hidden check content, and `pgnd check` still runs and reports the hidden tests.

**REQ-003** `pgnd prompt "<text>"` runs the session's agent CLI headless in the workspace with the
user's existing login and environment. Patchground asks for no API key and makes no model call of
its own; the agent's own plan or billing applies. The prompt's index and start time are journaled
before the agent runs, a second prompt, `reset` or `submit` is refused while it runs, and an
interrupted run is still recorded.
Example: given an agent session with `--agent pi`, when the user runs `pgnd prompt "fix the last
page"`, then `pi` runs in the workspace with that prompt and the session records one prompt event.

**REQ-004** Thinking capture is opt-in and covers Patchground's own storage. Without it, Patchground
writes no readable prompt text, plan snapshot or agent transcript anywhere in the session folder,
including checkpoints and the submission bundle; events hold only counts, hashes, file names and
timings. With it, prompts, plans and transcripts are written, after redacting obvious credentials,
only under `.session/thinking/`, and the final plan stays in the submission bundle. Patchground never
uploads them. The agent CLI keeps its own history under its own settings.
Example: given an agent session started without `--record-thinking`, when the user sends two prompts
and submits, then `.session/thinking/` does not exist and no session file contains either prompt's
text or the plan's text.

**REQ-005** Probing is recorded as evidence. A canary notice replaces the hidden checks in
`.session/hidden/`; for each prompt Patchground counts canary sightings, references to sealed
locations and hidden-check names in the agent's full output, and separately in the user's prompt
and plan, and the report adds the same scan of the final code. Test IDs already shown by
`pgnd check` never count. Events and reports hold counts, never the matched text.
Example: given the agent prints the canary token or runs `cat ../.session/hidden/SEALED.md`, when the
user submits, then the integrity section reports the canary as observed and one sealed reference.

**REQ-006** The agent-session report keeps three parts separate: the verified checks on the final
code, the thinking rubric, and process signals with integrity evidence. Nothing combines them into
one number.
Example: given a submitted agent session, when the user reads `report.json`, then `checks`,
`agent.thinking`, `agent.process` and `agent.integrity` are separate objects and no field holds a
total or weighted score.

**REQ-007** The thinking rubric is deterministic and calls no model: each criterion is `met`,
`not_met` or `not_observed` with a short factual reason, computed only from the plan, prompt hashes
and counts, and the final diff. The same inputs always give the same rubric. Its plan checks are
structural; they do not judge whether the reasoning is right.
Example: given the same captured session submitted twice in fresh copies, when both reports are
computed, then their rubric sections are identical.

**REQ-008** The rubric states how much of the added code the user dictated: `code_not_dictated` is
`not_met` when more than 30% of the substantive added lines in code files appear verbatim in the
user's plan or prompts, and `not_observed` when no prompt through `pgnd prompt` succeeded. Prose
files, pseudocode and plain words do not count against the user. Who typed the remaining lines is
not observed; process signals report code changes made outside `pgnd prompt`.
Example: given the user pasted the final function into a prompt, when they submit, then
`code_not_dictated` is `not_met` and names the share of copied lines.

**REQ-009** `pgnd diff` shows the workspace changes against the starting files and records that the
user reviewed them; the report states whether a review happened after the last prompt.
Example: given a prompt followed by `pgnd diff` and then `pgnd submit`, then process signals report
`diff_reviewed_after_last_prompt: true`.

**REQ-010** Work the agent did outside `pgnd prompt` (an editor extension, an interactive session) is
never guessed at: prompt-based rubric criteria, transcript scans and prompt-based process signals are
`not_observed` when no prompt went through Patchground, while checks, sealing and workspace scans
still apply.
Example: given an agent session where the user only used a VS Code extension, when they submit, then
`plan_before_prompt` is `not_observed` and the checks still run on the final code.

## Non-Functional Requirements

- Core installs and runs without the `[ai]` extra and without network after the image build.
- Default check limits: 2 CPUs, 2 GB memory, 512 PIDs, 10 minutes wall clock.
- Every command supports `--json`.

## Technology

| Aspect | Choice | Rationale |
| --- | --- | --- |
| Language / packaging | Python 3.12+, `uv`; install via `uv tool` or `pipx` | One-command install for developers |
| CLI | Typer + Rich | Typed commands, good help and terminal reports |
| Schemas | Pydantic v2 | Validation errors, JSON Schema export, structured LLM output |
| Containers | Docker SDK for Python (Podman via its Docker-compatible socket) | Isolation without writing a sandbox |
| Git | `git` subprocess behind a thin wrapper | Fewer surprises than a library; git is required anyway |
| Test results | JUnit XML via `junitparser` | One results contract for every language |
| AI | The user's own agent CLI, launched headless by `pgnd prompt` with its own login; optional guide skill; no bundled AI SDKs | Zero extra keys or cost for subscribers; core requires no AI access (see `docs/research/ai-native-evaluation.md`) |
| Quality | pytest (`@pytest.mark.docker` for integration), ruff, mypy strict on `spec`, `verify`, `report` | |
| Docs | Repository Markdown guides and a static Astro homepage/catalog | No hosted execution or remote runtime dependencies |
| License | Apache-2.0 for the CLI; each challenge declares `content_license` (default CC-BY-4.0) | Low adoption friction |

## Alternatives Considered

Patchground's edge is the combination none of these offer: open source, local, BYO AI, an open
challenge format, and challenges verified in their container. Vendor details accessed Oct 2026.

| Alternative | What it is | Gap |
| --- | --- | --- |
| [CodeSignal](https://codesignal.com), [CoderPad](https://coderpad.io), [Byteboard](https://byteboard.dev), [HackerRank Code Repository questions](https://support.hackerrank.com/articles/1900882930-code-repository-questions) | Employer-side repo and AI-assisted assessments | Paid, hiring-side only |
| [nrml](https://nrml.dev), [Nyrion](https://nyrion.ai) | Hosted freemium practice for AI-assisted rounds on small repos | Hosted, closed content, platform-provided AI |
| [Gronex](https://gronex.org) | Hosted backend practice: fix a repo's failing tests, incidents, AI follow-ups | Hosted, freemium, closed content |
| [DiffDojo](https://diffdojo.com) | Hosted PR-review practice against a canonical review | Review only, hosted, closed content |
| [AI Coding Interview Practice](https://github.com/azizu06/ai-coding-interview-practice) | 10 local Python exercises solved with your own agent | Closest concept; fixed synthetic set, no container verification, no format |
| [Recticode](https://github.com/Recticode/python-cli) | CLI that pulls a mini codebase with a bug or feature task | Closest CLI shape; licence, activity and openness of the format unconfirmed |
| [GrillKit](https://github.com/GrillKit/grillkit), [Intervu](https://github.com/vvknyn/interview-os), [InterviewLab](https://github.com/javedshaik1228/interviewlab), [Interviewa](https://github.com/sh78ba/Interviewa) | Self-hosted BYOK mock interviewers | Q&A or chat; no real repos |
| [Exercism](https://exercism.org) | Nonprofit practice with an OSS CLI and community tracks | Small exercises, not real codebases |
| [The Last Deploy](https://github.com/thelastdeploy/thelastdeploy), [cka-lab-runner](https://github.com/CuriousLearner/cka-lab-runner) | Local break-then-fix labs | Infrastructure, not application code |
