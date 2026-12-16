class EvidenceError(Exception):
    """Raised when evidence collection fails, times out, or produces invalid data."""


class EvidenceTimeout(EvidenceError):
    """Raised when evidence collection exceeds its time budget."""
