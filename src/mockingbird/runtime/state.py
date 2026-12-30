"""Explicit appliance state machine."""

from __future__ import annotations

from enum import StrEnum

from mockingbird.errors import MockingbirdError


class ApplianceState(StrEnum):
    STARTING = "STARTING"
    IDLE = "IDLE"
    LISTENING = "LISTENING"
    TRANSCRIBING = "TRANSCRIBING"
    THINKING = "THINKING"
    SPEAKING = "SPEAKING"
    INTERRUPTED = "INTERRUPTED"
    DEGRADED = "DEGRADED"
    MUTED = "MUTED"
    STOPPING = "STOPPING"


ALLOWED_TRANSITIONS: dict[ApplianceState, frozenset[ApplianceState]] = {
    ApplianceState.STARTING: frozenset(
        {ApplianceState.IDLE, ApplianceState.DEGRADED, ApplianceState.STOPPING}
    ),
    ApplianceState.IDLE: frozenset(
        {
            ApplianceState.LISTENING,
            ApplianceState.SPEAKING,
            ApplianceState.MUTED,
            ApplianceState.DEGRADED,
            ApplianceState.STOPPING,
        }
    ),
    ApplianceState.LISTENING: frozenset(
        {
            ApplianceState.TRANSCRIBING,
            ApplianceState.INTERRUPTED,
            ApplianceState.IDLE,
            ApplianceState.DEGRADED,
            ApplianceState.MUTED,
            ApplianceState.STOPPING,
        }
    ),
    ApplianceState.TRANSCRIBING: frozenset(
        {
            ApplianceState.THINKING,
            ApplianceState.SPEAKING,
            ApplianceState.DEGRADED,
            ApplianceState.IDLE,
            ApplianceState.STOPPING,
        }
    ),
    ApplianceState.THINKING: frozenset(
        {
            ApplianceState.SPEAKING,
            ApplianceState.DEGRADED,
            ApplianceState.IDLE,
            ApplianceState.INTERRUPTED,
            ApplianceState.STOPPING,
        }
    ),
    ApplianceState.SPEAKING: frozenset(
        {
            ApplianceState.IDLE,
            ApplianceState.INTERRUPTED,
            ApplianceState.DEGRADED,
            ApplianceState.STOPPING,
        }
    ),
    ApplianceState.INTERRUPTED: frozenset(
        {ApplianceState.IDLE, ApplianceState.LISTENING, ApplianceState.STOPPING}
    ),
    ApplianceState.DEGRADED: frozenset(
        {
            ApplianceState.IDLE,
            ApplianceState.LISTENING,
            ApplianceState.SPEAKING,
            ApplianceState.MUTED,
            ApplianceState.STOPPING,
        }
    ),
    ApplianceState.MUTED: frozenset(
        {ApplianceState.IDLE, ApplianceState.DEGRADED, ApplianceState.STOPPING}
    ),
    ApplianceState.STOPPING: frozenset(),
}


class IllegalTransition(MockingbirdError):
    """Raised when a state change is not allowed."""


class StateMachine:
    def __init__(self, initial: ApplianceState = ApplianceState.STARTING) -> None:
        self.state = initial
        self.history: list[ApplianceState] = [initial]

    def can_transition(self, target: ApplianceState) -> bool:
        return target in ALLOWED_TRANSITIONS[self.state]

    def transition(self, target: ApplianceState) -> ApplianceState:
        if target == self.state:
            return self.state
        if not self.can_transition(target):
            raise IllegalTransition(f"cannot transition from {self.state} to {target}")
        self.state = target
        self.history.append(target)
        return self.state
