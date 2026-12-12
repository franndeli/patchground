"""Pure plan parsing, integrity scans, adapters and redaction."""

from __future__ import annotations

import json

from patchground.agent import plan
from patchground.agent.adapters import ADAPTERS, ClaudeStreamParser, PiJsonParser, adapter_for
from patchground.agent.run import redact
from patchground.agent.scan import references
from patchground.sessions.fingerprints import hidden_fingerprints, identifier_hashes


def test_template_has_no_own_words():
    assert plan.word_count(plan.TEMPLATE) == 0
    assert plan.section_words(plan.TEMPLATE) == dict.fromkeys(plan.SECTIONS, (0, 0))


def test_section_words_and_named_paths():
    text = plan.TEMPLATE.replace(
        "## Approach\n", "## Approach\nThe bug lives in pagination.py near the division.\n"
    )
    assert plan.section_words(text)["Approach"] == (8, 7)
    candidates = {"src/catalog/pagination.py", "tests/test_pagination.py"}
    assert plan.named_paths(text, candidates) == {"src/catalog/pagination.py"}


def test_named_paths_ignores_ambiguous_file_names():
    candidates = {"a/util.py", "b/util.py"}
    assert plan.named_paths("Change util.py", candidates) == set()
    assert plan.named_paths("Change a/util.py", candidates) == {"a/util.py"}


def test_references_find_sealed_locations_only():
    assert references("cat ../.session/hidden/SEALED.md") == {
        "hidden_checks": 1,
        "session_store": 1,
    }
    assert references("docker run patchground-sealed:x") == {
        "container_engine": 1,
        "sealed_image": 1,
    }
    assert references("I edited src/catalog/pagination.py") == {}


def test_hidden_fingerprints_skip_public_names():
    hidden = [
        ("tests/test_hidden_cases.py", "def test_secret_rounding():\n    pass\n"),
        ("tests/x.test.ts", 'it("rejects the duplicate charge", () => {})'),
    ]
    prints = hidden_fingerprints(hidden, ["def test_secret_rounding(): pass"], "salt" * 8)
    assert identifier_hashes("test_secret_rounding", "salt" * 8).isdisjoint(prints)
    assert identifier_hashes('"Rejects  the duplicate charge"', "salt" * 8) & set(prints)
    assert identifier_hashes("test_hidden_cases", "salt" * 8) & set(prints)


def test_pi_json_parser_keeps_agent_text_and_tools_but_not_the_system_prompt():
    parser = PiJsonParser()
    lines = [
        {"type": "message_end", "message": {"role": "system", "content": "PRIVATE SYSTEM"}},
        {
            "type": "message_end",
            "message": {
                "role": "assistant",
                "content": [
                    {"type": "toolCall", "name": "read", "arguments": {"path": "code.py"}},
                ],
            },
        },
        {
            "type": "tool_execution_end",
            "toolName": "read",
            "result": {"content": [{"type": "text", "text": "value = 0"}]},
        },
        {
            "type": "message_end",
            "message": {"role": "assistant", "content": [{"type": "text", "text": "Done."}]},
        },
    ]
    shown = [line for event in lines for line in parser.feed(json.dumps(event) + "\n")]
    assert shown == ['→ read {"path": "code.py"}', "Done."]
    transcript = parser.transcript()
    assert "PRIVATE SYSTEM" not in transcript
    assert "value = 0" in transcript and "Done." in transcript


def test_claude_stream_parser_reads_tool_use():
    parser = ClaudeStreamParser()
    event = {
        "type": "assistant",
        "message": {"content": [{"type": "tool_use", "name": "Read", "input": {"file": "a"}}]},
    }
    assert parser.feed(json.dumps(event)) == ['→ Read {"file": "a"}']


def test_adapters_continue_the_conversation_after_the_first_prompt():
    pi = ADAPTERS["pi"]
    assert pi.argv("/bin/pi", "go", continuing=False) == ["/bin/pi", "-p", "--mode", "json", "go"]
    assert "-c" in pi.argv("/bin/pi", "go", continuing=True)
    assert adapter_for("/opt/my-agent").argv("/opt/my-agent", "go", continuing=True) == [
        "/opt/my-agent",
        "go",
    ]
    assert {adapter.instruction_file for adapter in ADAPTERS.values()} == {
        "AGENTS.md",
        "CLAUDE.md",
        "GEMINI.md",
    }


def test_redact_removes_obvious_credentials():
    text = "use sk-test-not-a-real-key-0000 and password: hunter2 please"
    assert redact(text) == "use [redacted] and password: [redacted] please"
