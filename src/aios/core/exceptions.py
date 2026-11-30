"""Domain exceptions for AIOS."""


class AIOSError(Exception):
    """Base exception for all AIOS errors."""


class WorkspaceNotInitializedError(AIOSError):
    """Raised when an operation requires an initialized AIOS workspace."""


class ProtocolValidationError(AIOSError):
    """Raised when a protocol payload fails JSON parsing or schema validation."""


class UnsupportedProtocolVersionError(ProtocolValidationError):
    """Raised when protocol_version is missing or unsupported."""


class StateTransitionError(AIOSError):
    """Raised when an invalid state machine transition is attempted."""


class DecisionRejectedError(AIOSError):
    """Raised when a supervisor decision fails run/report/idempotency/criteria checks."""


class DuplicateMessageError(DecisionRejectedError):
    """Raised when a decision message_id has already been processed."""


class CompletionCriteriaNotMetError(DecisionRejectedError):
    """Raised when COMPLETE is requested before acceptance criteria and evidence are verified."""


class SecurityViolationError(AIOSError):
    """Raised when a security policy (path traversal, secret leak, dangerous command) is violated."""
