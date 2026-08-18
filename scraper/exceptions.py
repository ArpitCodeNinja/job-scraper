class IngestionError(Exception):
    """Base class for all pipeline failures."""


class BlockedError(IngestionError):
    """We were served a CAPTCHA, 403/429, or other explicit block signal."""


class EmptyResultError(IngestionError):
    """Request succeeded (200) but yielded zero parseable listings —
    usually means the markup changed under us, not that jobs ran out."""


class ParseError(IngestionError):
    """HTML structure didn't match any known selector set."""
