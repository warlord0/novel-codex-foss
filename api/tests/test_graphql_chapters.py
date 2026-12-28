"""Tests for the Chapter GraphQL queries and mutations (Phase 9 --
see archive/graphql-poc-proposal.md "Phase 9: Chapter").

Mutation tests cover the two real side effects this phase exists to
verify: the book word-count cascade (update_book_word_count) and
sequence reordering (reorder_chapter_sequence), both reused directly
from routes/chapters.py. Reuses the same local `_graphql` helper
pattern as the other test_graphql_*.py files.
"""

from models import (
    Chapter,
    ChapterHistory,
    ChapterTemporalMarker,
    RelationType,
    TimelineEvent,
)


def _graphql(client, query: str, variables: dict[str, object] | None = None):
    response = client.post("/graphql/", json={"query": query, "variables": variables or {}})
    assert response.status_code in (200, 400)
    return response.json()


def test_chapters_list_ordered_by_sequence(client, db_session, sample_book):
    second = Chapter(book_id=sample_book.id, sequence=2, title="Chapter Two", word_count=0)
    first = Chapter(book_id=sample_book.id, sequence=1, title="Chapter One", word_count=0)
    db_session.add_all([second, first])
    db_session.commit()

    result = _graphql(
        client,
        "query($bookId: ID!) { chapters(bookId: $bookId) { id title sequence } }",
        {"bookId": sample_book.id},
    )
    assert "errors" not in result
    titles = [c["title"] for c in result["data"]["chapters"]]
    assert titles == ["Chapter One", "Chapter Two"]


def test_chapters_search_filter(client, db_session, sample_book):
    matching = Chapter(book_id=sample_book.id, sequence=1, title="Dragon's Roar", word_count=0)
    other = Chapter(book_id=sample_book.id, sequence=2, title="Ocean Tide", word_count=0)
    db_session.add_all([matching, other])
    db_session.commit()

    result = _graphql(
        client,
        'query($bookId: ID!) { chapters(bookId: $bookId, search: "dragon") { title } }',
        {"bookId": sample_book.id},
    )
    assert "errors" not in result
    titles = [c["title"] for c in result["data"]["chapters"]]
    assert titles == ["Dragon's Roar"]


def test_chapter_content_vs_preview(client, db_session, sample_book):
    long_content = "A" * 400
    chapter = Chapter(
        book_id=sample_book.id, sequence=1, title="Long Chapter", content=long_content, word_count=1
    )
    db_session.add(chapter)
    db_session.commit()
    db_session.refresh(chapter)

    result = _graphql(
        client,
        "query($id: ID!) { chapter(id: $id) { content contentPreview } }",
        {"id": chapter.id},
    )
    assert "errors" not in result
    data = result["data"]["chapter"]
    assert data["content"] == long_content
    assert data["contentPreview"] == long_content[:300]
    assert len(data["contentPreview"]) == 300


def test_chapter_content_preview_none_when_no_content(client, db_session, sample_book):
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="Empty Chapter", word_count=0)
    db_session.add(chapter)
    db_session.commit()
    db_session.refresh(chapter)

    result = _graphql(
        client,
        "query($id: ID!) { chapter(id: $id) { content contentPreview } }",
        {"id": chapter.id},
    )
    assert "errors" not in result
    data = result["data"]["chapter"]
    assert data["content"] is None
    assert data["contentPreview"] is None


def test_chapter_not_found(client):
    result = _graphql(client, "{ chapter(id: 999999) { id } }")
    assert "errors" not in result
    assert result["data"]["chapter"] is None


def test_chapter_american_spellings_count(client, db_session, sample_book):
    chapter = Chapter(
        book_id=sample_book.id,
        sequence=1,
        title="Colorful Chapter",
        content="My favorite color is gray.",
        word_count=5,
    )
    db_session.add(chapter)
    db_session.commit()
    db_session.refresh(chapter)

    result = _graphql(
        client,
        "query($id: ID!) { chapter(id: $id) { americanSpellingsCount } }",
        {"id": chapter.id},
    )
    assert "errors" not in result
    assert result["data"]["chapter"]["americanSpellingsCount"] > 0


def test_chapter_history_count_zero_when_no_history(client, db_session, sample_book):
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="No History Yet", word_count=0)
    db_session.add(chapter)
    db_session.commit()
    db_session.refresh(chapter)

    result = _graphql(
        client,
        "query($id: ID!) { chapter(id: $id) { historyCount } }",
        {"id": chapter.id},
    )
    assert "errors" not in result
    assert result["data"]["chapter"]["historyCount"] == 0


def test_chapter_history_count_reflects_history_rows(client, db_session, sample_book):
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="Revised Chapter", word_count=0)
    db_session.add(chapter)
    db_session.commit()
    db_session.refresh(chapter)

    db_session.add_all(
        [
            ChapterHistory(chapter_id=chapter.id, sequence=1, title="v1", word_count=0),
            ChapterHistory(chapter_id=chapter.id, sequence=1, title="v2", word_count=1),
            ChapterHistory(chapter_id=chapter.id, sequence=1, title="v3", word_count=2),
        ]
    )
    db_session.commit()

    result = _graphql(
        client,
        "query($id: ID!) { chapter(id: $id) { historyCount } }",
        {"id": chapter.id},
    )
    assert "errors" not in result
    assert result["data"]["chapter"]["historyCount"] == 3


def test_chapters_list_history_count_batched_per_chapter(client, db_session, sample_book):
    """Replaces REST's POST /chapter-history/batch-counts: each chapter in
    a list query gets its own correct count from one grouped query, not a
    shared or N+1-derived value."""
    one_history = Chapter(book_id=sample_book.id, sequence=1, title="One Edit", word_count=0)
    two_history = Chapter(book_id=sample_book.id, sequence=2, title="Two Edits", word_count=0)
    no_history = Chapter(book_id=sample_book.id, sequence=3, title="Untouched", word_count=0)
    db_session.add_all([one_history, two_history, no_history])
    db_session.commit()
    for c in (one_history, two_history, no_history):
        db_session.refresh(c)

    db_session.add_all(
        [
            ChapterHistory(chapter_id=one_history.id, sequence=1, title="v1", word_count=0),
            ChapterHistory(chapter_id=two_history.id, sequence=2, title="v1", word_count=0),
            ChapterHistory(chapter_id=two_history.id, sequence=2, title="v2", word_count=1),
        ]
    )
    db_session.commit()

    result = _graphql(
        client,
        "query($bookId: ID!) { chapters(bookId: $bookId) { id historyCount } }",
        {"bookId": sample_book.id},
    )
    assert "errors" not in result
    counts = {c["id"]: c["historyCount"] for c in result["data"]["chapters"]}
    assert counts[str(one_history.id)] == 1
    assert counts[str(two_history.id)] == 2
    assert counts[str(no_history.id)] == 0


def test_chapters_list_without_history_count_field_unaffected(client, db_session, sample_book):
    """Omitting historyCount from the selection set must not error or
    change other fields -- the batch query only runs when asked for."""
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="Plain Query", word_count=0)
    db_session.add(chapter)
    db_session.commit()

    result = _graphql(
        client,
        "query($bookId: ID!) { chapters(bookId: $bookId) { id title } }",
        {"bookId": sample_book.id},
    )
    assert "errors" not in result
    assert result["data"]["chapters"][0]["title"] == "Plain Query"


def test_chapter_history_empty_when_none(client, db_session, sample_book):
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="Untouched", word_count=0)
    db_session.add(chapter)
    db_session.commit()
    db_session.refresh(chapter)

    result = _graphql(
        client,
        "query($chapterId: ID!) { chapterHistory(chapterId: $chapterId) { id title } }",
        {"chapterId": chapter.id},
    )
    assert "errors" not in result
    assert result["data"]["chapterHistory"] == []


def test_chapter_history_ordered_newest_first(client, db_session, sample_book):
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="Revised Chapter", word_count=0)
    db_session.add(chapter)
    db_session.commit()
    db_session.refresh(chapter)

    older = ChapterHistory(
        chapter_id=chapter.id,
        sequence=1,
        title="v1",
        content="First draft",
        word_count=2,
    )
    db_session.add(older)
    db_session.commit()
    newer = ChapterHistory(
        chapter_id=chapter.id,
        sequence=1,
        title="v2",
        content="Second draft",
        word_count=2,
    )
    db_session.add(newer)
    db_session.commit()

    result = _graphql(
        client,
        """
        query($chapterId: ID!) {
          chapterHistory(chapterId: $chapterId) { id title content wordCount historyCreatedAt }
        }
        """,
        {"chapterId": chapter.id},
    )
    assert "errors" not in result
    records = result["data"]["chapterHistory"]
    assert len(records) == 2
    assert [r["title"] for r in records] == ["v2", "v1"]
    assert records[0]["content"] == "Second draft"
    assert records[0]["wordCount"] == 2
    assert records[0]["historyCreatedAt"] is not None


def test_chapter_history_scoped_to_chapter(client, db_session, sample_book):
    """Records for a different chapter must not leak into this chapter's history."""
    chapter_a = Chapter(book_id=sample_book.id, sequence=1, title="A", word_count=0)
    chapter_b = Chapter(book_id=sample_book.id, sequence=2, title="B", word_count=0)
    db_session.add_all([chapter_a, chapter_b])
    db_session.commit()
    db_session.refresh(chapter_a)
    db_session.refresh(chapter_b)

    db_session.add_all(
        [
            ChapterHistory(chapter_id=chapter_a.id, sequence=1, title="A v1", word_count=0),
            ChapterHistory(chapter_id=chapter_b.id, sequence=2, title="B v1", word_count=0),
        ]
    )
    db_session.commit()

    result = _graphql(
        client,
        "query($chapterId: ID!) { chapterHistory(chapterId: $chapterId) { title } }",
        {"chapterId": chapter_a.id},
    )
    assert "errors" not in result
    titles = [r["title"] for r in result["data"]["chapterHistory"]]
    assert titles == ["A v1"]


def test_search_chapters_by_title(client, db_session, sample_book):
    matching = Chapter(book_id=sample_book.id, sequence=1, title="The Ridge Action", word_count=0)
    other = Chapter(book_id=sample_book.id, sequence=2, title="Unrelated", word_count=0)
    db_session.add_all([matching, other])
    db_session.commit()

    result = _graphql(
        client,
        """
        query($query: String!, $bookId: ID) {
          searchChaptersByTitle(query: $query, bookId: $bookId) { title }
        }
        """,
        {"query": "ridge", "bookId": sample_book.id},
    )
    assert "errors" not in result
    titles = [c["title"] for c in result["data"]["searchChaptersByTitle"]]
    assert titles == ["The Ridge Action"]


def test_search_chapters_by_title_project_scoped(client, db_session, sample_project, sample_book):
    chapter = Chapter(
        book_id=sample_book.id, sequence=1, title="Project Scoped Chapter", word_count=0
    )
    db_session.add(chapter)
    db_session.commit()

    result = _graphql(
        client,
        """
        query($query: String!, $projectId: ID) {
          searchChaptersByTitle(query: $query, projectId: $projectId) { title }
        }
        """,
        {"query": "project scoped", "projectId": sample_project.id},
    )
    assert "errors" not in result
    titles = [c["title"] for c in result["data"]["searchChaptersByTitle"]]
    assert titles == ["Project Scoped Chapter"]


# ── Mutations ─────────────────────────────────────────────────────────────


def test_create_chapter_updates_book_word_count(client, db_session, sample_book):
    result = _graphql(
        client,
        """
        mutation($input: ChapterCreateInput!) {
          createChapter(input: $input) { id title wordCount }
        }
        """,
        {
            "input": {
                "bookId": sample_book.id,
                "sequence": 1,
                "title": "New Chapter",
                "wordCount": 500,
            }
        },
    )
    assert "errors" not in result
    data = result["data"]["createChapter"]
    assert data["title"] == "New Chapter"
    assert data["wordCount"] == 500

    db_session.refresh(sample_book)
    assert sample_book.word_count == 500


def test_create_chapter_default_word_count(client, sample_book):
    # Regression-adjacent: wordCount's SDL default (Int = 0) prevents the
    # same NOT NULL crash Book.wordCount hit in Phase 6 when omitted.
    result = _graphql(
        client,
        """
        mutation($input: ChapterCreateInput!) {
          createChapter(input: $input) { wordCount }
        }
        """,
        {"input": {"bookId": sample_book.id, "sequence": 1, "title": "No Word Count"}},
    )
    assert "errors" not in result
    assert result["data"]["createChapter"]["wordCount"] == 0


def test_create_chapter_smartens_quotes(client, sample_book):
    result = _graphql(
        client,
        """
        mutation($input: ChapterCreateInput!) {
          createChapter(input: $input) { content }
        }
        """,
        {
            "input": {
                "bookId": sample_book.id,
                "sequence": 1,
                "title": "Quoted",
                "content": "Don't stop.",
            }
        },
    )
    assert "errors" not in result
    content = result["data"]["createChapter"]["content"]
    assert content != "Don't stop."
    assert "’" in content  # curly apostrophe


def test_update_chapter_word_count_updates_book_total(client, db_session, sample_project):
    from models import Book

    book = Book(title="Multi-chapter Book", project_id=sample_project.id, word_count=0)
    db_session.add(book)
    db_session.commit()
    db_session.refresh(book)

    ch1 = Chapter(book_id=book.id, sequence=1, title="One", word_count=100)
    ch2 = Chapter(book_id=book.id, sequence=2, title="Two", word_count=200)
    db_session.add_all([ch1, ch2])
    db_session.commit()
    db_session.refresh(ch1)

    result = _graphql(
        client,
        """
        mutation($id: ID!, $input: ChapterUpdateInput!) {
          updateChapter(id: $id, input: $input) { wordCount }
        }
        """,
        {"id": ch1.id, "input": {"wordCount": 150}},
    )
    assert "errors" not in result
    assert result["data"]["updateChapter"]["wordCount"] == 150

    db_session.refresh(book)
    assert book.word_count == 350  # 150 + 200


def test_update_chapter_sequence_reorders_others(client, db_session, sample_book):
    ch1 = Chapter(book_id=sample_book.id, sequence=1, title="One", word_count=0)
    ch2 = Chapter(book_id=sample_book.id, sequence=2, title="Two", word_count=0)
    ch3 = Chapter(book_id=sample_book.id, sequence=3, title="Three", word_count=0)
    db_session.add_all([ch1, ch2, ch3])
    db_session.commit()
    db_session.refresh(ch1)
    db_session.refresh(ch2)
    db_session.refresh(ch3)

    # Move chapter 3 to position 1 -- chapters 1 and 2 should each shift
    # up by one (matches reorder_chapter_sequence's "moved up" branch).
    result = _graphql(
        client,
        """
        mutation($id: ID!, $input: ChapterUpdateInput!) {
          updateChapter(id: $id, input: $input) { sequence }
        }
        """,
        {"id": ch3.id, "input": {"sequence": 1}},
    )
    assert "errors" not in result
    assert result["data"]["updateChapter"]["sequence"] == 1

    db_session.refresh(ch1)
    db_session.refresh(ch2)
    assert ch1.sequence == 2
    assert ch2.sequence == 3


def test_update_chapter_not_found(client):
    result = _graphql(
        client,
        """
        mutation($id: ID!, $input: ChapterUpdateInput!) {
          updateChapter(id: $id, input: $input) { id }
        }
        """,
        {"id": 999999, "input": {"title": "X"}},
    )
    assert "errors" in result
    assert "Chapter 999999 not found" in result["errors"][0]["message"]


def test_delete_chapter_updates_book_word_count(client, db_session, sample_project):
    from models import Book

    book = Book(title="Doomed Chapter Book", project_id=sample_project.id, word_count=0)
    db_session.add(book)
    db_session.commit()
    db_session.refresh(book)

    chapter = Chapter(book_id=book.id, sequence=1, title="Only Chapter", word_count=300)
    db_session.add(chapter)
    # Direct ORM insert, not the mutation -- doesn't cascade to the book's
    # word_count (that's the mutation resolver's job), so set it directly
    # to simulate the state a prior createChapter call would have left.
    book.word_count = 300
    db_session.commit()
    db_session.refresh(chapter)

    result = _graphql(client, "mutation($id: ID!) { deleteChapter(id: $id) }", {"id": chapter.id})
    assert "errors" not in result
    assert result["data"]["deleteChapter"] is True
    assert db_session.get(Chapter, chapter.id) is None

    db_session.refresh(book)
    assert book.word_count == 0


def test_delete_chapter_not_found(client):
    result = _graphql(client, "mutation($id: ID!) { deleteChapter(id: $id) }", {"id": 999999})
    assert "errors" in result
    assert "Chapter 999999 not found" in result["errors"][0]["message"]


def test_delete_chapter_snapshots_content_to_history(client, db_session, sample_book):
    """Deleting a chapter has no UPDATE trigger to fall back on -- the
    resolver must snapshot content itself, or a chapter deleted without a
    prior edit becomes unrecoverable (and any edition referencing it via
    edition_chapters could no longer resolve its content)."""
    chapter = Chapter(
        book_id=sample_book.id, sequence=1, title="Doomed", content="Final words.", word_count=2
    )
    db_session.add(chapter)
    db_session.commit()
    chapter_id = chapter.id

    result = _graphql(client, "mutation($id: ID!) { deleteChapter(id: $id) }", {"id": chapter_id})
    assert "errors" not in result
    assert result["data"]["deleteChapter"] is True

    snapshot = db_session.query(ChapterHistory).filter_by(chapter_id=chapter_id).one_or_none()
    assert snapshot is not None
    assert snapshot.content == "Final words."
    assert snapshot.title == "Doomed"
    assert snapshot.word_count == 2


def test_delete_chapter_with_no_content_skips_snapshot(client, db_session, sample_book):
    """A chapter with no content (never written) has nothing worth
    snapshotting -- confirms the guard doesn't insert an empty history row."""
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="Empty", content=None)
    db_session.add(chapter)
    db_session.commit()
    chapter_id = chapter.id

    result = _graphql(client, "mutation($id: ID!) { deleteChapter(id: $id) }", {"id": chapter_id})
    assert "errors" not in result

    assert db_session.query(ChapterHistory).filter_by(chapter_id=chapter_id).one_or_none() is None


_DELETE = "mutation($id: ID!) { deleteChapter(id: $id) }"


def _two_chapters(db_session, book, second_relation, **relation_fields):
    first = Chapter(book_id=book.id, sequence=1, title="First")
    second = Chapter(book_id=book.id, sequence=2, title="Second")
    db_session.add_all([first, second])
    db_session.commit()
    common = {"book_id": book.id, "project_id": book.project_id}
    db_session.add_all(
        [
            ChapterTemporalMarker(
                chapter_id=first.id,
                relation_type=RelationType.ABSOLUTE,
                duration_value=5,
                duration_unit="days",
                calculated_start_day=5,
                calculated_end_day=5,
                **common,
            ),
            ChapterTemporalMarker(
                chapter_id=second.id,
                relation_type=second_relation,
                calculated_start_day=5,
                calculated_end_day=5,
                **{k: first.id for k in relation_fields},
                **common,
            ),
        ]
    )
    db_session.commit()
    return first.id, second.id


def test_deleted_chapter_id_is_not_reused(client, db_session, sample_book):
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="Latest")
    db_session.add(chapter)
    db_session.commit()
    deleted_id = chapter.id
    assert "errors" not in _graphql(client, _DELETE, {"id": deleted_id})

    replacement = Chapter(book_id=sample_book.id, sequence=1, title="Next")
    db_session.add(replacement)
    db_session.commit()
    assert replacement.id > deleted_id


def test_delete_chapter_clears_timeline_references(client, db_session, sample_book):
    first_id, second_id = _two_chapters(db_session, sample_book, RelationType.AFTER_PREVIOUS)
    event = TimelineEvent(
        project_id=sample_book.project_id, name="Event", source_chapter_id=first_id
    )
    db_session.add(event)
    db_session.commit()

    result = _graphql(client, _DELETE, {"id": first_id})
    assert "errors" not in result

    db_session.expire_all()
    markers = db_session.query(ChapterTemporalMarker).all()
    assert [m.chapter_id for m in markers] == [second_id]
    assert markers[0].calculated_start_day == 0  # now the first chapter: recalculated
    assert db_session.get(TimelineEvent, event.id).source_chapter_id is None


def test_delete_chapter_refused_when_explicitly_depended_on(client, db_session, sample_book):
    first_id, second_id = _two_chapters(
        db_session, sample_book, RelationType.AFTER_CHAPTER, relation_target_chapter_id=True
    )

    result = _graphql(client, _DELETE, {"id": first_id})
    assert f"{second_id} (Second)" in result["errors"][0]["message"]

    db_session.expire_all()
    assert db_session.get(Chapter, first_id) is not None
    assert db_session.query(ChapterTemporalMarker).count() == 2
