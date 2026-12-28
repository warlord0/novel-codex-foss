"""Tests for the REST chapter endpoints that stay REST after the GraphQL
migration: spelling-check and convert-spelling (see routes/chapters.py's
header comment for why they're kept). Create/read-all/update/delete,
word-count aggregation, and sequence reordering all moved to GraphQL --
see test_graphql_chapters.py.
"""

from models import Chapter


def _make_chapter(db_session, **fields) -> Chapter:
    chapter = Chapter(**fields)
    db_session.add(chapter)
    db_session.commit()
    db_session.refresh(chapter)
    return chapter


def test_check_chapter_spelling_retrospective(client, sample_book, db_session):
    """spelling-check counts American spellings on an existing chapter without content."""
    chapter = _make_chapter(
        db_session,
        book_id=sample_book.id,
        sequence=1,
        title="Chapter One",
        content="The color and armor were analyzed.",
        word_count=6,
    )

    response = client.get(f"/api/v1/chapters/{chapter.id}/spelling-check")

    assert response.status_code == 200
    data = response.json()
    assert data == {"chapter_id": chapter.id, "american_spellings_count": 3}


def test_check_chapter_spelling_not_found(client):
    response = client.get("/api/v1/chapters/999999/spelling-check")
    assert response.status_code == 404


def test_convert_chapter_spelling(client, sample_book, db_session):
    """convert-spelling replaces American spellings and the count drops to zero."""
    chapter = _make_chapter(
        db_session,
        book_id=sample_book.id,
        sequence=1,
        title="Chapter One",
        content="The color and armor were analyzed.",
        word_count=6,
    )

    response = client.post(f"/api/v1/chapters/{chapter.id}/convert-spelling")

    assert response.status_code == 200
    data = response.json()
    assert data["content"] == "The colour and armour were analysed."
    assert data["american_spellings_count"] == 0

    # The store_chapter_history trigger (raw SQL via Alembic) snapshots the
    # pre-conversion content, but the test DB is built from Base.metadata
    # rather than the migrations, so it isn't present here — see test_history.py.
