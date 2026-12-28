"""Tests for Book.hasUnreleasedChanges and the publishExportStatus query
(docs/architecture/edition-control-proposal.md, Bite 7) -- the "cheap"
change check and its batched form for the publish export preflight.

Not actually cheaper in the "avoid a query" sense -- it reuses Bite 6's
diff collectors directly, since a check that could silently miss a real
change (a synopsis-only edit, say) would defeat the point. See
_book_change_summary's docstring in resolvers.py.
"""

from models import Act, Book, Chapter, ChapterHistory, Edition, EditionChapter, Series


def _graphql(client, query: str, variables: dict[str, object] | None = None):
    response = client.post("/graphql/", json={"query": query, "variables": variables or {}})
    assert response.status_code in (200, 400)
    return response.json()


HAS_UNRELEASED_CHANGES_QUERY = """
query($id: ID!) {
  book(id: $id) { hasUnreleasedChanges }
}
"""

PUBLISH_STATUS_QUERY = """
query {
  publishExportStatus {
    bookId
    bookTitle
    seriesTitle
    latestEditionNumber
    hasUnreleasedChanges
    chaptersChangedCount
  }
}
"""


def test_has_unreleased_changes_true_with_no_edition(client, sample_book):
    result = _graphql(client, HAS_UNRELEASED_CHANGES_QUERY, {"id": sample_book.id})
    assert result["data"]["book"]["hasUnreleasedChanges"] is True


def test_has_unreleased_changes_false_when_clean(client, db_session, sample_book):
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="Ch1", word_count=10)
    db_session.add(chapter)
    db_session.commit()

    edition = Edition(book_id=sample_book.id, edition_number=1)
    db_session.add(edition)
    db_session.commit()
    db_session.add(
        EditionChapter(
            edition_id=edition.id, chapter_id=chapter.id, sequence=1, title="Ch1", word_count=10
        )
    )
    db_session.commit()

    result = _graphql(client, HAS_UNRELEASED_CHANGES_QUERY, {"id": sample_book.id})
    assert result["data"]["book"]["hasUnreleasedChanges"] is False


def test_has_unreleased_changes_true_after_chapter_added(client, db_session, sample_book):
    edition = Edition(book_id=sample_book.id, edition_number=1)
    db_session.add(edition)
    db_session.commit()

    db_session.add(Chapter(book_id=sample_book.id, sequence=1, title="New", word_count=0))
    db_session.commit()

    result = _graphql(client, HAS_UNRELEASED_CHANGES_QUERY, {"id": sample_book.id})
    assert result["data"]["book"]["hasUnreleasedChanges"] is True


def test_has_unreleased_changes_true_after_content_edit(client, db_session, sample_book):
    """A synopsis-only or content-only change must be caught -- this is
    exactly the case a naive updated_at-based cheap check could miss if it
    only looked at Chapter timestamps."""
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
            chapter_id=chapter.id, sequence=1, title="Ch1", content="Original.", word_count=1
        )
    )
    chapter.content = "Revised."
    db_session.commit()

    result = _graphql(client, HAS_UNRELEASED_CHANGES_QUERY, {"id": sample_book.id})
    assert result["data"]["book"]["hasUnreleasedChanges"] is True


def test_has_unreleased_changes_false_after_synopsis_only_edit(client, db_session, sample_project):
    """A synopsis fix alone must NOT flag the book as needing a new
    edition -- an edition snapshots the manuscript (chapters/acts), not
    marketing copy. Fixes a real incident: correcting a typo in a
    book's synopsis had been flagging it as needing a bump even though
    the prose never changed."""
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

    result = _graphql(client, HAS_UNRELEASED_CHANGES_QUERY, {"id": book.id})
    assert result["data"]["book"]["hasUnreleasedChanges"] is False


def _make_publish_eligible_book(db_session, sample_project, *, title: str) -> Book:
    series = Series(title=f"{title} Series", project_id=sample_project.id)
    db_session.add(series)
    db_session.commit()

    book = Book(
        title=title,
        project_id=sample_project.id,
        series_id=series.id,
        series_number=1,
        publish_to_web=True,
    )
    db_session.add(book)
    db_session.commit()
    return book


def test_publish_export_status_scoped_to_publishable_books(client, db_session, sample_project):
    """A book with publish_to_web=False, or with no series, must not
    appear -- matches export_for_publishing's own selection exactly."""
    eligible = _make_publish_eligible_book(db_session, sample_project, title="Eligible")

    not_published = Book(title="Not Published", project_id=sample_project.id, series_id=None)
    db_session.add(not_published)
    db_session.commit()

    result = _graphql(client, PUBLISH_STATUS_QUERY)
    titles = [s["bookTitle"] for s in result["data"]["publishExportStatus"]]
    assert titles == ["Eligible"]
    assert eligible.title in titles


def test_publish_export_status_no_edition_yet(client, db_session, sample_project):
    book = _make_publish_eligible_book(db_session, sample_project, title="Fresh Book")
    db_session.add(Chapter(book_id=book.id, sequence=1, title="Ch1", word_count=5))
    db_session.add(Chapter(book_id=book.id, sequence=2, title="Ch2", word_count=5))
    db_session.commit()

    result = _graphql(client, PUBLISH_STATUS_QUERY)
    status = result["data"]["publishExportStatus"][0]

    assert status["latestEditionNumber"] is None
    assert status["hasUnreleasedChanges"] is True
    assert status["chaptersChangedCount"] == 2


def test_publish_export_status_up_to_date(client, db_session, sample_project):
    book = _make_publish_eligible_book(db_session, sample_project, title="Clean Book")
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

    result = _graphql(client, PUBLISH_STATUS_QUERY)
    status = result["data"]["publishExportStatus"][0]

    assert status["latestEditionNumber"] == 1
    assert status["hasUnreleasedChanges"] is False
    assert status["chaptersChangedCount"] == 0


def test_publish_export_status_needs_bump(client, db_session, sample_project):
    book = _make_publish_eligible_book(db_session, sample_project, title="Changed Book")
    chapter = Chapter(book_id=book.id, sequence=1, title="Ch1", word_count=10)
    db_session.add(chapter)
    db_session.commit()

    edition = Edition(book_id=book.id, edition_number=3)
    db_session.add(edition)
    db_session.commit()
    db_session.add(
        EditionChapter(
            edition_id=edition.id, chapter_id=chapter.id, sequence=1, title="Ch1", word_count=10
        )
    )
    db_session.commit()

    # A chapter added after edition 3.
    db_session.add(Chapter(book_id=book.id, sequence=2, title="Ch2", word_count=20))
    db_session.commit()

    result = _graphql(client, PUBLISH_STATUS_QUERY)
    status = result["data"]["publishExportStatus"][0]

    assert status["latestEditionNumber"] == 3
    assert status["hasUnreleasedChanges"] is True
    assert status["chaptersChangedCount"] == 1


def test_publish_export_status_no_eligible_books(client):
    result = _graphql(client, PUBLISH_STATUS_QUERY)
    assert result["data"]["publishExportStatus"] == []


def test_publish_export_status_series_title_included(client, db_session, sample_project):
    book = _make_publish_eligible_book(db_session, sample_project, title="Book One")
    result = _graphql(client, PUBLISH_STATUS_QUERY)
    assert result["data"]["publishExportStatus"][0]["seriesTitle"] == "Book One Series"


def test_publish_export_status_ignores_acts_with_no_change(client, db_session, sample_project):
    """Sanity check that an unrelated, unchanged act doesn't spuriously
    flag a clean book as needing a bump."""
    book = _make_publish_eligible_book(db_session, sample_project, title="Acted Book")
    act = Act(book_id=book.id, title="Act One", sequence=1, starts_at_chapter=1)
    chapter = Chapter(book_id=book.id, sequence=1, title="Ch1", word_count=0)
    db_session.add_all([act, chapter])
    db_session.commit()

    edition = Edition(book_id=book.id, edition_number=1)
    db_session.add(edition)
    db_session.commit()
    from models import EditionAct

    db_session.add_all(
        [
            EditionChapter(edition_id=edition.id, chapter_id=chapter.id, sequence=1, title="Ch1"),
            EditionAct(
                edition_id=edition.id,
                sequence=1,
                title="Act One",
                description=None,
                starts_at_chapter=1,
            ),
        ]
    )
    db_session.commit()

    result = _graphql(client, PUBLISH_STATUS_QUERY)
    assert result["data"]["publishExportStatus"][0]["hasUnreleasedChanges"] is False


def test_publish_export_dir_is_the_configured_folder(client, monkeypatch):
    monkeypatch.setenv("PUBLISH_DIR", "/output/books")

    result = _graphql(client, "{ publishExportDir }")

    assert result["data"]["publishExportDir"] == "/output/books"  # nosec
