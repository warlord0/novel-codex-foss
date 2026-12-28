"""Unit tests for the MCP write handlers (API calls mocked)."""

import asyncio
from unittest.mock import patch

from novel_codex_mcp.handlers import write


def _run(coro):
    return asyncio.run(coro)


def _graphql_chapter(**overrides):
    """A full GraphQL Chapter shape (camelCase), matching what
    chapter_from_graphql (novel_codex_mcp/utils.py) expects."""
    chapter = {
        "id": "1",
        "bookId": "5",
        "sequence": 1,
        "title": "Chapter",
        "content": None,
        "wordCount": 0,
        "createdAt": "2026-07-09T09:00:00",
        "updatedAt": "2026-07-09T09:00:00",
    }
    chapter.update(overrides)
    return chapter


def test_create_chapter_computes_word_count_and_appends_sequence():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append((query, variables))
        if "ListChapterSequences" in query:
            return {"chapters": [{"sequence": 3}, {"sequence": 7}]}
        return {
            "createChapter": _graphql_chapter(
                sequence=variables["input"]["sequence"], content=variables["input"]["content"]
            )
        }

    with patch.object(write, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            write.handle_create_chapter({"book_id": 5, "title": "New", "content": "one two three"})
        )

    mutation_call = next(c for c in calls if "CreateChapter" in c[0])
    assert mutation_call[1]["input"]["wordCount"] == 3  # nosec
    assert (
        mutation_call[1]["input"]["sequence"] == 8
    )  # appended after the highest existing  # nosec
    assert "americanSpellingsCount" in mutation_call[0]  # nosec
    assert "not echoed back" in result["content"]  # nosec


def test_update_chapter_conflict_rejected():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        assert "GetChapterForUpdate" in query  # the mutation must never happen  # nosec
        return {"chapter": {"updatedAt": "2026-07-09T10:00:00"}}

    with patch.object(write, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            write.handle_update_chapter_content(
                {
                    "chapter_id": 9,
                    "content": "x",
                    "expected_updated_at": "2026-07-09T09:00:00",
                }
            )
        )

    assert "Conflict" in result["error"]  # nosec
    assert result["current_updated_at"] == "2026-07-09T10:00:00"  # nosec


def test_update_chapter_matching_timestamp_puts():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append((query, variables))
        if "GetChapterForUpdate" in query:
            return {"chapter": {"updatedAt": "2026-07-09T09:00:00"}}
        return {"updateChapter": _graphql_chapter(id="9", content=variables["input"]["content"])}

    with patch.object(write, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            write.handle_update_chapter_content(
                {
                    "chapter_id": 9,
                    "content": "four words right here",
                    "expected_updated_at": "2026-07-09T09:00:00",
                }
            )
        )

    mutation_call = next(c for c in calls if "UpdateChapterContent" in c[0])
    assert mutation_call[1]["input"] == {
        "content": "four words right here",
        "wordCount": 4,
    }  # nosec
    assert "error" not in result  # nosec


def test_convert_chapter_spelling_posts_no_content():
    calls = []

    async def fake_api_call(endpoint, params=None, method="GET", timeout=10.0):
        calls.append((endpoint, params, method))
        return {"id": 9, "content": "colour defence", "american_spellings_count": 0}

    with patch.object(write, "api_call", side_effect=fake_api_call):
        result = _run(write.handle_convert_chapter_spelling({"chapter_id": 9}))

    endpoint, params, method = calls[0]
    assert endpoint == "/chapters/9/convert-spelling"  # nosec
    assert params is None  # nosec
    assert method == "POST"  # nosec
    assert "not echoed back" in result["content"]  # nosec
    assert result["american_spellings_count"] == 0  # nosec


def test_convert_lore_document_spelling_posts_no_content():
    calls = []

    async def fake_api_call(endpoint, params=None, method="GET", timeout=10.0):
        calls.append((endpoint, params, method))
        return {"id": 4, "content": "colour", "american_spellings_count": 0}

    with patch.object(write, "api_call", side_effect=fake_api_call):
        result = _run(write.handle_convert_lore_document_spelling({"document_id": 4}))

    endpoint, params, method = calls[0]
    assert endpoint == "/lore-documents/4/convert-spelling"  # nosec
    assert params is None  # nosec
    assert method == "POST"  # nosec
    assert "not echoed back" in result["content"]  # nosec


def test_convert_character_spelling_posts_no_content():
    calls = []

    async def fake_api_call(endpoint, params=None, method="GET", timeout=10.0):
        calls.append((endpoint, params, method))
        return {"id": 7, "description": "colour", "american_spellings_count": 0}

    with patch.object(write, "api_call", side_effect=fake_api_call):
        result = _run(write.handle_convert_character_spelling({"character_id": 7}))

    endpoint, params, method = calls[0]
    assert endpoint == "/characters/7/convert-spelling"  # nosec
    assert params is None  # nosec
    assert method == "POST"  # nosec
    assert result["american_spellings_count"] == 0  # nosec


def test_update_lore_document_requires_a_field():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        return {
            "loreDocument": {
                "id": "3",
                "projectId": "1",
                "folderId": None,
                "title": "Doc",
                "content": "x",
                "position": 0,
                "isArchived": False,
                "createdAt": "t",
                "updatedAt": "t",
            }
        }

    with patch.object(write, "graphql_call", side_effect=fake_graphql_call):
        result = _run(write.handle_update_lore_document({"document_id": 3}))

    assert "Nothing to update" in result["error"]  # nosec


def _graphql_character(**overrides):
    """A full GraphQL Character shape (camelCase), matching what
    character_from_graphql (novel_codex_mcp/utils.py) expects."""
    character = {
        "id": "2",
        "projectId": "1",
        "name": "Character",
        "aliases": None,
        "description": None,
        "skipInCharacterFinder": False,
        "isFavourite": False,
        "portraitImage": None,
        "portraitX": 50.0,
        "portraitY": 20.0,
        "portraitZoom": 1.0,
        "americanSpellingsCount": None,
        "createdAt": "2026-07-09T09:00:00",
        "updatedAt": "2026-07-09T09:00:00",
    }
    character.update(overrides)
    return character


def test_update_character_merges_unspecified_fields():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append((query, variables))
        if "GetCharacterForUpdate" in query:
            return {
                "character": {
                    "name": "Alice",
                    "aliases": "Al",
                    "description": "old",
                    "skipInCharacterFinder": True,
                    "isFavourite": True,
                    "updatedAt": "2026-07-09T09:00:00",
                }
            }
        return {
            "updateCharacter": _graphql_character(
                id="2", name="Alice", aliases="Al", description=variables["input"]["description"]
            )
        }

    with patch.object(write, "graphql_call", side_effect=fake_graphql_call):
        result = _run(write.handle_update_character({"character_id": 2, "description": "new"}))

    mutation_call = next(c for c in calls if "UpdateCharacter" in c[0])
    put_input = mutation_call[1]["input"]
    assert put_input["description"] == "new"  # nosec
    assert put_input["name"] == "Alice"  # nosec
    assert put_input["aliases"] == "Al"  # nosec
    # Not exposed as tool arguments -- must be explicitly preserved from
    # `current`, not left to CharacterUpdateInput's `Boolean = false` SDL
    # default (which would otherwise silently reset them).
    assert put_input["skipInCharacterFinder"] is True  # nosec
    assert put_input["isFavourite"] is True  # nosec
    assert "error" not in result  # nosec


def test_update_character_conflict_rejected():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        assert "GetCharacterForUpdate" in query  # the mutation must never happen  # nosec
        return {"character": {"updatedAt": "2026-07-09T10:00:00"}}

    with patch.object(write, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            write.handle_update_character(
                {
                    "character_id": 2,
                    "description": "x",
                    "expected_updated_at": "2026-07-09T09:00:00",
                }
            )
        )

    assert "Conflict" in result["error"]  # nosec
    assert result["current_updated_at"] == "2026-07-09T10:00:00"  # nosec


def test_create_character_links_book_when_given():
    graphql_calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        graphql_calls.append((query, variables))
        if "addCharacterToBook" in query:
            return {"addCharacterToBook": {"id": "9"}}
        return {"createCharacter": _graphql_character(id="42", name="Bob", description="d")}

    with patch.object(write, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            write.handle_create_character(
                {"project_id": 1, "name": "Bob", "description": "d", "book_id": 7}
            )
        )

    link_query, link_variables = graphql_calls[1]
    assert "addCharacterToBook" in link_query  # nosec
    assert link_variables == {"bookId": 7, "input": {"characterId": 42, "role": "character"}}  # nosec
    assert result["id"] == 42  # nosec
    assert result["name"] == "Bob"  # nosec
    assert result["project_id"] == 1  # nosec
    assert result["description"] == "d"  # nosec
    assert "book_link_warning" not in result  # nosec  # nosec  # nosec


def _graphql_book(**overrides):
    """A full GraphQL Book shape (camelCase), matching what book_from_graphql
    (novel_codex_mcp/utils.py) expects -- used as a fake createBook/
    updateBook/book response across the book mutation tests below."""
    book = {
        "id": "3",
        "projectId": "1",
        "seriesId": None,
        "seriesNumber": None,
        "seriesTitle": None,
        "title": "New Book",
        "synopsis": None,
        "dedication": None,
        "coverImage": None,
        "coverImageThumbnail": None,
        "coverX": 50.0,
        "coverY": 50.0,
        "coverZoom": 1.0,
        "wordCount": 0,
        "asin": None,
        "isbn": None,
        "goodreadsId": None,
        "publishedDate": None,
        "publishToWeb": False,
        "ageRating": None,
        "genres": None,
        "createdAt": "2026-07-09T09:00:00",
        "updatedAt": "2026-07-09T09:00:00",
    }
    book.update(overrides)
    return book


def test_create_book_passes_only_provided_optional_fields():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append((query, variables))
        return {"createBook": _graphql_book(seriesId="2", genres="Fantasy")}

    with patch.object(write, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            write.handle_create_book(
                {"project_id": 1, "title": "New Book", "series_id": 2, "genres": "Fantasy"}
            )
        )

    mutation_call = next(c for c in calls if "createBook" in c[0])
    assert mutation_call[1]["input"] == {
        "projectId": 1,
        "title": "New Book",
        "seriesId": 2,
        "genres": "Fantasy",
    }  # nosec
    assert result["id"] == 3  # nosec
    assert result["series_id"] == 2  # nosec
    assert result["genres"] == "Fantasy"  # nosec


def test_update_book_merges_unspecified_fields():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append((query, variables))
        if "GetBookForUpdate" in query:
            return {
                "book": {
                    "title": "Old Title",
                    "synopsis": "old synopsis",
                    "dedication": "For my cat",
                    "seriesId": "1",
                    "seriesNumber": 2,
                    "asin": "B00TEST",
                    "isbn": "1234567890",
                    "goodreadsId": "gr-1",
                    "publishedDate": None,
                    "publishToWeb": True,
                    "ageRating": "18+",
                    "genres": "Fantasy",
                    "updatedAt": "2026-07-09T09:00:00",
                }
            }
        return {"updateBook": _graphql_book(id="5", synopsis=variables["input"]["synopsis"])}

    with patch.object(write, "graphql_call", side_effect=fake_graphql_call):
        result = _run(write.handle_update_book({"book_id": 5, "synopsis": "new synopsis"}))

    mutation_call = next(c for c in calls if "UpdateBook" in c[0])
    put_input = mutation_call[1]["input"]
    assert put_input["synopsis"] == "new synopsis"  # nosec
    assert put_input["title"] == "Old Title"  # nosec
    assert put_input["dedication"] == "For my cat"  # nosec
    assert put_input["seriesId"] == "1"  # nosec
    assert put_input["publishToWeb"] is True  # nosec
    assert put_input["genres"] == "Fantasy"  # nosec
    # cover_image/word_count aren't part of BookUpdateInput at all (cover
    # management stays REST-only, word count is chapter-derived) -- unlike
    # the REST-era version of this handler, nothing needs to merge-and-
    # resend them, so they shouldn't appear in the mutation input.
    assert "coverImage" not in put_input  # nosec
    assert "wordCount" not in put_input  # nosec
    assert "error" not in result  # nosec


def test_update_book_conflict_rejected():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        assert "GetBookForUpdate" in query  # the mutation must never happen  # nosec
        return {"book": {"updatedAt": "2026-07-09T10:00:00"}}

    with patch.object(write, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            write.handle_update_book(
                {
                    "book_id": 5,
                    "synopsis": "x",
                    "expected_updated_at": "2026-07-09T09:00:00",
                }
            )
        )

    assert "Conflict" in result["error"]  # nosec
    assert result["current_updated_at"] == "2026-07-09T10:00:00"  # nosec


def test_create_characters_batch_shares_project_id():
    calls = []

    async def fake_api_call(endpoint, params=None, method="GET", timeout=10.0):
        calls.append((endpoint, params, method))
        return [{"id": 1, **params[0]}, {"id": 2, **params[1]}]

    with patch.object(write, "api_call", side_effect=fake_api_call):
        result = _run(
            write.handle_create_characters_batch(
                {
                    "project_id": 9,
                    "characters": [
                        {"name": "Bob", "description": "d1"},
                        {"name": "Carol", "description": "d2", "aliases": "Caz"},
                    ],
                }
            )
        )

    endpoint, params, method = calls[0]
    assert endpoint == "/characters/batch"  # nosec
    assert method == "POST"  # nosec
    assert all(p["project_id"] == 9 for p in params)  # nosec
    assert params[1]["aliases"] == "Caz"  # nosec
    assert len(result) == 2  # nosec


def test_create_characters_batch_rejects_empty_list():
    async def fake_api_call(endpoint, params=None, method="GET", timeout=10.0):
        raise AssertionError("api_call should not be reached")

    with patch.object(write, "api_call", side_effect=fake_api_call):
        result = _run(write.handle_create_characters_batch({"project_id": 9, "characters": []}))

    assert "non-empty" in result["error"]  # nosec


def test_create_lore_documents_batch_trims_content_echo():
    calls = []

    async def fake_api_call(endpoint, params=None, method="GET", timeout=10.0):
        calls.append((endpoint, params, method))
        return [{"id": 1, "content": "one two three"}, {"id": 2, "content": "four five"}]

    with patch.object(write, "api_call", side_effect=fake_api_call):
        result = _run(
            write.handle_create_lore_documents_batch(
                {
                    "project_id": 9,
                    "documents": [
                        {"title": "Doc A", "content": "one two three"},
                        {"title": "Doc B", "content": "four five"},
                    ],
                }
            )
        )

    endpoint, params, method = calls[0]
    assert endpoint == "/lore-documents/batch"  # nosec
    assert method == "POST"  # nosec
    assert all(p["project_id"] == 9 for p in params)  # nosec
    assert "not echoed back" in result[0]["content"]  # nosec
    assert "not echoed back" in result[1]["content"]  # nosec


def test_create_lore_documents_batch_rejects_empty_list():
    async def fake_api_call(endpoint, params=None, method="GET", timeout=10.0):
        raise AssertionError("api_call should not be reached")

    with patch.object(write, "api_call", side_effect=fake_api_call):
        result = _run(write.handle_create_lore_documents_batch({"project_id": 9, "documents": []}))

    assert "non-empty" in result["error"]  # nosec


def test_api_error_short_circuits():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        return {"error": "API returned error 404: not found"}

    with patch.object(write, "graphql_call", side_effect=fake_graphql_call):
        result = _run(write.handle_update_chapter_content({"chapter_id": 1, "content": "x"}))

    assert "error" in result  # nosec


# ── Exact-match edit tools ──────────────────────────────────────────────────


def _edit_chapter(content, **arguments):
    """Run handle_edit_chapter_content against a fake chapter; return (result, saved_input)."""
    saved = {}

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        if "GetChapterForEdit" in query:
            return {"chapter": {"updatedAt": "2026-07-09T09:00:00", "content": content}}
        saved.update(variables["input"])
        return {"updateChapter": _graphql_chapter(id="9", content=variables["input"]["content"])}

    with patch.object(write, "graphql_call", side_effect=fake_graphql_call):
        result = _run(write.handle_edit_chapter_content({"chapter_id": 9, **arguments}))
    return result, saved


def test_edit_chapter_replace_recomputes_word_count():
    result, saved = _edit_chapter(
        "The cat sat. The dog ran.",
        edits=[{"old_string": "The dog ran.", "new_string": "A dog ran far away."}],
    )
    assert saved == {"content": "The cat sat. A dog ran far away.", "wordCount": 8}  # nosec
    assert "error" not in result  # nosec


def test_edit_matches_straight_quotes_against_curly_and_keeps_rest():
    _, saved = _edit_chapter(
        "She said “no” and left. It’s done.",
        edits=[{"old_string": 'said "no" and', "new_string": "whispered and"}],
    )
    assert saved["content"] == "She whispered and left. It’s done."  # nosec


def test_edit_insert_after_and_append_and_order_dependence():
    _, saved = _edit_chapter(
        "- one\n- three\n",
        edits=[
            {"insert_after": "- one", "text": "\n- two"},
            {"old_string": "- two", "new_string": "- 2"},  # matches text the first edit created
        ],
        append="## As drafted",
    )
    assert saved["content"] == "- one\n- 2\n- three\n\n## As drafted"  # nosec


def test_edit_no_match_reports_nearest_and_does_not_write():
    result, saved = _edit_chapter(
        "The quick brown fox jumps over the lazy dog.",
        edits=[{"old_string": "quick brown fox leaps over", "new_string": "x"}],
    )
    assert result["match_count"] == 0  # nosec
    assert "quick brown fox" in result["nearest"]  # nosec
    assert saved == {}  # nosec


def test_edit_multi_match_needs_replace_all():
    result, saved = _edit_chapter(
        "a cat, a cat", edits=[{"old_string": "cat", "new_string": "dog"}]
    )
    assert result["match_count"] == 2 and saved == {}  # nosec
    _, saved = _edit_chapter(
        "a cat, a cat", edits=[{"old_string": "cat", "new_string": "dog", "replace_all": True}]
    )
    assert saved["content"] == "a dog, a dog"  # nosec


def test_edit_is_all_or_nothing_and_reports_index():
    result, saved = _edit_chapter(
        "alpha beta",
        edits=[
            {"old_string": "alpha", "new_string": "A"},
            {"old_string": "missing", "new_string": "B"},
        ],
    )
    assert result["edit_index"] == 1 and saved == {}  # nosec


def test_edit_requires_something_to_do():
    result, _ = _edit_chapter("text")
    assert "Nothing to do" in result["error"]  # nosec


def test_edit_chapter_conflict_rejected():
    result, saved = _edit_chapter(
        "text",
        edits=[{"old_string": "text", "new_string": "x"}],
        expected_updated_at="2020-01-01T00:00:00",
    )
    assert "Conflict" in result["error"] and saved == {}  # nosec


def test_edit_lore_document_patches_content():
    saved = {}

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        if "GetLoreDocumentForUpdate" in query:
            return {
                "loreDocument": {
                    "id": "3",
                    "projectId": "1",
                    "folderId": None,
                    "title": "Overview",
                    "content": "Intro.\n\nOld paragraph.",
                    "position": 0,
                    "isArchived": False,
                    "createdAt": "2026-07-09T09:00:00",
                    "updatedAt": "2026-07-09T09:00:00",
                }
            }
        saved.update(variables["input"])
        return {
            "updateLoreDocument": {
                "id": "3",
                "projectId": "1",
                "folderId": None,
                "title": "Overview",
                "content": variables["input"]["content"],
                "position": 0,
                "isArchived": False,
                "createdAt": "2026-07-09T09:00:00",
                "updatedAt": "2026-07-09T09:01:00",
            }
        }

    with patch.object(write, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            write.handle_edit_lore_document(
                {
                    "document_id": 3,
                    "edits": [{"old_string": "Old paragraph.", "new_string": "New paragraph."}],
                    "expected_updated_at": "2026-07-09T09:00:00",
                }
            )
        )

    assert saved == {"content": "Intro.\n\nNew paragraph."}  # nosec
    assert "error" not in result  # nosec


def test_edit_chapter_response_includes_spelling_count():
    seen = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        if "GetChapterForEdit" in query:
            return {"chapter": {"updatedAt": "t", "content": "a"}}
        seen.append(query)
        return {"updateChapter": _graphql_chapter(content="b", americanSpellingsCount=2)}

    with patch.object(write, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            write.handle_edit_chapter_content(
                {"chapter_id": 9, "edits": [{"old_string": "a", "new_string": "b"}]}
            )
        )

    assert "americanSpellingsCount" in seen[0]  # nosec
    assert result["american_spellings_count"] == 2  # nosec


# ── delete_chapter ──────────────────────────────────────────────────────────


def _delete_chapter(**overrides):
    """Run handle_delete_chapter against a fake chapter; return (result, mutated)."""
    mutated = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        if "GetChapterForDelete" in query:
            return {"chapter": {"updatedAt": "t1", "title": "Doomed"}}
        mutated.append(variables)
        return {"deleteChapter": True}

    arguments = {"chapter_id": 9, "title": "Doomed", "expected_updated_at": "t1", **overrides}
    with patch.object(write, "graphql_call", side_effect=fake_graphql_call):
        result = _run(write.handle_delete_chapter(arguments))
    return result, mutated


def test_delete_chapter_with_matching_title_and_timestamp():
    result, mutated = _delete_chapter()
    assert result["deleted"] is True and mutated == [{"id": 9}]  # nosec


def test_delete_chapter_rejects_wrong_title_stale_read_and_missing_confirmation():
    for overrides in ({"title": "Other"}, {"expected_updated_at": "t0"}, {"title": None}):
        result, mutated = _delete_chapter(**overrides)
        assert "error" in result and mutated == []  # nosec
