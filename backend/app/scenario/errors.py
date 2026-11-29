"""Errors raised while reading scenario files."""

from __future__ import annotations


class ScenarioParseError(ValueError):
    """A scenario file is malformed.

    The string form is ``<source>:<line>: <message>`` when the line is known,
    otherwise ``<source>: <message>``. Rule violations that span several
    parts of the file (e.g. "exactly one killer is required") have no line.
    """

    def __init__(
        self, message: str, *, source: str = "<string>", line: int | None = None
    ) -> None:
        self.message = message
        self.source = source
        self.line = line
        location = source if line is None else f"{source}:{line}"
        super().__init__(f"{location}: {message}")
