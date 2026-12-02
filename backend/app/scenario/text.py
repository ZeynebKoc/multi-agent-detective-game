"""Text normalisation shared by the scenario parser, the models and matchers.

Kept in its own module so that both ``models`` and ``parser`` can use it
without a circular import.
"""

from __future__ import annotations

import re
import unicodedata

_FOLD_TABLE = str.maketrans(
    {
        "İ": "i", "I": "i", "ı": "i",
        "Ç": "c", "ç": "c", "Ğ": "g", "ğ": "g",
        "Ö": "o", "ö": "o", "Ş": "s", "ş": "s",
        "Ü": "u", "ü": "u",
        "Â": "a", "â": "a", "Î": "i", "î": "i", "Û": "u", "û": "u",
    }
)  # fmt: skip

_NON_WORD_RE = re.compile(r"[\W_]+")


def normalize_key(text: str) -> str:
    """Case- and diacritic-insensitive key for matching Turkish titles."""
    folded = unicodedata.normalize("NFC", text).translate(_FOLD_TABLE).lower()
    return " ".join(folded.split())


def normalize_phrase(text: str) -> str:
    """``normalize_key`` with punctuation turned into spaces.

    Used for topic keywords and player questions, so that "22:30", "22.30" and
    "22 30" or "Peterborough'da" and "peterborough da" compare equal.
    """
    return " ".join(_NON_WORD_RE.sub(" ", normalize_key(text)).split())


def phrase_length(text: str) -> int:
    """Characters of the normalised phrase, spaces not counted ("22:30" -> 4)."""
    return len(normalize_phrase(text).replace(" ", ""))
