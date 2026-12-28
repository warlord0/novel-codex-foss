"""Scan all chapter prose for candidate character names and cross-reference
them against the existing `characters` table, to help build/maintain a
register of names already used across the series and catch accidental reuse
(e.g. the same surname given to two unrelated characters in different books).

Pure local NLP (spaCy's PERSON entity tagger) -- no LLM calls, no API tokens
spent scanning the novels. Cheap enough to re-run after every new book.

Results persist into the `character_name_candidates` table (upserted, not
replaced), so curated `ignored` flags survive rescans, and the registry is
queryable live via the API/MCP (`check_name_availability`,
`search_name_registry`) without needing a fresh scan first.

One-time setup inside the API container:
    pip install -r requirements-dev.txt
    python -m spacy download en_core_web_sm

Run inside the API container:
    python scripts/scan_character_names.py --project-id 1 > names.csv

Optional flags:
    --book-id ID          Scan only one book (for incrementally checking a
                           single new book against the whole project's roster).
    --min-occurrences N   Drop names mentioned fewer than N times (default 1).
    --ignore "A,B"        Mark existing registry entries as ignored (comma
                           separated, case-insensitive exact match) and exit
                           without scanning -- for dismissing noise (place
                           names, honorifics, org names) so it stops
                           resurfacing and stops counting as a taken name.
    --unignore "A,B"      Reverse of --ignore.

Output is CSV on stdout with columns: name, occurrences, status, matched_to,
first_seen. `status` is one of:
    known         -- the candidate's likely surname matches a known
                     Character's surname (Character.name is stored
                     "Surname, Forename"): probably the same person.
    same-forename -- shares a forename with a known Character but not the
                     surname: genuinely worth a look, since it means either
                     a false match (two unrelated people who happen to
                     share a first name -- fine) or the same person spelled
                     two different ways (worth merging).
    new           -- no overlap with any known Character at all.
This is a heuristic triage, not a verdict -- place names, organisations
(e.g. "SOKOL", "Black River"), and honorific-only mentions ("the General")
will show up as noise. Sort by occurrences descending (already done) and
mark noise `--ignore`d by hand: frequently-mentioned "new" names are the
most actionable (likely a real recurring character worth registering).
Ignored entries are excluded from this output but keep accumulating
occurrence counts in the background.
"""

import argparse
import csv
import re
import sys
from pathlib import Path

# Ensure the api/ directory is on sys.path so the app modules resolve
sys.path.insert(0, str(Path(__file__).parent.parent))

from database import SessionLocal  # noqa: E402
from models import Book, Chapter, Character, CharacterNameCandidate  # noqa: E402
from services.name_registry import classify_name  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402


def _apply_ignore_flag(project_id: int, names_csv: str, ignored: bool) -> None:
    """Set the ignored flag on existing registry entries by exact
    case-insensitive name match; report which names weren't found."""
    names = [n.strip() for n in names_csv.split(",") if n.strip()]
    db = SessionLocal()
    try:
        candidates = (
            db.query(CharacterNameCandidate)
            .filter(CharacterNameCandidate.project_id == project_id)
            .all()
        )
        by_lower = {c.name.lower(): c for c in candidates}
        for name in names:
            candidate = by_lower.get(name.lower())
            if candidate is None:
                print(f"Not found in registry, skipped: {name!r}", file=sys.stderr)
                continue
            candidate.ignored = ignored
            print(f"{'Ignored' if ignored else 'Unignored'}: {candidate.name!r}", file=sys.stderr)
        db.commit()
    finally:
        db.close()


def _scan_chapters(
    db: Session, project_id: int, book_id: int | None
) -> tuple[list[tuple[Chapter, str]], dict[str, int], dict[str, str], dict[str, str]]:
    """Run the spaCy PERSON-entity scan over the project's (or one book's)
    chapters. Returns the chapter list plus occurrence/display/first-seen
    maps keyed by lowercased candidate name."""
    try:
        import spacy
    except ImportError:
        print(
            "spaCy isn't installed. Run: pip install -r requirements-dev.txt "
            "&& python -m spacy download en_core_web_sm",
            file=sys.stderr,
        )
        sys.exit(1)

    try:
        nlp = spacy.load(
            "en_core_web_sm", disable=["tagger", "parser", "lemmatizer", "attribute_ruler"]
        )
    except OSError:
        print(
            "Model 'en_core_web_sm' not found. Run: python -m spacy download en_core_web_sm",
            file=sys.stderr,
        )
        sys.exit(1)

    query = (
        db.query(Chapter, Book.title)
        .join(Book, Chapter.book_id == Book.id)
        .filter(Book.project_id == project_id)
    )
    if book_id is not None:
        query = query.filter(Chapter.book_id == book_id)
    chapters = query.order_by(Book.series_number, Chapter.sequence).all()

    occurrences: dict[str, int] = {}
    display_name: dict[str, str] = {}
    first_seen: dict[str, str] = {}

    texts = (chapter.content or "" for chapter, _ in chapters)
    for (chapter, book_title), doc in zip(chapters, nlp.pipe(texts, batch_size=8), strict=False):
        for ent in doc.ents:
            if ent.label_ != "PERSON":
                continue
            name = re.sub(r"\s+", " ", ent.text.strip())
            name = re.sub(r"['’]s$", "", name)  # merge "X's" into "X"
            if len(name.split()) < 2 or len(name) < 4:
                continue  # single-word/very short spans are mostly noise
            key = name.lower()
            occurrences[key] = occurrences.get(key, 0) + 1
            if key not in first_seen:
                first_seen[key] = f"{book_title} / {chapter.title} (ch{chapter.sequence})"
                display_name[key] = name
            elif len(name) > len(display_name[key]):
                display_name[key] = name  # prefer the fuller-looking mention

    return chapters, occurrences, display_name, first_seen


def _upsert_candidates(
    db: Session,
    project_id: int,
    occurrences: dict[str, int],
    display_name: dict[str, str],
    first_seen: dict[str, str],
    min_occurrences: int,
) -> list[tuple[CharacterNameCandidate, str | None]]:
    """Insert new candidates / update occurrence+status on existing ones.
    `ignored` is never touched here -- it's author-curated and sticky.
    Returns (candidate, matched_name) pairs -- matched_name isn't persisted
    (only matched_character_id is), so it's carried alongside for display."""
    known_characters = db.query(Character).filter(Character.project_id == project_id).all()
    existing = (
        db.query(CharacterNameCandidate)
        .filter(CharacterNameCandidate.project_id == project_id)
        .all()
    )
    existing_by_lower = {c.name.lower(): c for c in existing}

    touched: list[tuple[CharacterNameCandidate, str | None]] = []
    for key, count in occurrences.items():
        if count < min_occurrences:
            continue
        name = display_name[key]
        result = classify_name(name, known_characters)

        candidate = existing_by_lower.get(key)
        if candidate is None:
            candidate = CharacterNameCandidate(
                project_id=project_id,
                name=name,
                occurrences=count,
                status=result.status,
                matched_character_id=result.matched_character_id,
                first_seen=first_seen[key],
                ignored=False,
            )
            db.add(candidate)
            existing_by_lower[key] = candidate
        else:
            candidate.occurrences = count
            candidate.status = result.status
            candidate.matched_character_id = result.matched_character_id
        touched.append((candidate, result.matched_name))

    db.commit()
    return touched


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--project-id", type=int, required=True)
    parser.add_argument("--book-id", type=int, default=None)
    parser.add_argument("--min-occurrences", type=int, default=1)
    parser.add_argument("--ignore", type=str, default=None, help="Comma-separated names to ignore")
    parser.add_argument(
        "--unignore", type=str, default=None, help="Comma-separated names to unignore"
    )
    args = parser.parse_args()

    if args.ignore:
        _apply_ignore_flag(args.project_id, args.ignore, ignored=True)
        return
    if args.unignore:
        _apply_ignore_flag(args.project_id, args.unignore, ignored=False)
        return

    db = SessionLocal()
    try:
        chapters, occurrences, display_name, first_seen = _scan_chapters(
            db, args.project_id, args.book_id
        )
        touched = _upsert_candidates(
            db, args.project_id, occurrences, display_name, first_seen, args.min_occurrences
        )
        # Build rows while the session is still open -- attributes expire on
        # commit (SessionLocal's default), so reading them after db.close()
        # would need a session that's no longer there.
        rows = [
            {
                "name": c.name,
                "occurrences": c.occurrences,
                "status": c.status,
                "matched_to": matched_name or "",
                "first_seen": c.first_seen or "",
            }
            for c, matched_name in touched
            if not c.ignored
        ]
        ignored_count = sum(1 for c, _ in touched if c.ignored)
        chapter_count = len(chapters)
    finally:
        db.close()

    rows.sort(key=lambda r: (-r["occurrences"], r["name"]))

    writer = csv.DictWriter(
        sys.stdout, fieldnames=["name", "occurrences", "status", "matched_to", "first_seen"]
    )
    writer.writeheader()
    writer.writerows(rows)

    new_count = sum(1 for r in rows if r["status"] == "new")
    forename_only_count = sum(1 for r in rows if r["status"] == "same-forename")
    print(
        f"# {len(rows)} unique candidates: {new_count} new, "
        f"{forename_only_count} same-forename-only (worth a look), "
        f"{len(rows) - new_count - forename_only_count} known, "
        f"{ignored_count} ignored (hidden) -- across {chapter_count} chapters",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
