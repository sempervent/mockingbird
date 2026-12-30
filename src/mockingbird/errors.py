"""Typed errors used across Mockingbird."""

from __future__ import annotations


class MockingbirdError(Exception):
    """Base error for recoverable appliance failures."""


class ConfigurationError(MockingbirdError):
    """Raised when configuration is missing or invalid."""


class ProviderError(MockingbirdError):
    """Raised when an inference or audio provider fails."""

    def __init__(self, message: str, *, provider: str, retryable: bool = False) -> None:
        super().__init__(message)
        self.provider = provider
        self.retryable = retryable


class ProviderUnavailableError(ProviderError):
    """Raised when a configured provider cannot be reached."""

    def __init__(self, message: str, *, provider: str) -> None:
        super().__init__(message, provider=provider, retryable=True)


class ProviderTimeoutError(ProviderError):
    """Raised when a provider exceeds its bounded timeout."""

    def __init__(self, message: str, *, provider: str) -> None:
        super().__init__(message, provider=provider, retryable=True)


class AudioError(MockingbirdError):
    """Raised when capture, conversion, or playback fails."""


class AudioFormatError(AudioError):
    """Raised when audio is malformed or not convertible."""


class AuthorizationError(MockingbirdError):
    """Raised when a requested action is not authorized."""


class CancellationError(MockingbirdError):
    """Raised when an operation is cancelled by the operator or runtime."""
