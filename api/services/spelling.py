"""American-to-British spelling detection and conversion for chapter/lore content.

The dictionary (resources/am_to_br_dict.txt, `american=british` per line) is
loaded once and compiled into a single case-insensitive alternation regex, so
a full chapter scan is one pass rather than one pass per dictionary entry.

If LANGUAGETOOL_URL is set, each dictionary hit is cross-checked against a
LanguageTool en-GB spelling pass (MORFOLOGIK_RULE_EN_GB) and only kept if
LanguageTool independently agrees it's wrong in context. This catches cases
the static dictionary can't: a word with a sense that's spelled the same in
both dialects (the dictionary is curated to avoid the known ones, but can't
cover every case), or a proper noun that happens to match a dictionary entry
(a character named "Gray"). LanguageTool only ever narrows the dictionary's
matches, never adds ones the dictionary didn't already flag, and any failure
to reach it (unset, unreachable, timeout) falls back to the dictionary alone.
"""

import logging
import os
import re
from functools import lru_cache
from pathlib import Path

import httpx

_DICT_PATH = Path(__file__).resolve().parent.parent / "resources" / "am_to_br_dict.txt"

LANGUAGETOOL_URL = os.getenv("LANGUAGETOOL_URL", "")
_LANGUAGETOOL_RULE = "MORFOLOGIK_RULE_EN_GB"
_LANGUAGETOOL_TIMEOUT = 5.0

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _load_dictionary() -> dict[str, str]:
    mapping: dict[str, str] = {}
    for line in _DICT_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or "=" not in line:
            continue
        american, british = line.split("=", 1)
        mapping[american.strip().lower()] = british.strip()
    return mapping


@lru_cache(maxsize=1)
def _pattern() -> re.Pattern[str]:
    words = sorted(_load_dictionary(), key=len, reverse=True)
    return re.compile(r"\b(" + "|".join(re.escape(w) for w in words) + r")\b", re.IGNORECASE)


def _match_case(replacement: str, matched: str) -> str:
    if matched.isupper():
        return replacement.upper()
    if matched[:1].isupper():
        return replacement[:1].upper() + replacement[1:]
    return replacement


def _languagetool_flagged_spans(content: str) -> set[tuple[int, int]] | None:
    """Spans LanguageTool independently flags as misspelled in en-GB.

    Returns None if LanguageTool isn't configured or the request fails,
    signalling callers to fall back to the dictionary alone.
    """
    if not LANGUAGETOOL_URL:
        return None
    try:
        response = httpx.post(
            f"{LANGUAGETOOL_URL}/v2/check",
            data={
                "text": content,
                "language": "en-GB",
                "enabledOnly": "true",
                "enabledRules": _LANGUAGETOOL_RULE,
            },
            timeout=_LANGUAGETOOL_TIMEOUT,
        )
        response.raise_for_status()
    except httpx.HTTPError:
        logger.warning(
            "LanguageTool request failed (base_url=%s); falling back to dictionary only",
            LANGUAGETOOL_URL,
        )
        return None
    matches = response.json().get("matches", [])
    return {(m["offset"], m["offset"] + m["length"]) for m in matches}


def _effective_matches(content: str) -> list[re.Match[str]]:
    matches = list(_pattern().finditer(content))
    if not matches:
        return matches

    flagged_spans = _languagetool_flagged_spans(content)
    if flagged_spans is None:
        return matches

    return [
        m
        for m in matches
        if any(start < m.end() and m.start() < end for start, end in flagged_spans)
    ]


def count_american_spellings(content: str) -> int:
    """Count words/phrases in content that have a British spelling in the dictionary."""
    if not content:
        return 0
    return len(_effective_matches(content))


def convert_to_british(content: str) -> str:
    """Replace American spellings with their British equivalents, preserving case."""
    if not content:
        return content
    matches = _effective_matches(content)
    if not matches:
        return content

    mapping = _load_dictionary()
    pieces: list[str] = []
    last_end = 0
    for m in matches:
        pieces.append(content[last_end : m.start()])
        matched = m.group(0)
        pieces.append(_match_case(mapping[matched.lower()], matched))
        last_end = m.end()
    pieces.append(content[last_end:])
    return "".join(pieces)
