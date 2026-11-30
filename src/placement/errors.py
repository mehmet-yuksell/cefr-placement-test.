"""Domain and application errors.

Every error the application layer raises on purpose derives from
:class:`PlacementDomainError`. Each class carries a stable machine-readable
``code`` (used as the RFC 7807 problem ``type`` slug by the HTTP adapter) and a
short human ``title``. The domain never imports a web framework: mapping a
class to an HTTP status is the adapter's job.
"""

from __future__ import annotations

from collections.abc import Mapping


class PlacementDomainError(Exception):
    """Base class of every deliberate domain/application failure."""

    code = "placement-error"
    title = "Placement error"

    def __init__(self, detail: str, *, extensions: Mapping[str, object] | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        self.extensions: dict[str, object] = dict(extensions or {})


class InvalidIdentityError(PlacementDomainError):
    """A malformed browser id or account id."""

    code = "invalid-identity"
    title = "The identity is not valid"


class AuthenticationError(PlacementDomainError):
    """Missing, malformed, expired or revoked credentials."""

    code = "authentication-failed"
    title = "Authentication failed"


class InvalidCredentialError(AuthenticationError):
    """A third-party sign-in credential (a Google ID token) that fails verification."""

    code = "invalid-credential"
    title = "The sign-in could not be verified"


class IdentityProviderUnavailableError(PlacementDomainError):
    """The sign-in provider's keys could not be fetched; the caller may start without signing in."""

    code = "identity-provider-unavailable"
    title = "The sign-in provider cannot be reached"


class PermissionDeniedError(PlacementDomainError):
    """Valid credentials that do not grant access to this resource."""

    code = "permission-denied"
    title = "Permission denied"


class NotFoundError(PlacementDomainError):
    code = "not-found"
    title = "Not found"


class SessionNotFoundError(NotFoundError):
    code = "session-not-found"
    title = "Test session not found"


class ItemNotFoundError(NotFoundError):
    code = "item-not-found"
    title = "Item not found"


class SessionExpiredError(PlacementDomainError):
    """The session was idle for longer than the configured time-to-live."""

    code = "session-expired"
    title = "The test session has expired"


class SessionClosedError(PlacementDomainError):
    """The session is no longer in progress (completed, abandoned or timed out)."""

    code = "session-closed"
    title = "The test session is closed"


class InvalidStageTransitionError(PlacementDomainError):
    """An answer for a position that is locked, not yet reached or mismatched."""

    code = "invalid-stage-transition"
    title = "This answer is not allowed at this point of the test"


class StageConfirmationRequiredError(InvalidStageTransitionError):
    """The answer would end a stage (locking its answers) without confirmation."""

    code = "stage-confirmation-required"
    title = "Finishing this part needs confirmation"


class InvalidAnswerError(PlacementDomainError):
    code = "invalid-answer"
    title = "The chosen option does not belong to this item"


class PlayLimitExceededError(InvalidAnswerError):
    """An answer reports more clip plays than allowed (or plays for an item without audio)."""

    code = "play-limit-exceeded"
    title = "The recording may be played at most twice"


class ConcurrencyConflictError(PlacementDomainError):
    """Another request changed the session first (optimistic-lock failure)."""

    code = "concurrent-modification"
    title = "The session was changed by another request"


class PreconditionFailedError(ConcurrencyConflictError):
    """The client's If-Match version does not match the stored version."""

    code = "precondition-failed"
    title = "The session version does not match"


class ResumableSessionExistsError(PlacementDomainError):
    """A new test was requested while an unfinished one exists for this user."""

    code = "resumable-session-exists"
    title = "An unfinished test exists for this user"


class SessionUnrecoverableError(PlacementDomainError):
    """Stored answers no longer match the item bank, so the test cannot be rebuilt."""

    code = "session-unrecoverable"
    title = "The unfinished test can no longer be restored"


class ShareNotFoundError(NotFoundError):
    """A share id that is forged, unknown or revoked (all look the same from outside)."""

    code = "share-not-found"
    title = "Shared result not found"


class NotShareableError(PlacementDomainError):
    """The result cannot be shared (no consent, or no completed result)."""

    code = "not-shareable"
    title = "This result cannot be shared"


class FeatureDisabledError(NotFoundError):
    """A feature that is switched off by configuration (reported as not found)."""

    code = "feature-disabled"
    title = "Not found"


class RateLimitedError(PlacementDomainError):
    code = "rate-limited"
    title = "Too many requests"
