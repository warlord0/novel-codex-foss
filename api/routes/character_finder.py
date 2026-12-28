"""Character Finder - Intelligently find characters in chapter content."""

import re
from typing import Annotated, List, Optional

from database import get_db
from fastapi import APIRouter, Depends, HTTPException
from models import Book, Chapter, ChapterCharacter, Character
from pydantic import BaseModel
from sqlalchemy.orm import Session

router = APIRouter(
    prefix="/character-finder",
    tags=["Character Finder"],
    responses={404: {"description": "Not found"}},
)


class CharacterFinderConfig:
    """Configuration constants for character detection."""

    # Context window sizes (characters)
    DIALOGUE_CONTEXT_WINDOW = 30  # Characters to search for dialogue verbs
    ACTION_CONTEXT_WINDOW = 50  # Characters to search for action verbs
    CONTEXT_SIZE = 60  # Characters around match for context snippets

    # Scoring thresholds
    FEATURED_THRESHOLD = 1.0  # Minimum presence score to be "featured"
    DIALOGUE_BOOST = 1.5  # Multiplier for dialogue-attributed mentions

    # Output limits
    MAX_CONTEXT_SAMPLES = 5  # Maximum context snippets to return per character


class CharacterMatch(BaseModel):
    """Character match result."""

    character_id: int
    character_name: str
    mention_count: int
    contexts: List[str]  # Sample text snippets showing character mentions
    is_featured: bool  # True if character is physically present/acting in the scene
    presence_score: float  # Score indicating physical presence (dialogue attribution, actions)
    already_associated: bool


class CharacterFinderResponse(BaseModel):
    """Response from character finder."""

    chapter_id: int
    chapter_title: str
    matches: List[CharacterMatch]


ALL_TITLES = [
    "mr",
    "mrs",
    "ms",
    "miss",
    "dr",
    "prof",
    "professor",
    "instructor",
    "teacher",
    "coach",
    "major",
    "captain",
    "colonel",
    "general",
    "lieutenant",
    "sergeant",
    "sir",
    "lady",
    "lord",
    "duke",
    "duchess",
    "count",
    "countess",
    "father",
    "brother",
    "sister",
    "reverend",
    "rev",
]


def extract_name_parts(name: str) -> dict[str, list[str]]:
    """
    Extract name components from a full name.

    Returns dict with:
    - 'all_parts': all name parts
    - 'first_names': first/given names
    - 'last_names': last/family names (typically the last part)
    """
    # Handle "Last, First" format
    if "," in name:
        parts = [p.strip() for p in name.split(",")]
        if len(parts) == 2:
            last_name, first_name = parts
            name = f"{first_name} {last_name}"

    # Use re.findall to correctly split names, including those with periods.
    # [^\W_] (rather than [a-zA-Z0-9]) matches any Unicode letter/digit, not
    # just ASCII -- accented names like "Lucía" were previously split into
    # "luc"/"a" at the í, since it fell outside [a-zA-Z0-9.] and was treated
    # as a separator like a space or hyphen.
    parts = re.findall(r"(?:[^\W_]|\.)+", name.lower())
    filtered_parts = [p for p in parts if p not in ALL_TITLES]

    if not filtered_parts:
        return {"all_parts": [], "first_names": [], "last_names": []}

    # Assume last part is surname, rest are first/middle names
    return {
        "all_parts": filtered_parts,
        "first_names": filtered_parts[:-1] if len(filtered_parts) > 1 else [],
        "last_names": [filtered_parts[-1]] if filtered_parts else [],
    }


def _create_exact_name_pattern(name_lower: str) -> tuple[str, float]:
    """Create exact full name pattern with weight 1.0."""
    # Escape all parts of the name, but handle periods specifically
    parts = [re.escape(part) for part in name_lower.split()]
    pattern = r"\b" + r"\s*".join(parts) + r"\b"
    return (pattern, 1.0)


def _create_titled_name_patterns(name_lower: str) -> list[tuple[str, float]]:
    """Create patterns for name with title prefix, weight 0.8."""
    patterns = []
    for title in ALL_TITLES:
        pattern = (
            r"\b"
            + re.escape(title)
            + r"\s+"
            + r"\s+".join(re.escape(part) for part in name_lower.split())
            + r"\b"
        )
        patterns.append((pattern, 0.8))
    return patterns


def _create_reversed_name_pattern(all_parts: list[str]) -> Optional[tuple[str, float]]:
    """Create reversed name order pattern, weight 0.6."""
    if len(all_parts) <= 1:
        return None
    reversed_name_parts = [re.escape(part) for part in reversed(all_parts)]
    pattern = r"\b" + r"\s+".join(reversed_name_parts) + r"\b"
    return (pattern, 0.6)


def _create_lastname_title_patterns(last_names: list[str]) -> list[tuple[str, float]]:
    """Create patterns for last name with title, weight 0.4."""
    patterns = []
    for last_name in last_names:
        for title in ALL_TITLES:
            pattern = r"\b" + re.escape(title) + r"\s+" + re.escape(last_name) + r"\b"
            patterns.append((pattern, 0.4))
    return patterns


def _create_partial_name_patterns(
    first_names: list[str], last_names: list[str], all_parts: list[str]
) -> list[tuple[str, float]]:
    """Create patterns for partial names (first/last alone), weights 0.2-0.35."""
    patterns = []

    # Last name alone (weight 0.35) - only if multi-part name
    if last_names and len(all_parts) > 1:
        for last_name in last_names:
            patterns.append((r"\b" + re.escape(last_name) + r"\b", 0.35))

    # First name alone - only if multi-part name and long enough
    # Weight depends on whether name order is ambiguous
    if first_names and len(all_parts) > 1:
        for first_name in first_names:
            if len(first_name) > 3:
                # For two-part names, use higher weight (0.3) to handle ambiguous ordering
                # For longer names, use lower weight (0.2) as first name
                weight = 0.3 if len(all_parts) == 2 else 0.2
                patterns.append((r"\b" + re.escape(first_name) + r"\b", weight))

    return patterns


def _create_patterns_for_single_name(full_name: str) -> list[tuple[str, float]]:
    """Create all search patterns for a single name."""
    patterns = []
    parts_info = extract_name_parts(full_name)
    all_parts = parts_info["all_parts"]
    first_names = parts_info["first_names"]
    last_names = parts_info["last_names"]

    # If no parts remain after filtering titles, return empty
    if not all_parts:
        return patterns

    # Rebuild name from filtered parts (without titles)
    name_without_titles = " ".join(all_parts)

    # Pattern 1: Exact full name (without titles)
    patterns.append(_create_exact_name_pattern(name_without_titles))

    # Pattern 2: Full name with titles
    patterns.extend(_create_titled_name_patterns(name_without_titles))

    # Pattern 3: Reversed name order
    reversed_pattern = _create_reversed_name_pattern(all_parts)
    if reversed_pattern:
        patterns.append(reversed_pattern)

    # Pattern 4: Last name with titles
    if last_names:
        patterns.extend(_create_lastname_title_patterns(last_names))

    # Pattern 5 & 6: Partial names
    patterns.extend(_create_partial_name_patterns(first_names, last_names, all_parts))

    return patterns


def _deduplicate_patterns(patterns: list[tuple[str, float]]) -> list[tuple[str, float]]:
    """Remove duplicate patterns, keeping highest weight."""
    pattern_dict = {}
    for pattern, weight in patterns:
        if pattern not in pattern_dict or weight > pattern_dict[pattern]:
            pattern_dict[pattern] = weight
    return [(p, w) for p, w in pattern_dict.items()]


def build_search_patterns(name: str, aliases: Optional[str] = None) -> list[tuple[str, float]]:
    """
    Build search patterns with confidence weights.

    Returns list of (pattern, weight) tuples where:
    - weight 1.0 = full exact match
    - weight 0.8 = with title prefix
    - weight 0.6 = name part order variation
    - weight 0.4 = surname with title
    - weight 0.3 = surname alone (if 2+ parts)
    - weight 0.2 = first name alone (if 2+ parts)
    """
    patterns = []
    # Generate patterns for the main character name
    patterns.extend(_create_patterns_for_single_name(name))

    # Generate patterns for aliases
    if aliases:
        alias_list = re.split(r"[,;]\s*", aliases)
        for alias in alias_list:
            alias = alias.strip()
            if alias:
                # For aliases, create an exact match pattern.
                # If the alias contains periods, do not use word boundaries.
                if "." in alias:
                    patterns.append((re.escape(alias.lower()), 1.0))
                else:
                    patterns.append((r"\b" + re.escape(alias.lower()) + r"\b", 1.0))

    return _deduplicate_patterns(patterns)


def _positions_overlap(start: int, end: int, mention_positions: set[tuple[int, int]]) -> bool:
    """Check if a position range overlaps with any existing positions."""
    return any((start <= pos_end and end >= pos_start) for pos_start, pos_end in mention_positions)


def _parse_dialogue_regions(text: str) -> list[tuple[int, int]]:
    """
    Parse text to find quoted dialogue regions.

    Returns list of (start, end) tuples for quoted sections.
    Handles both single and double quotes.
    """
    dialogue_regions = []
    in_quote = False
    quote_start = 0
    quote_char = None

    i = 0
    while i < len(text):
        char = text[i]

        # Check for quote characters
        if char in ('"', '"', '"', "'", """, """):
            if not in_quote:
                # Starting a quote
                in_quote = True
                quote_start = i
                quote_char = char
            elif char == quote_char or (quote_char in ('"', '"', '"') and char in ('"', '"', '"')):
                # Ending a quote (same type or matching smart quote)
                in_quote = False
                dialogue_regions.append((quote_start, i + 1))
                quote_char = None

        i += 1

    return dialogue_regions


def _is_in_dialogue(position: int, dialogue_regions: list[tuple[int, int]]) -> bool:
    """Check if a position falls within any dialogue region."""
    return any(start <= position < end for start, end in dialogue_regions)


# Punctuation to strip from words
PUNCTUATION = ".,;:!?"

# Common dialogue attribution verbs
DIALOGUE_VERBS = {
    "said",
    "asked",
    "replied",
    "answered",
    "whispered",
    "shouted",
    "yelled",
    "muttered",
    "murmured",
    "exclaimed",
    "declared",
    "announced",
    "stated",
    "responded",
    "retorted",
    "continued",
    "added",
    "interrupted",
    "protested",
    "insisted",
    "suggested",
    "offered",
    "promised",
    "agreed",
    "disagreed",
    "called",
    "cried",
    "laughed",
    "sighed",
    "groaned",
    "gasped",
    "breathed",
    "hissed",
    "growled",
    "snapped",
    "barked",
    "stammered",
    "stuttered",
}

# Action verbs that indicate physical presence
ACTION_VERBS = {
    "walked",
    "ran",
    "stood",
    "sat",
    "moved",
    "stepped",
    "entered",
    "left",
    "grabbed",
    "took",
    "held",
    "touched",
    "pushed",
    "pulled",
    "opened",
    "closed",
    "looked",
    "saw",
    "watched",
    "stared",
    "glanced",
    "noticed",
    "observed",
    "turned",
    "faced",
    "approached",
    "reached",
    "leaned",
    "bent",
    "knelt",
    "rose",
    "fell",
    "jumped",
    "climbed",
    "descended",
    "arrived",
    "departed",
    "smiled",
    "frowned",
    "grinned",
    "laughed",
    "cried",
    "nodded",
    "shook",
    "ate",
    "drank",
    "swallowed",
    "tasted",
    "smelled",
    "heard",
    "listened",
    "threw",
    "caught",
    "dropped",
    "picked",
    "placed",
    "put",
    "set",
    "fought",
    "attacked",
    "defended",
    "blocked",
    "dodged",
    "struck",
    "hit",
}


def _check_dialogue_attribution(text: str, match_start: int, match_end: int) -> bool:
    """
    Check if a name match appears in a dialogue attribution context.

    Patterns like:
    - "text," Name said/asked/etc.
    - Name said/asked/etc., "text"
    """
    # Check for dialogue verb after the name
    after_match = (
        text[match_end : match_end + CharacterFinderConfig.DIALOGUE_CONTEXT_WINDOW].lower().strip()
    )
    # Look for dialogue verb as first/second word after name
    after_words = after_match.split()[:3]
    if any(word.rstrip(PUNCTUATION) in DIALOGUE_VERBS for word in after_words):
        return True

    # Check for dialogue verb before the name
    before_match = (
        text[max(0, match_start - CharacterFinderConfig.DIALOGUE_CONTEXT_WINDOW) : match_start]
        .lower()
        .strip()
    )
    before_words = before_match.split()[-3:]
    if any(word.rstrip(PUNCTUATION) in DIALOGUE_VERBS for word in before_words):
        return True

    return False


def _check_action_verb_nearby(text: str, match_start: int, match_end: int) -> bool:
    """
    Check if an action verb appears near the name match.
    This indicates the character is physically present and acting.
    """
    # Check within configured window before and after
    context = text[
        max(0, match_start - CharacterFinderConfig.ACTION_CONTEXT_WINDOW) : match_end
        + CharacterFinderConfig.ACTION_CONTEXT_WINDOW
    ].lower()
    words = context.split()

    return any(word.rstrip(PUNCTUATION) in ACTION_VERBS for word in words)


def _extract_context(
    text: str,
    start: int,
    end: int,
    context_size: int = CharacterFinderConfig.CONTEXT_SIZE,
) -> str:
    """Extract context around a match with sentence boundary detection."""
    context_start = max(0, start - context_size)
    context_end = min(len(text), end + context_size)

    # Get text before and after the match
    before_text = text[context_start:start]
    after_text = text[end:context_end]

    # Trim to sentence boundaries if possible
    if ". " in before_text:
        before_text = before_text[before_text.rfind(". ") + 2 :]
    if ". " in after_text:
        after_text = after_text[: after_text.find(". ") + 1]

    context = before_text + text[start:end] + after_text
    context = context.strip()

    # Add ellipsis if we truncated
    if context_start > 0:
        context = "..." + context
    if context_end < len(text):
        context = context + "..."

    return context


def _process_match(
    match: re.Match,
    weight: float,
    text: str,
    mention_positions: set[tuple[int, int]],
    contexts: List[str],
    dialogue_regions: list[tuple[int, int]],
    max_contexts: int = CharacterFinderConfig.MAX_CONTEXT_SAMPLES,
) -> tuple[bool, float, float]:
    """
    Process a single regex match with context-aware scoring.

    Returns:
        Tuple of (was_added, mention_weight, presence_weight)
        - mention_weight: Weight for simple mention count
        - presence_weight: Weight for physical presence/featured status
    """
    start = match.start()
    end = match.end()
    position = (start, end)

    # Skip if overlapping with existing match
    if _positions_overlap(start, end, mention_positions):
        return False, 0.0, 0.0

    mention_positions.add(position)

    # Extract context if we don't have too many yet
    if len(contexts) < max_contexts:
        context = _extract_context(text, start, end)
        if context not in contexts:  # Avoid duplicates
            contexts.append(context)

    # Determine context-based weighting
    mention_weight = weight
    presence_weight = 0.0

    # Check if in quoted dialogue (mentioned by others, not present)
    in_dialogue = _is_in_dialogue(start, dialogue_regions)

    if in_dialogue:
        # Name appears inside quotes - likely being talked about
        # Full mention weight, but no presence weight
        presence_weight = 0.0
    else:
        # Name in narrative/attribution
        has_dialogue_verb = _check_dialogue_attribution(text, start, end)
        has_action_verb = _check_action_verb_nearby(text, start, end)

        if has_dialogue_verb:
            # Strong indicator of presence (dialogue attribution)
            presence_weight = weight * CharacterFinderConfig.DIALOGUE_BOOST
        elif has_action_verb:
            # Medium indicator of presence (performing actions)
            presence_weight = weight * 1.0
        else:
            # Weak indicator - might be mentioned in passing
            presence_weight = weight * 0.3

    return True, mention_weight, presence_weight


def find_character_in_text(
    text: str, character_name: str, aliases: Optional[str] = None
) -> tuple[int, List[str], float]:
    """
    Find character mentions in text and return counts and context snippets.

    Intelligently matches:
    - Full names: "Grigory Ivanovich"
    - Reversed names: "Ivanovich Grigory"
    - With titles: "Major Ivanovich", "Mr Ivanovich"
    - Partial names: "Ivanovich" or "Grigory" (if part of multi-part name)

    Context-aware scoring distinguishes between:
    - Mentions inside dialogue (talked about, not present)
    - Dialogue attribution (e.g., "said Alice" - character is present)
    - Action verbs (e.g., "Alice walked" - character is present and acting)

    Returns:
        Tuple of (mention_count, contexts, presence_score)
        - mention_count: Total times character name appears
        - contexts: Sample text snippets
        - presence_score: Score indicating character is physically present/featured
    """
    if not text:
        return 0, [], 0.0

    patterns = build_search_patterns(character_name, aliases)
    contexts = []
    mention_positions = set()
    dialogue_regions = _parse_dialogue_regions(text)

    mention_weighted_count = 0.0
    presence_weighted_count = 0.0
    text_lower = text.lower()

    for pattern, weight in patterns:
        matches = list(re.finditer(pattern, text_lower))

        for match in matches:
            was_added, mention_weight, presence_weight = _process_match(
                match, weight, text, mention_positions, contexts, dialogue_regions
            )
            if was_added:
                mention_weighted_count += mention_weight
                presence_weighted_count += presence_weight

    # round() on a single weak-confidence match (e.g. a first-name-only
    # pattern at weight 0.3) rounds down to 0, which then fails the
    # `mention_count > 0` check callers use to decide whether the
    # character was found at all -- a real match, silently dropped.
    # mention_positions is the ground truth: if it's non-empty, at least
    # one match was found and mention_count must reflect that.
    mention_count = round(mention_weighted_count)
    if mention_positions and mention_count == 0:
        mention_count = 1
    return mention_count, contexts, presence_weighted_count


@router.get("/chapters/{chapter_id}", response_model=CharacterFinderResponse)
def find_characters_in_chapter(
    chapter_id: int,
    db: Annotated[Session, Depends(get_db)],
):
    """
    Find all characters from the book that appear in the chapter content.

    Intelligence:
    - Searches for character names and aliases
    - Uses word boundaries to avoid partial matches
    - Distinguishes between "featured" (physically present) and "mentioned" (talked about)
    - Detects dialogue attribution ("said Alice"), action verbs ("Alice walked")
    - Applies lower weight to names inside quotes (being talked about)
    - Returns context snippets showing where characters appear
    - Indicates which characters are already associated with the chapter
    """
    # Get the chapter
    chapter = db.query(Chapter).filter(Chapter.id == chapter_id).first()
    if not chapter:
        raise HTTPException(status_code=404, detail="Chapter not found")

    # Get the book
    book = db.query(Book).filter(Book.id == chapter.book_id).first()
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")

    # Get all characters for this book's project (excluding those marked to skip)
    characters = (
        db.query(Character)
        .filter(Character.project_id == book.project_id)
        .filter(Character.skip_in_character_finder == False)  # noqa
        .all()
    )

    # Get already associated characters
    existing_associations = (
        db.query(ChapterCharacter.character_id)
        .filter(ChapterCharacter.chapter_id == chapter_id)
        .all()
    )
    existing_character_ids = {assoc.character_id for assoc in existing_associations}

    # Find matches
    matches = []
    for character in characters:
        mention_count, contexts, presence_score = find_character_in_text(
            chapter.content, character.name, character.aliases
        )

        if mention_count > 0:
            # Consider "featured" if presence score meets threshold
            # This means character has dialogue attribution or performs actions
            # Not just mentioned in passing or in dialogue by others
            is_featured = presence_score >= CharacterFinderConfig.FEATURED_THRESHOLD

            matches.append(
                CharacterMatch(
                    character_id=character.id,
                    character_name=character.name,
                    mention_count=mention_count,
                    contexts=contexts,
                    is_featured=is_featured,
                    presence_score=presence_score,
                    already_associated=character.id in existing_character_ids,
                )
            )

    # Sort by presence score first (most present/featured), then mention count
    matches.sort(key=lambda m: (m.presence_score, m.mention_count), reverse=True)

    return CharacterFinderResponse(
        chapter_id=chapter.id, chapter_title=chapter.title, matches=matches
    )
