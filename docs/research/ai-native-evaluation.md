# AI-native practice: who evaluates, and how the agent stays away from the checks

Research date: 2026-12-12. Status: design input for agent sessions (`patchground-goal` REQ-001 to
REQ-010). Vendor behaviour changes quickly; each claim below names the page it comes from.

## The question

The owner's shift: the learner no longer writes the code. They write a plan or pseudocode, direct
their **own** AI agent, and the agent builds the solution. Patchground still runs hidden checks, now
on the agent's code, and must also evaluate how the learner thinks. Two decisions follow:

1. How Patchground talks to the learner's AI with the least hassle for someone who already pays a
   subscription.
2. Who scores "how they think", and how the agent is kept from reading hidden checks or the solution.

## What the agent tools offer today

| Tool | Headless entry point | Paid through | Read-isolation features |
| --- | --- | --- | --- |
| Claude Code | `claude -p` / `--print`, optional `--output-format stream-json` [S1][S2] | Pro/Max/Ultra plan login; subscriptions do not issue an API key [S3][S4] | `Read(...)` deny rules for its file tools; opt-in Bash sandbox; `PreToolUse` hooks can log or deny tool calls [S5][S6][S7] |
| Codex CLI | `codex exec` [S8] | ChatGPT plan sign-in is the default; API key is the metered alternative [S9][S10] | Sandbox modes restrict writes and network; reads are broad by default [S11][S12] |
| Gemini CLI | `gemini -p`, `--output-format json` [S13][S14] | Google account login | Optional container/seatbelt sandbox |
| Cursor CLI | `cursor-agent -p`, `--output-format json` [S15] | Cursor plan | Client-side rules |
| pi (on the build server) | `pi -p --mode json`; `-c` continues the workspace's last conversation | Whatever providers the user configured | None built in |

`AGENTS.md`-style instruction files are a widely read convention, not a protocol, and discovery
differs per client [S16]. MCP adds tools and data to a client but does not replace instructions [S16][S17].

## Option 1: who talks to the model

| Option | Extra key | Extra cost | Hassle for a subscriber | Verdict |
| --- | --- | --- | --- | --- |
| **A. Patchground launches the learner's own agent CLI headless in the workspace, using its existing login** | None | No Patchground fee; the agent's configured plan or billing applies | Pass `--agent claude` once | **Chosen** |
| B. Patchground generates instructions/MCP config and the learner drives the agent in their IDE | None | None | Lowest for IDE users, but Patchground sees no prompts | Supported as the fallback ("outside pgnd"), with fewer observed signals |
| C. Patchground calls a model API with the learner's key | An API key | Metered tokens on top of the subscription | Subscriptions do not include API keys [S3][S4] | Rejected |
| D. A Patchground MCP server inside the agent | None | None | Per-client MCP setup | Deferred: more setup, and the agent itself then decides when Patchground observes anything |

Option A is the only one that gives Patchground the prompt, the plan at that moment and the agent's
transcript without asking for a key: every listed agent has a documented headless mode that reuses
its own login [S1][S8][S13][S15]. Option B stays available because editor extensions cannot be
launched by a CLI; the report then marks prompt-based signals as not observed instead of guessing.

## Option 2: who scores "how they think"

| Option | Deterministic | Gaming resistance | Cost | Verdict |
| --- | --- | --- | --- | --- |
| LLM judge run by Patchground | No | Judges are vulnerable to prompt injection and universal adversarial phrases, worst for absolute scoring [S18][S19][S20] | Key or subscription use | Rejected |
| The learner's own agent grades the learner | No | The graded party controls the grader | None | Rejected as a score; allowed later as optional coaching |
| **Fixed rubric computed by Patchground from captured artefacts, cross-checked against facts** | Yes | Criteria compare the plan with the real diff and the hidden checks, not with keywords | None | **Chosen** |

The rubric is narrow on purpose. It cannot judge whether a hypothesis was insightful; it can establish
that a plan existed before the first prompt, that it named the files the change really touched, that
the learner directed rather than typed the code, and that their words did not leak hidden checks.
Each criterion is met, not met or not observed, with its evidence. The trade-off: some good thinking
goes unrecognised, but nothing in the report is an opinion that a prompt could talk into a higher mark.

## Option 3: keeping the agent away from hidden checks

A same-user agent can read anything the learner can, and the catalog is public on GitHub, so perfect
hiding on the learner's machine is impossible. Candidates:

| Mechanism | Covers | Rejected or chosen |
| --- | --- | --- |
| Agent-native deny rules (Claude `Read(...)` deny, hooks) [S5][S7] | One vendor each | Complement only; not portable |
| Linux namespaces (bubblewrap/unshare) hiding paths from the agent process | CLI agents on Linux | Not portable to macOS; needs unprivileged user namespaces, which hardened hosts block (this server's policy blocked it) |
| Running the agent inside a container | CLI agents | Logins (macOS keychain), tools and editors break; high hassle |
| **Seal hidden checks inside a container image at start; extract them only into a private temporary folder while `check`/`submit` run** | Every agent, every OS, IDE extensions included | **Chosen** |
| **Detection: a canary notice where the checks used to be, sealed-path references and hidden-check identifiers in the agent's transcript, prompts and final code** | Agents launched by `pgnd prompt`; workspace scan for all | **Chosen** |

After sealing, the session folder holds no hidden check or solution (this is not read isolation from
the same operating-system user); reading them needs the
container engine or the installed catalog/pack sources, both deliberate steps outside the workspace
that the detection layer looks for. The report states which protections applied and what was seen;
it remains evidence for practice, not proctoring.

## Sources

- [S1] Claude Code headless docs, https://code.claude.com/docs/en/headless (stream-json discussion: https://github.com/anthropics/claude-code/issues/77632)
- [S2] Programmatic Claude Code usage, https://docs.rs/mango-agent-claude/latest/mango_agent_claude/
- [S3] Use Claude Code with your Pro, Max or Ultra plan, https://support.claude.com/en/articles/11145838-use-claude-code-with-your-pro-max-or-ultra-plan
- [S4] Subscription accounts do not create an API key, https://github.com/anthropics/claude-code/issues/4076
- [S5] Claude Code permissions (`Read` deny rules), https://code.claude.com/docs/en/permissions
- [S6] Claude Code Bash sandboxing, https://code.claude.com/docs/en/sandboxing and https://code.claude.com/docs/en/sandbox-reference
- [S7] Claude Code hooks (`PreToolUse`), https://code.claude.com/docs/en/hooks
- [S8] Codex non-interactive mode, https://learn.chatgpt.com/docs/non-interactive-mode
- [S9] Using Codex with your ChatGPT plan, https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan
- [S10] Codex ChatGPT login vs API key, https://www.inventivehq.com/blog/codex-cli-chatgpt-login-vs-api-key
- [S11] Codex sandbox and approvals, https://github.com/openai/codex/blob/13c42a077c88a0d04ae7680a9891d2daf4558577/docs/sandbox.md
- [S12] Codex read-only mode reads the whole filesystem, https://github.com/openai/codex/issues/4410
- [S13] Gemini CLI headless automation, https://github.com/google-gemini/gemini-cli/blob/c7237f0c795cde3f7b1efdb69dd6d16890266fff/docs/cli/tutorials/automation.md
- [S14] Gemini CLI headless guide, https://github.com/google-gemini/gemini-cli/pull/8564
- [S15] Cursor Agent CLI, https://prod.cursor.com/blog/cli
- [S16] AGENTS.md at the ODI standards hub, https://theodi.org/standards-hub/data-standards/agentsmd/
- [S17] MCP server concepts, https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/docs/2026-07-28/learn/server-concepts.mdx
- [S18] Raina et al., Is LLM-as-a-Judge Robust?, EMNLP 2024, https://aclanthology.org/2024.emnlp-main.427/
- [S19] Maloyan, Adversarial attacks on LLM-as-a-judge systems, https://arxiv.org/html/2504.18333v1
- [S20] Maloyan et al., LLM-as-a-judge prompt injection, https://injoit.org/index.php/j1/article/view/2261
