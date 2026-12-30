"""Error used by all text extractors."""


class UnreadableFileError(Exception):
    """The file was downloaded but no text could be taken from it."""
