class CMetaError(Exception):
    """Base exception for CMeta package."""


class CMetaParseError(CMetaError):
    """Raised on invalid CMeta text."""


class CMetaFormatError(CMetaError, ValueError):
    """Raised when a model holds something CMeta text cannot express (e.g. a type with
    unbalanced angle brackets), so writing it would produce text that reads back differently."""
