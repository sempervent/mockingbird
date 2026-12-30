"""Authorization and confirmation policy for household actions."""

from __future__ import annotations

from mockingbird.capabilities.models import (
    ActionDescriptor,
    ActionRequest,
    ConfirmationPolicy,
    RiskLevel,
)
from mockingbird.conversation.authorization import (
    reject_unauthorized_action,
    spoken_yes_is_insufficient,
)
from mockingbird.errors import AuthorizationError


class ActionPolicy:
    def __init__(
        self,
        *,
        require_operator_for_sensitive: bool = True,
        allow_voice_confirmation_for_routine: bool = True,
    ) -> None:
        self.require_operator_for_sensitive = require_operator_for_sensitive
        self.allow_voice_confirmation_for_routine = allow_voice_confirmation_for_routine

    def authorize(self, descriptor: ActionDescriptor, request: ActionRequest) -> str:
        reject_unauthorized_action(descriptor.identifier)
        reject_unauthorized_action(" ".join(str(value) for value in request.arguments.values()))
        if (
            descriptor.risk == RiskLevel.SENSITIVE
            or descriptor.confirmation == ConfirmationPolicy.OPERATOR
        ):
            if self.require_operator_for_sensitive and not request.operator_authenticated:
                raise AuthorizationError(
                    "sensitive actions require an authenticated operator session"
                )
            if request.confirmed and not request.operator_authenticated:
                raise AuthorizationError("spoken confirmation is not sufficient authorization")
            return "operator"
        if descriptor.confirmation == ConfirmationPolicy.VOICE:
            if not request.confirmed:
                raise AuthorizationError("confirmation required")
            return "voice"
        if (
            descriptor.risk == RiskLevel.ROUTINE
            and not request.confirmed
            and not self.allow_voice_confirmation_for_routine
        ):
            raise AuthorizationError("confirmation required")
        return "none"

    def spoken_yes_cannot_authorize(self, utterance: str, descriptor: ActionDescriptor) -> bool:
        if descriptor.risk != RiskLevel.SENSITIVE:
            return False
        return spoken_yes_is_insufficient(utterance)
