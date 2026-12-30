"""Bounded conversation history."""

from __future__ import annotations

from dataclasses import dataclass, field

from mockingbird.providers.types import ChatMessage


@dataclass
class ConversationSession:
    system_prompt: str
    max_turns: int = 8
    messages: list[ChatMessage] = field(default_factory=list)

    def history_for_model(self) -> list[ChatMessage]:
        bounded = self.messages[-(self.max_turns * 2) :]
        return [ChatMessage("system", self.system_prompt), *bounded]

    def add_user(self, text: str) -> None:
        self.messages.append(ChatMessage("user", text))
        self._trim()

    def add_assistant(self, text: str) -> None:
        self.messages.append(ChatMessage("assistant", text))
        self._trim()

    def _trim(self) -> None:
        limit = self.max_turns * 2
        if len(self.messages) > limit:
            self.messages = self.messages[-limit:]

    def clear(self) -> None:
        self.messages.clear()
