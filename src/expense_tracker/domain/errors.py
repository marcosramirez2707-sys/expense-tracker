"""Domain-specific exception hierarchy."""


class DomainError(Exception):
    """Base exception for expected domain, storage, and import failures."""


class ValidationError(DomainError):
    """Raised when user input or parsed data fails domain validation."""


class StorageError(DomainError):
    """Raised when persistence files are corrupted, unreadable, or unwritable."""


class ImportErrorData(DomainError):
    """Raised when CSV import data is malformed or contains invalid rows."""
