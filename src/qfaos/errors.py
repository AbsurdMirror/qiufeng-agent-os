class QFAError(Exception):
    """Base exception for all QFAOS SDK errors."""
    pass


class QFAInvalidConfigError(QFAError, ValueError):
    """Raised when the provided configuration is invalid or missing required fields."""
    pass


class QFAUnsupportedChannelError(QFAError, NotImplementedError):
    """Raised when an unsupported channel type is used."""
    pass


class QFAUnsupportedModelError(QFAError, NotImplementedError):
    """Raised when an unsupported model type is used."""
    pass
