"""Salted hashes that recognise hidden-check names and copied lines without storing them."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable

_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]{7,}")
_QUOTED = re.compile(r"[\"'`]([^\"'`\n]{8,160})[\"'`]")
_TEST_NAMES = re.compile(
    r"(?:\bdef\s+(test_\w+)|\bclass\s+(Test\w+)|\b(?:it|test|describe)\s*\(\s*[\"'`]([^\"'`\n]{8,160})[\"'`])"
)
MIN_LINE_LENGTH = 16
MAX_LINE_HASHES = 4000


def _digest(*parts: str) -> str:
    return hashlib.sha256("\0".join(parts).encode("utf-8")).hexdigest()[:24]


def _phrase(text: str) -> str:
    return " ".join(text.lower().split())


def _tokens(text: str) -> set[str]:
    return set(_IDENTIFIER.findall(text)) | {_phrase(match) for match in _QUOTED.findall(text)}


def identifier_hashes(text: str, salt: str) -> set[str]:
    return {_digest(salt, token) for token in _tokens(text)}


def hidden_fingerprints(
    hidden: Iterable[tuple[str, str]], public_texts: Iterable[str], salt: str
) -> tuple[str, ...]:
    """Hash the test names and file stems that only hidden checks contain.

    ``hidden`` yields ``(relative path, text)`` pairs. Names that also appear in the ticket or
    the starting workspace are public and never count as evidence.
    """
    public: set[str] = set()
    for text in public_texts:
        public |= _tokens(text)
    names: set[str] = set()
    for path, text in hidden:
        stem = path.rsplit("/", 1)[-1].split(".", 1)[0]
        if _IDENTIFIER.fullmatch(stem):
            names.add(stem)
        for match in _TEST_NAMES.finditer(text):
            python_function, python_class, phrase = match.groups()
            names.add(python_function or python_class or _phrase(phrase))
    return tuple(sorted(_digest(salt, name) for name in names - public))


def substantive_lines(text: str) -> list[str]:
    lines = (" ".join(line.split()) for line in text.splitlines())
    return [
        line for line in lines if len(line) >= MIN_LINE_LENGTH and any(c.isalnum() for c in line)
    ]


def line_hashes(text: str) -> tuple[str, ...]:
    return tuple(sorted({_digest(line) for line in substantive_lines(text)}))[:MAX_LINE_HASHES]


def line_hash(line: str) -> str:
    return _digest(" ".join(line.split()))
