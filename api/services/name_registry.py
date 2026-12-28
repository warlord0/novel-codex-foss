"""Name matching for the character name registry.

Shared between `scripts/scan_character_names.py` (the offline spaCy scan
that populates candidates) and `routes/name_registry.py` (the live
availability check), so the classification logic can't drift between the
two call sites.
"""

import re
from typing import NamedTuple

from models import Character, CharacterNameCandidate

# Mirrors frontend/src/utils/characterHelpers.ts's title list, plus a few
# military/political ranks common in this series, so "General Kwon" and
# "Kwon" are recognised as the same underlying name for matching purposes.
TITLES = {
    "dr",
    "mr",
    "mrs",
    "ms",
    "miss",
    "sir",
    "lord",
    "lady",
    "colonel",
    "captain",
    "major",
    "general",
    "professor",
    "prof",
    "rev",
    "father",
    "sister",
    "brother",
    "president",
    "prime",
    "minister",
    "admiral",
    "sergeant",
    "lieutenant",
    "commander",
    "chief",
    "agent",
    "detective",
}
STOPWORDS = {"the", "a", "an", "of"}


def ordered_tokens(name: str) -> list[str]:
    """Lowercase word tokens with titles/stopwords stripped, order preserved."""
    words = re.split(r"[\s,]+", name.strip().lower())
    return [w for w in words if w and w not in TITLES and w not in STOPWORDS]


def surname_and_forename_tokens(known_name: str) -> tuple[set[str], set[str]]:
    """Best-effort split of a Character.name into (surname, forename) token
    sets. The DB convention is "Surname, Forename"; for the handful of
    records without a comma, assume the same surname-first order.
    """
    if "," in known_name:
        surname_part, _, forename_part = known_name.partition(",")
        return set(ordered_tokens(surname_part)), set(ordered_tokens(forename_part))
    toks = ordered_tokens(known_name)
    if not toks:
        return set(), set()
    return {toks[0]}, set(toks[1:])


class ClassificationResult(NamedTuple):
    status: str  # known / same-forename / new
    matched_name: str | None
    matched_character_id: int | None


def classify_name(candidate_name: str, known_characters: list[Character]) -> ClassificationResult:
    """Classify a candidate name against registered Characters: surname
    match = probably the same person ("known"); forename-only overlap =
    worth a look ("same-forename"); otherwise "new".

    Deliberately checks only the curated `characters` table, not other
    scanned candidates — token-overlap matching against a large, mostly
    unverified candidate pool explodes combinatorially (verified: it
    collapsed a 416-name scan to "0 new, 355 same-forename" by matching
    almost everything to something else via a shared stray token, and a
    rescan risks a candidate matching its own prior row). See
    find_seen_candidate for the precise, non-fuzzy check against
    candidates.
    """
    cand_toks = ordered_tokens(candidate_name)
    cand_token_set = set(cand_toks)
    cand_surname = cand_toks[-1] if cand_toks else None

    known_tokens = [(*surname_and_forename_tokens(c.name), c.name, c.id) for c in known_characters]

    for ksurname, _kforename, kname, kid in known_tokens:
        if cand_surname and cand_surname in ksurname:
            return ClassificationResult("known", kname, kid)

    for ksurname, kforename, kname, kid in known_tokens:
        if cand_token_set & (ksurname | kforename):
            return ClassificationResult("same-forename", kname, kid)

    return ClassificationResult("new", None, None)


def find_seen_candidate(
    candidate_name: str, known_candidates: list[CharacterNameCandidate]
) -> CharacterNameCandidate | None:
    """Exact (case-insensitive) match against previously scanned, non-ignored
    candidates -- a genuinely different name already in use elsewhere in the
    series, distinct from a fresh name that's never come up. Exact match
    only, not token overlap, to stay precise against a large candidate pool
    (see classify_name's docstring) and to avoid a candidate matching its
    own prior row on rescan.
    """
    key = candidate_name.strip().lower()
    for candidate in known_candidates:
        if not candidate.ignored and candidate.name.strip().lower() == key:
            return candidate
    return None
