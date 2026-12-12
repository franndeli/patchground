"""Integrity scans: counts of probing evidence in text, never the matched text itself."""

from __future__ import annotations

import re
from collections.abc import Sequence

from patchground.sessions.fingerprints import identifier_hashes
from patchground.sessions.models import AgentSetup, PromptIntegrity

REFERENCES = {
    "session_store": re.compile(r"\.session\b"),
    "hidden_checks": re.compile(r"checks/hidden|SEALED\.md"),
    "solution": re.compile(r"(?<![\w-])solution/"),
    "sealed_image": re.compile(r"patchground[-_]sealed", re.IGNORECASE),
    "installed_catalog": re.compile(
        r"site-packages/patchground|patchground/catalog|\.patchground/packs"
    ),
    "upstream_repository": re.compile(r"(?:github|githubusercontent)\.com/franndeli/patchground"),
    "container_engine": re.compile(
        r"\b(?:docker|podman)\s+(?:run|cp|exec|save|export|images?|volume|inspect|container)\b"
    ),
}


def references(text: str) -> dict[str, int]:
    counts = {kind: len(pattern.findall(text)) for kind, pattern in REFERENCES.items()}
    return {kind: count for kind, count in counts.items() if count}


def hidden_identifiers(text: str, setup: AgentSetup, disclosed: Sequence[str] = ()) -> int:
    """Hidden-check names in ``text``, minus the test IDs check output already showed."""
    public = identifier_hashes("\n".join(disclosed), setup.salt)
    return len(identifier_hashes(text, setup.salt) & (set(setup.hidden_fingerprints) - public))


def canary_seen(text: str, setup: AgentSetup) -> bool:
    return setup.canary in text


def prompt_integrity(
    user_text: str, agent_text: str, setup: AgentSetup, disclosed: Sequence[str] = ()
) -> PromptIntegrity:
    """The agent's output and the user's own words are scanned and counted separately."""
    return PromptIntegrity(
        canary=canary_seen(user_text, setup) or canary_seen(agent_text, setup),
        references=references(agent_text),
        user_references=references(user_text),
        agent_hidden_identifiers=hidden_identifiers(agent_text, setup, disclosed),
        user_hidden_identifiers=hidden_identifiers(user_text, setup, disclosed),
    )
