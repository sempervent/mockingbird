from __future__ import annotations

import pytest

from mockingbird.runtime.state import ApplianceState, IllegalTransition, StateMachine


def test_happy_path_transitions() -> None:
    machine = StateMachine()
    for state in (
        ApplianceState.IDLE,
        ApplianceState.LISTENING,
        ApplianceState.TRANSCRIBING,
        ApplianceState.THINKING,
        ApplianceState.SPEAKING,
        ApplianceState.IDLE,
    ):
        machine.transition(state)
    assert machine.state == ApplianceState.IDLE


def test_illegal_transition() -> None:
    machine = StateMachine()
    machine.transition(ApplianceState.IDLE)
    with pytest.raises(IllegalTransition):
        machine.transition(ApplianceState.THINKING)


def test_mute_and_recover() -> None:
    machine = StateMachine()
    machine.transition(ApplianceState.IDLE)
    machine.transition(ApplianceState.MUTED)
    machine.transition(ApplianceState.IDLE)
    machine.transition(ApplianceState.DEGRADED)
    machine.transition(ApplianceState.IDLE)
    assert machine.history[0] == ApplianceState.STARTING
