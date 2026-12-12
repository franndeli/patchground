---
id: patchground-contract-security
type: architecture-design
status: draft
title: "Contract: security and privacy"
parent: patchground-architecture
---

# Security and privacy

**The guarantee, stated honestly:** Patchground never intentionally executes challenge commands on the
host. Official packs are reviewed; third-party packs are untrusted and need explicit consent before
their environments are built or run.

What it cannot control: the user opens the workspace in their own editor, where package scripts, dev
servers or an agent with shell access may run code. The docs say so plainly and recommend opening
untrusted challenges in a containerized dev environment.

## Trust levels

| Source | Trust | Before build/run |
| --- | --- | --- |
| Installed pack, including one named `patchground-core` | Unofficial until an owner-controlled official origin is established | Exact-version consent |
| A local challenge path the user authored | The user's own code | No prompt |
| Built-in catalog challenge (curated `examples/` shipped inside the installed CLI) | First-party, same origin and review as the CLI code that runs it | No prompt; never written to |
| Third-party pack | Untrusted, labelled "unofficial" | Show the Dockerfile, services and test command; require a yes per pack version |
| Generated challenge | Same as the source repo | Same as the source repo |
| Community pack in the public registry | Unofficial; *verified* means it passed `pgnd validate` in Patchground CI at one commit (`patchground-registry`) | CI crawler consents for itself in an isolated read-only job; users still get the per-version prompt on install |

Consent happens before the **build** phase, because building an untrusted Dockerfile is itself
sensitive. Container isolation defaults live in `patchground-contract-execution`.

## Supply chain

- Packs bind source, commit and captured content identity. Names never establish official trust.
  `pack update` reviews changes and complete recipes before activating a changed version; consent
  never silently carries to new content. Managed paths cannot bypass this gate. Installation and
  read-only inspection do not execute challenge commands; core start/validate enforce consent.
- Public HTTPS and committed local Git data are supported; credential-bearing URLs and private
  authentication are refused. Source Git configuration, hooks and filters never execute.
  Import and preview limits and integrity handling belong to `patchground-packs`.
- Images are recorded by digest in `verification.json`; a mismatch triggers re-validation.

## Privacy

- No telemetry by default. Any community stats are opt-in, anonymous and never include code.
- API keys are read from environment variables only; never written to config, logs or session files.
- Checkpoint history skips all applicable Git-ignored files and a sensitive-file list
  (`.env*`, `*.pem`, `*.key`, `id_*`). If applicable ignore rules cannot safely be established,
  capture is unavailable, not permission to retain potentially ignored files. Objects/internal
  refs live in private session-owned Git storage, never on the user's branches or index. This
  filtered history differs from immutable submission evidence, which includes ordinary ignored
  checked files to faithfully preserve verification input.
- Diagnostic commands receive only editable-workspace copies, never frozen hidden checks. Their
  sanitized output tail may be displayed explicitly, but command arguments/output are not written
  to session events. Raw verification logs remain private. Host environment secrets are not
  forwarded to containers.
- Classic sessions keep hidden tests on the user's disk; the CLI simply never prints them.

## Agent sessions

- `pgnd prompt` launches the user's own agent CLI as a host subprocess in the workspace, with the
  user's environment and login, exactly as if the user typed it. Patchground forwards none of its own
  secrets, makes no model call, asks for no key and stores no agent credentials. What the agent runs
  is the agent's business, as in an editor; the docs say so. Agent sessions refuse challenges whose
  workspace ships agent configuration a CLI would execute (`.claude`, `.mcp.json`, `.codex`,
  `.gemini`, `.cursor`, `.pi`, `.vscode`), and the instruction file tells the agent to run visible
  tests through `pgnd run`, inside the container. Named agent CLIs are resolved only from absolute
  PATH entries outside the sessions folder and revalidated before each launch.
- Hidden checks are sealed in a session-tagged container image built from the frozen challenge image;
  no container is started to seal or unseal. The session folder holds only a canary notice. Check
  and submit extract the checks into a private temporary folder for the run only.
- Sealing is not read isolation from the same operating-system user. What it cannot stop: a same-user agent that deliberately uses the container engine, reads the
  installed catalog or pack store, or fetches this public repository. The generated instruction file
  forbids it and the integrity scan reports canary sightings, references to those locations and
  hidden-check names. This is evidence for practice, not proctoring.
- Thinking capture is opt-in per session. Readable prompts, plan snapshots and transcripts are
  written with mode `0600` under `.session/thinking/` (mode `0700`) after redacting obvious
  credentials (also before anything is shown on screen); the pi adapter keeps agent text, tool calls
  and clipped tool results, never the system prompt or unparsed diagnostics. Without opt-in, events
  keep counts, hashes, file names and timings only, and `PLAN.md` is left out of checkpoints and the
  submission bundle. The agent CLI keeps its own history under its own settings. Nothing is uploaded
  by Patchground.

## Requirements for deferred AI features

The CLI makes no AI calls and stores no AI payloads in this release. These requirements constrain
any future coaching/generation design; they do not describe the external assistant used with the
guide skill. That assistant has its own permissions and data-sharing policy.

- Before the first built-in AI call in a session, show provider, model, estimated tokens and exactly which files
  will be sent, and require confirmation (`--yes` skips). Send the minimum context: ticket, diffs,
  selected files, test output — never the whole repository.
- Every AI call's full payload is saved in `.session/` for audit.
- Generating from a private repo warns that code goes to the configured provider and offers Ollama.
