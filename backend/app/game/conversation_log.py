"""Per-session JSONL log of question/answer exchanges.

One file per session (``<log_dir>/<session_id>.jsonl``), one JSON object per
line. System prompts are never logged. A failed write must not stop the game,
but it must not be silent either: it is reported through ``logging``.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import re
from collections.abc import Callable, Sequence
from pathlib import Path

logger = logging.getLogger(__name__)

SESSION_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def validate_session_id(session_id: str) -> str:
    """The id becomes a file name, so only [A-Za-z0-9_-] is allowed."""
    if not SESSION_ID_PATTERN.fullmatch(session_id):
        raise ValueError(
            f"invalid session_id {session_id!r}: use 1-64 characters of "
            "letters, digits, '_' or '-'"
        )
    return session_id


def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


class ConversationLog:
    def __init__(
        self,
        log_dir: str | Path,
        session_id: str,
        *,
        clock: Callable[[], dt.datetime] = _utc_now,
    ) -> None:
        self.session_id = validate_session_id(session_id)
        self.path = Path(log_dir) / f"{session_id}.jsonl"
        self._clock = clock

    def write(
        self,
        *,
        character_id: str,
        matched_topics: Sequence[str],
        stress_level: int,
        question: str,
        answer: str,
    ) -> bool:
        """Append one exchange. Returns False (and logs a warning) on failure."""
        record = {
            "timestamp": self._clock().astimezone(dt.UTC).isoformat(),
            "session_id": self.session_id,
            "character_id": character_id,
            "matched_topics": list(matched_topics),
            "stress_level": stress_level,
            "question": question,
            "answer": answer,
        }
        line = json.dumps(record, ensure_ascii=False) + "\n"
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8", newline="\n") as file:
                file.write(line)
        except OSError as exc:
            logger.warning("could not write conversation log %s: %s", self.path, exc)
            return False
        return True
