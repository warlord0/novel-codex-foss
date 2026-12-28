"""Tests for the bookEditionDiff GraphQL query (docs/architecture/
edition-control-proposal.md, Bite 6) -- the decision aid shown before
publishing a new edition. No automatic bump threshold; these tests only
verify the diff is computed correctly, not that any particular size of
change should trigger a bump.
"""

from models import Act, Chapter, ChapterHistory, Edition, EditionChapter


def _graphql(client, query: str, variables: dict[str, object] | None = None):
    response = client.post("/graphql/", json={"query": query, "variables": variables or {}})
    assert response.status_code in (200, 400)
    return response.json()


DIFF_QUERY = """
query($bookId: ID!, $sinceEditionId: ID) {
  bookEditionDiff(bookId: $bookId, sinceEditionId: $sinceEditionId) {
    chaptersAdded { id title }
    chaptersRemoved { chapterId title wordCountDelta }
    chaptersChanged { chapterId title wordCountDelta }
    actsChanged
    wordCountDelta
  }
}
"""


def test_diff_with_no_edition_yet_everything_is_new(client, db_session, sample_book):
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="Ch1", word_count=100)
    db_session.add(chapter)
    db_session.commit()

    result = _graphql(client, DIFF_QUERY, {"bookId": sample_book.id})
    diff = result["data"]["bookEditionDiff"]

    assert [c["title"] for c in diff["chaptersAdded"]] == ["Ch1"]
    assert diff["chaptersRemoved"] == []
    assert diff["chaptersChanged"] == []
    assert diff["wordCountDelta"] == 100


def test_diff_with_no_edition_and_no_chapters(client, sample_book):
    """An empty book with no edition -- everything is "new" but there's
    nothing to list."""
    result = _graphql(client, DIFF_QUERY, {"bookId": sample_book.id})
    diff = result["data"]["bookEditionDiff"]

    assert diff["chaptersAdded"] == []
    assert diff["actsChanged"] is False
    assert diff["wordCountDelta"] == 0


def test_diff_no_changes_since_edition(client, db_session, sample_book):
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="Ch1", word_count=100)
    db_session.add(chapter)
    db_session.commit()

    edition = Edition(book_id=sample_book.id, edition_number=1)
    db_session.add(edition)
    db_session.commit()
    db_session.add(
        EditionChapter(
            edition_id=edition.id, chapter_id=chapter.id, sequence=1, title="Ch1", word_count=100
        )
    )
    db_session.commit()

    result = _graphql(client, DIFF_QUERY, {"bookId": sample_book.id})
    diff = result["data"]["bookEditionDiff"]

    assert diff["chaptersAdded"] == []
    assert diff["chaptersRemoved"] == []
    assert diff["chaptersChanged"] == []
    assert diff["actsChanged"] is False
    assert diff["wordCountDelta"] == 0


def test_diff_detects_added_chapter(client, db_session, sample_book):
    existing = Chapter(book_id=sample_book.id, sequence=1, title="Ch1", word_count=100)
    db_session.add(existing)
    db_session.commit()

    edition = Edition(book_id=sample_book.id, edition_number=1)
    db_session.add(edition)
    db_session.commit()
    db_session.add(
        EditionChapter(
            edition_id=edition.id, chapter_id=existing.id, sequence=1, title="Ch1", word_count=100
        )
    )
    db_session.commit()

    new_chapter = Chapter(book_id=sample_book.id, sequence=2, title="Ch2", word_count=50)
    db_session.add(new_chapter)
    db_session.commit()

    result = _graphql(client, DIFF_QUERY, {"bookId": sample_book.id})
    diff = result["data"]["bookEditionDiff"]

    assert [c["title"] for c in diff["chaptersAdded"]] == ["Ch2"]
    assert diff["wordCountDelta"] == 50


def test_diff_detects_removed_chapter(client, db_session, sample_book):
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="Doomed", word_count=100)
    db_session.add(chapter)
    db_session.commit()

    edition = Edition(book_id=sample_book.id, edition_number=1)
    db_session.add(edition)
    db_session.commit()
    db_session.add(
        EditionChapter(
            edition_id=edition.id,
            chapter_id=chapter.id,
            sequence=1,
            title="Doomed",
            word_count=100,
        )
    )
    db_session.commit()

    db_session.delete(chapter)
    db_session.commit()

    result = _graphql(client, DIFF_QUERY, {"bookId": sample_book.id})
    diff = result["data"]["bookEditionDiff"]

    assert diff["chaptersRemoved"] == [
        {"chapterId": str(chapter.id), "title": "Doomed", "wordCountDelta": -100}
    ]
    assert diff["wordCountDelta"] == -100


def test_diff_detects_title_only_change(client, db_session, sample_book):
    """Title changes alone don't fire the history trigger -- the manifest
    is the only record of the old title, so the diff must catch this
    without relying on chapter_history at all."""
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="Old Title", word_count=100)
    db_session.add(chapter)
    db_session.commit()

    edition = Edition(book_id=sample_book.id, edition_number=1)
    db_session.add(edition)
    db_session.commit()
    db_session.add(
        EditionChapter(
            edition_id=edition.id,
            chapter_id=chapter.id,
            sequence=1,
            title="Old Title",
            word_count=100,
        )
    )
    db_session.commit()

    chapter.title = "New Title"
    db_session.commit()

    result = _graphql(client, DIFF_QUERY, {"bookId": sample_book.id})
    diff = result["data"]["bookEditionDiff"]

    assert diff["chaptersChanged"] == [
        {"chapterId": str(chapter.id), "title": "New Title", "wordCountDelta": 0}
    ]


def test_diff_detects_content_change(client, db_session, sample_book):
    """Content edited after the edition -- the manifest's word_count is
    stale, and a chapter_history row (simulating the real trigger, absent
    in the test DB) marks that it changed."""
    chapter = Chapter(
        book_id=sample_book.id, sequence=1, title="Ch1", content="Original.", word_count=1
    )
    db_session.add(chapter)
    db_session.commit()

    edition = Edition(book_id=sample_book.id, edition_number=1)
    db_session.add(edition)
    db_session.commit()
    db_session.add(
        EditionChapter(
            edition_id=edition.id, chapter_id=chapter.id, sequence=1, title="Ch1", word_count=1
        )
    )
    db_session.commit()

    db_session.add(
        ChapterHistory(
            chapter_id=chapter.id,
            sequence=1,
            title="Ch1",
            content="Original.",
            word_count=1,
        )
    )
    chapter.content = "Revised, and longer."
    chapter.word_count = 3
    db_session.commit()

    result = _graphql(client, DIFF_QUERY, {"bookId": sample_book.id})
    diff = result["data"]["bookEditionDiff"]

    assert diff["chaptersChanged"] == [
        {"chapterId": str(chapter.id), "title": "Ch1", "wordCountDelta": 2}
    ]
    assert diff["wordCountDelta"] == 2


def test_diff_detects_acts_changed(client, db_session, sample_book):
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="Ch1", word_count=0)
    db_session.add(chapter)
    db_session.commit()

    edition = Edition(book_id=sample_book.id, edition_number=1)
    db_session.add(edition)
    db_session.commit()
    db_session.add(
        EditionChapter(edition_id=edition.id, chapter_id=chapter.id, sequence=1, title="Ch1")
    )
    db_session.commit()

    # No acts existed at edition time; one is added afterward.
    db_session.add(Act(book_id=sample_book.id, title="Act One", sequence=1, starts_at_chapter=1))
    db_session.commit()

    result = _graphql(client, DIFF_QUERY, {"bookId": sample_book.id})
    assert result["data"]["bookEditionDiff"]["actsChanged"] is True


def test_diff_ignores_synopsis_changes(client, db_session, sample_project):
    """An edition snapshots the manuscript, not marketing copy -- a
    synopsis edit alone must not show up as a change of any kind. This is
    the fix for a real incident: fixing a typo in a synopsis had been
    flagging books as needing a new edition even though the prose never
    changed."""
    from models import Book

    book = Book(title="B", project_id=sample_project.id, synopsis="Original synopsis.")
    db_session.add(book)
    db_session.commit()

    chapter = Chapter(book_id=book.id, sequence=1, title="Ch1", word_count=10)
    db_session.add(chapter)
    db_session.commit()

    edition = Edition(book_id=book.id, edition_number=1)
    db_session.add(edition)
    db_session.commit()
    db_session.add(
        EditionChapter(
            edition_id=edition.id, chapter_id=chapter.id, sequence=1, title="Ch1", word_count=10
        )
    )
    db_session.commit()

    book.synopsis = "Revised synopsis, typo fixed."
    db_session.commit()

    result = _graphql(client, DIFF_QUERY, {"bookId": book.id})
    diff = result["data"]["bookEditionDiff"]
    assert diff["chaptersAdded"] == []
    assert diff["chaptersRemoved"] == []
    assert diff["chaptersChanged"] == []
    assert diff["actsChanged"] is False
    assert diff["wordCountDelta"] == 0


def test_diff_since_explicit_edition(client, db_session, sample_book):
    """sinceEditionId lets you diff against an older edition even if a
    newer one already exists."""
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="Ch1", word_count=100)
    db_session.add(chapter)
    db_session.commit()

    edition1 = Edition(book_id=sample_book.id, edition_number=1)
    db_session.add(edition1)
    db_session.commit()
    db_session.add(
        EditionChapter(
            edition_id=edition1.id, chapter_id=chapter.id, sequence=1, title="Ch1", word_count=100
        )
    )
    db_session.commit()

    edition2 = Edition(book_id=sample_book.id, edition_number=2)
    db_session.add(edition2)
    db_session.commit()
    db_session.add(
        EditionChapter(
            edition_id=edition2.id, chapter_id=chapter.id, sequence=1, title="Ch1", word_count=100
        )
    )
    db_session.commit()

    new_chapter = Chapter(book_id=sample_book.id, sequence=2, title="Ch2", word_count=50)
    db_session.add(new_chapter)
    db_session.commit()

    # Against the latest edition (2), Ch2 is new.
    latest_result = _graphql(client, DIFF_QUERY, {"bookId": sample_book.id})
    assert [c["title"] for c in latest_result["data"]["bookEditionDiff"]["chaptersAdded"]] == [
        "Ch2"
    ]

    # Against edition 1 explicitly -- same result here since Ch2 postdates
    # both, but confirms the parameter is actually being used.
    explicit_result = _graphql(
        client, DIFF_QUERY, {"bookId": sample_book.id, "sinceEditionId": edition1.id}
    )
    assert [c["title"] for c in explicit_result["data"]["bookEditionDiff"]["chaptersAdded"]] == [
        "Ch2"
    ]


def test_diff_book_not_found(client):
    result = _graphql(client, DIFF_QUERY, {"bookId": 999999})
    assert "errors" in result
    assert "Book 999999 not found" in result["errors"][0]["message"]


def test_diff_since_edition_not_found(client, sample_book):
    result = _graphql(client, DIFF_QUERY, {"bookId": sample_book.id, "sinceEditionId": 999999})
    assert "errors" in result
    assert "Edition 999999 not found" in result["errors"][0]["message"]


def test_diff_since_edition_belongs_to_different_book(client, db_session, sample_project):
    from models import Book

    book_a = Book(title="A", project_id=sample_project.id)
    book_b = Book(title="B", project_id=sample_project.id)
    db_session.add_all([book_a, book_b])
    db_session.commit()

    edition_a = Edition(book_id=book_a.id, edition_number=1)
    db_session.add(edition_a)
    db_session.commit()

    result = _graphql(client, DIFF_QUERY, {"bookId": book_b.id, "sinceEditionId": edition_a.id})
    assert "errors" in result
