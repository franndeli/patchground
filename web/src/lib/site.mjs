import { REPO } from "./catalog.mjs";

export const INSTALL = `uv tool install git+${REPO}@adfb8014bd059cb0418a6ce4cd34f3f4ac8810cc`;
export const START = "pgnd start config-precedence --agent claude";
export const AGENTS = "Claude Code, Codex CLI, Gemini CLI, Cursor CLI or pi";
export const DOCS = `${REPO}/blob/main/README.md`;
export const FIRST_SESSION = `${REPO}/blob/main/docs/first-session.md`;
export const RESEARCH = `${REPO}/blob/8c4364999ded876ca431e00c95571e33be3ad3d4/docs/research/ai-native-evaluation.md`;
export const LICENSE = `${REPO}/blob/main/LICENSE`;
