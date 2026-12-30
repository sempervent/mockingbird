"""Treat language-model output as untrusted spoken text."""

from __future__ import annotations

import json
import re

THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
TOOL_BLOCK = re.compile(r"<tool_call>.*?</tool_call>", re.DOTALL | re.IGNORECASE)
FENCE = re.compile(r"```.*?```", re.DOTALL)
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def sanitize_spoken_text(raw: str) -> str:
    text = THINK_BLOCK.sub("", raw)
    text = TOOL_BLOCK.sub("", text)
    text = FENCE.sub("", text)
    text = CONTROL.sub("", text)
    stripped = text.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        try:
            payload = json.loads(stripped)
        except json.JSONDecodeError:
            payload = None
        if isinstance(payload, dict):
            keys = set(payload)
            if keys <= {"capability", "arguments"} and isinstance(payload.get("capability"), str):
                return stripped
            if "tool" in payload or "function" in payload or "arguments" in payload:
                return "I cannot carry out that request."
    lines = [line.strip() for line in stripped.splitlines() if line.strip()]
    spoken = " ".join(lines)
    spoken = re.sub(r"\s+", " ", spoken).strip()
    return spoken


def looks_like_tool_proposal(raw: str) -> bool:
    lowered = raw.lower()
    return any(
        marker in lowered
        for marker in ("tool_call", '"function":', "ansible-playbook", "rm -rf", "/bin/sh")
    )
