import { REPO } from "./catalog.mjs";

export const INSTALL = `uv tool install git+${REPO}@feat/ai-native`;
export const START = "pgnd start config-precedence --agent claude";
export const AGENTS = "Claude Code, Codex CLI, Gemini CLI, Cursor CLI or pi";
export const DOCS = `${REPO}/blob/main/README.md`;
export const FIRST_SESSION = `${REPO}/blob/main/docs/first-session.md`;
export const RESEARCH = `${REPO}/blob/main/docs/research/ai-native-evaluation.md`;
export const LICENSE = `${REPO}/blob/main/LICENSE`;
