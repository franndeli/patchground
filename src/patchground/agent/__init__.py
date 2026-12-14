"""patchground.agent — see SPEC.md in this folder.

Agent sessions: the user's own agent CLI runs headless in the workspace; this module never calls a
model itself.
"""

from patchground.agent.adapters import ADAPTERS, EDITOR, Adapter, adapter_for
from patchground.agent.run import AgentUnavailable, prepare_start, review, send_prompt

__all__ = [
    "ADAPTERS",
    "EDITOR",
    "Adapter",
    "AgentUnavailable",
    "adapter_for",
    "prepare_start",
    "review",
    "send_prompt",
]
