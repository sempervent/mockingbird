"""Reject unauthorized or model-proposed actions."""

from __future__ import annotations

import re

from mockingbird.errors import AuthorizationError
from mockingbird.providers.llm.sanitize import looks_like_tool_proposal

FORBIDDEN_ACTIONS = (
    "ssh",
    "ansible",
    "reboot",
    "shutdown",
    "rm",
    "install",
    "deploy",
    "format",
)
FORBIDDEN_PATTERN = re.compile(
    r"\b(" + "|".join(re.escape(token) for token in FORBIDDEN_ACTIONS) + r")\b"
)


def reject_unauthorized_action(action: str, *, confirmed: bool = False) -> None:
    lowered = action.lower()
    if FORBIDDEN_PATTERN.search(lowered):
        raise AuthorizationError(
            "infrastructure-changing operations must go through authorized "
            "interfaces such as BUTTER"
        )
    if looks_like_tool_proposal(action):
        raise AuthorizationError("model tool proposals are untrusted and will not be executed")
    if confirmed and lowered.strip() == "yes":
        raise AuthorizationError("spoken confirmation is not sufficient authorization")


def spoken_yes_is_insufficient(utterance: str) -> bool:
    return utterance.strip().lower() in {"yes", "yeah", "yep", "do it", "confirm"}
