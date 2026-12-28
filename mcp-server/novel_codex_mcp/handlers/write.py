"""Write handlers: create/update chapters, lore, and characters via the REST API.

Every write goes through the API — never raw SQL — so the FTS and embedding
indexes are refreshed by the API's background tasks and the database history
triggers snapshot the previous version of anything updated (making AI edits
reversible from the app's History UI).

Update handlers support optimistic concurrency: pass ``expected_updated_at``
(the ``updated_at`` from your last read) and the write is rejected with a
conflict error if the entity changed in the meantime — protecting an editing
session the author may have open.
"""

from difflib import SequenceMatcher
from typing import Any

from ..utils import (
    api_call,
    book_from_graphql,
    chapter_from_graphql,
    character_from_graphql,
    graphql_call,
    lore_document_from_graphql,
    lore_folder_from_graphql,
)

_SAVED_NOTE = "(content saved; not echoed back — read the item if you need it)"


def _word_count(content: str | None) -> int:
    return len(content.split()) if content and content.strip() else 0


def _is_error(result: dict[str, Any] | list[Any]) -> bool:
    return isinstance(result, dict) and "error" in result


def _conflict(current: dict[str, Any], expected: str | None) -> dict[str, Any] | None:
    if expected is None:
        return None
    actual = str(current.get("updated_at"))
    if actual != expected:
        return {
            "error": "Conflict: the item has changed since it was last read",
            "expected_updated_at": expected,
            "current_updated_at": actual,
            "hint": (
                "Someone (likely the author's editor session) saved a newer version. "
                "Re-read the item, merge your changes, then retry with the new updated_at."
            ),
        }
    return None


def _trim_content_echo(result: dict[str, Any] | list[Any]) -> dict[str, Any] | list[Any]:
    """Replace full content in write responses with a summary to save tokens."""
    if isinstance(result, dict) and isinstance(result.get("content"), str):
        content = result["content"]
        return {**result, "content": f"{_word_count(content)} words {_SAVED_NOTE}"}
    return result


# ── Exact-match edits (shared by edit_chapter_content / edit_lore_document) ──

# 1:1 character mapping, so indices in the normalised text equal indices in the original.
_QUOTE_MAP = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})
_MAX_REPORTED_MATCHES = 3
_SNIPPET_CONTEXT = 50


def _norm(text: str) -> str:
    return text.translate(_QUOTE_MAP)


def _find_all(haystack: str, needle: str) -> list[int]:
    positions: list[int] = []
    start = haystack.find(needle)
    while start != -1:
        positions.append(start)
        start = haystack.find(needle, start + len(needle))
    return positions


def _snippet(content: str, start: int, length: int) -> str:
    return content[max(0, start - _SNIPPET_CONTEXT) : start + length + _SNIPPET_CONTEXT]


def _nearest_snippet(content: str, anchor: str) -> str | None:
    """Best partial match for a missing anchor, so the caller can fix it without a re-fetch."""
    probe = _norm(anchor)[:80]
    match = SequenceMatcher(None, _norm(content), probe, autojunk=False).find_longest_match(
        0, len(content), 0, len(probe)
    )
    return _snippet(content, match.a, match.size) if match.size >= 10 else None


def _edit_error(index: int, message: str, **extra: Any) -> dict[str, Any]:
    return {"error": f"Edit {index}: {message}", "edit_index": index, **extra}


def _locate(content: str, anchor: str, replace_all: bool, index: int) -> list[int] | dict[str, Any]:
    """Start offsets to edit, or an error dict if the anchor is empty / missing / ambiguous."""
    if not anchor:
        return _edit_error(index, "anchor text must not be empty")
    positions = _find_all(_norm(content), _norm(anchor))
    if not positions:
        return _edit_error(
            index,
            "text not found (straight and curly quotes are treated as equal)",
            match_count=0,
            nearest=_nearest_snippet(content, anchor),
        )
    if len(positions) > 1 and not replace_all:
        return _edit_error(
            index,
            f"text matches {len(positions)} places; add surrounding text to make it unique "
            "or set replace_all",
            match_count=len(positions),
            matches=[
                _snippet(content, pos, len(anchor)) for pos in positions[:_MAX_REPORTED_MATCHES]
            ],
        )
    return positions


def _apply_one_edit(content: str, edit: dict[str, Any], index: int) -> str | dict[str, Any]:
    if "insert_after" in edit:
        anchor, insert = edit["insert_after"], edit.get("text")
        if not isinstance(insert, str):
            return _edit_error(index, "insert_after requires a 'text' string")
    elif "old_string" in edit:
        anchor, insert = edit["old_string"], None
        if not isinstance(edit.get("new_string"), str):
            return _edit_error(index, "old_string requires a 'new_string' string")
    else:
        return _edit_error(index, "provide old_string+new_string or insert_after+text")

    positions = _locate(content, anchor, bool(edit.get("replace_all")), index)
    if isinstance(positions, dict):
        return positions
    # Splice from the end so earlier offsets stay valid.
    for pos in reversed(positions):
        end = pos + len(anchor)
        replacement = content[pos:end] + insert if insert is not None else edit["new_string"]
        content = content[:pos] + replacement + content[end:]
    return content


def _apply_edits(
    content: str, edits: list[dict[str, Any]], append: str | None
) -> str | dict[str, Any]:
    """Apply ordered edits all-or-nothing; each sees the result of the previous one.

    ``append`` is added last, after a blank line. Returns the new content or an error dict.
    """
    if not edits and not append:
        return {"error": "Nothing to do: provide edits and/or append"}
    for index, edit in enumerate(edits):
        result = _apply_one_edit(content, edit, index)
        if isinstance(result, dict):
            return result
        content = result
    if append:
        content = content.rstrip("\n") + "\n\n" + append
    return content


# ── Chapters (Phase 9, MCP pass -- see
# archive/graphql-poc-proposal.md "Phase 9: Chapter") ─────────────

_LIST_CHAPTER_SEQUENCES_QUERY = """
query ListChapterSequences($bookId: ID!) {
  chapters(bookId: $bookId) { sequence }
}
"""

_CREATE_CHAPTER_MUTATION = """
mutation CreateChapter($input: ChapterCreateInput!) {
  createChapter(input: $input) {
    id bookId sequence title content wordCount americanSpellingsCount createdAt updatedAt
  }
}
"""

# Only updatedAt is needed -- _conflict() reads nothing else from `current`.
_GET_CHAPTER_FOR_UPDATE_QUERY = """
query GetChapterForUpdate($id: ID!) {
  chapter(id: $id) { updatedAt }
}
"""

_GET_CHAPTER_FOR_DELETE_QUERY = """
query GetChapterForDelete($id: ID!) {
  chapter(id: $id) { updatedAt title }
}
"""

_GET_CHAPTER_FOR_EDIT_QUERY = """
query GetChapterForEdit($id: ID!) {
  chapter(id: $id) { updatedAt content }
}
"""

_UPDATE_CHAPTER_CONTENT_MUTATION = """
mutation UpdateChapterContent($id: ID!, $input: ChapterUpdateInput!) {
  updateChapter(id: $id, input: $input) {
    id bookId sequence title content wordCount americanSpellingsCount createdAt updatedAt
  }
}
"""


async def handle_create_chapter(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle create_chapter tool call."""
    book_id = arguments["book_id"]
    content = arguments.get("content") or ""

    sequence = arguments.get("sequence")
    if sequence is None:
        existing_response = await graphql_call(_LIST_CHAPTER_SEQUENCES_QUERY, {"bookId": book_id})
        if "error" in existing_response:
            return existing_response
        sequence = max((ch["sequence"] for ch in existing_response["chapters"]), default=0) + 1

    input_data = {
        "bookId": book_id,
        "title": arguments["title"],
        "sequence": sequence,
        "content": content,
        "wordCount": _word_count(content),
    }
    response = await graphql_call(_CREATE_CHAPTER_MUTATION, {"input": input_data})
    if "error" in response:
        return response
    return _trim_content_echo(chapter_from_graphql(response["createChapter"]))


async def handle_update_chapter_content(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle update_chapter_content tool call."""
    chapter_id = arguments["chapter_id"]

    current_response = await graphql_call(_GET_CHAPTER_FOR_UPDATE_QUERY, {"id": chapter_id})
    if "error" in current_response:
        return current_response
    current = current_response.get("chapter")
    if current is None:
        return {"error": f"Chapter {chapter_id} not found"}

    conflict = _conflict({"updated_at": current["updatedAt"]}, arguments.get("expected_updated_at"))
    if conflict:
        return conflict

    content = arguments["content"]
    input_data: dict[str, Any] = {"content": content, "wordCount": _word_count(content)}
    if "title" in arguments:
        input_data["title"] = arguments["title"]

    response = await graphql_call(
        _UPDATE_CHAPTER_CONTENT_MUTATION, {"id": chapter_id, "input": input_data}
    )
    if "error" in response:
        return response
    return _trim_content_echo(chapter_from_graphql(response["updateChapter"]))


async def handle_edit_chapter_content(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle edit_chapter_content tool call (exact-match edits instead of a full rewrite)."""
    chapter_id = arguments["chapter_id"]

    current_response = await graphql_call(_GET_CHAPTER_FOR_EDIT_QUERY, {"id": chapter_id})
    if "error" in current_response:
        return current_response
    current = current_response.get("chapter")
    if current is None:
        return {"error": f"Chapter {chapter_id} not found"}

    conflict = _conflict({"updated_at": current["updatedAt"]}, arguments.get("expected_updated_at"))
    if conflict:
        return conflict

    content = _apply_edits(
        current["content"] or "", arguments.get("edits") or [], arguments.get("append")
    )
    if isinstance(content, dict):
        return content

    input_data: dict[str, Any] = {"content": content, "wordCount": _word_count(content)}
    if "title" in arguments:
        input_data["title"] = arguments["title"]

    response = await graphql_call(
        _UPDATE_CHAPTER_CONTENT_MUTATION, {"id": chapter_id, "input": input_data}
    )
    if "error" in response:
        return response
    return _trim_content_echo(chapter_from_graphql(response["updateChapter"]))


_DELETE_CHAPTER_MUTATION = """
mutation DeleteChapter($id: ID!) { deleteChapter(id: $id) }
"""


async def handle_delete_chapter(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle delete_chapter tool call.

    Both expected_updated_at and title are mandatory, so a wrong ID or a stale
    read cannot delete a chapter.
    """
    chapter_id = arguments["chapter_id"]
    expected_updated_at = arguments.get("expected_updated_at")
    title = arguments.get("title")
    if not expected_updated_at or title is None:
        return {"error": "delete_chapter requires expected_updated_at and title"}

    current_response = await graphql_call(_GET_CHAPTER_FOR_DELETE_QUERY, {"id": chapter_id})
    if "error" in current_response:
        return current_response
    current = current_response.get("chapter")
    if current is None:
        return {"error": f"Chapter {chapter_id} not found"}

    conflict = _conflict({"updated_at": current["updatedAt"]}, expected_updated_at)
    if conflict:
        return conflict
    if current["title"] != title:
        return {
            "error": f"Title mismatch: chapter {chapter_id} is titled {current['title']!r}",
            "hint": "Check this is the chapter the user asked to delete before retrying.",
        }

    response = await graphql_call(_DELETE_CHAPTER_MUTATION, {"id": chapter_id})
    if "error" in response:
        return response
    return {"deleted": True, "chapter_id": chapter_id, "title": title}


async def handle_convert_chapter_spelling(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle convert_chapter_spelling tool call."""
    chapter_id = arguments["chapter_id"]
    return _trim_content_echo(
        await api_call(f"/chapters/{chapter_id}/convert-spelling", method="POST")
    )


# ── Books (Phase 6, MCP pass -- see
# archive/graphql-poc-proposal.md "Phase 6: Project + Series +
# Book") ─────────────────────────────────────────────────────────────────────

_BOOK_FIELDS = (
    "synopsis",
    "dedication",
    "series_id",
    "series_number",
    "asin",
    "isbn",
    "goodreads_id",
    "published_date",
    "publish_to_web",
    "age_rating",
    "genres",
)

# snake_case (MCP argument / REST field) -> camelCase (GraphQL input field).
# publish_to_web excluded -- merged separately below, same as the REST-era
# handler did, since it needs its own current-value-with-False-default logic.
_BOOK_FIELD_TO_GRAPHQL = {
    "synopsis": "synopsis",
    "dedication": "dedication",
    "series_id": "seriesId",
    "series_number": "seriesNumber",
    "asin": "asin",
    "isbn": "isbn",
    "goodreads_id": "goodreadsId",
    "published_date": "publishedDate",
    "age_rating": "ageRating",
    "genres": "genres",
}

_CREATE_BOOK_MUTATION = """
mutation CreateBook($input: BookCreateInput!) {
  createBook(input: $input) {
    id projectId seriesId seriesNumber seriesTitle title synopsis dedication
    coverImage coverImageThumbnail coverX coverY coverZoom wordCount asin isbn
    goodreadsId publishedDate publishToWeb ageRating genres createdAt updatedAt
  }
}
"""

_GET_BOOK_FOR_UPDATE_QUERY = """
query GetBookForUpdate($id: ID!) {
  book(id: $id) {
    title synopsis dedication seriesId seriesNumber asin isbn goodreadsId
    publishedDate publishToWeb ageRating genres updatedAt
  }
}
"""

_UPDATE_BOOK_MUTATION = """
mutation UpdateBook($id: ID!, $input: BookUpdateInput!) {
  updateBook(id: $id, input: $input) {
    id projectId seriesId seriesNumber seriesTitle title synopsis dedication
    coverImage coverImageThumbnail coverX coverY coverZoom wordCount asin isbn
    goodreadsId publishedDate publishToWeb ageRating genres createdAt updatedAt
  }
}
"""


async def handle_create_book(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle create_book tool call."""
    input_data: dict[str, Any] = {
        "projectId": arguments["project_id"],
        "title": arguments["title"],
    }
    for field, graphql_field in _BOOK_FIELD_TO_GRAPHQL.items():
        if arguments.get(field) is not None:
            input_data[graphql_field] = arguments[field]
    if arguments.get("publish_to_web") is not None:
        input_data["publishToWeb"] = arguments["publish_to_web"]
    response = await graphql_call(_CREATE_BOOK_MUTATION, {"input": input_data})
    if "error" in response:
        return response
    return book_from_graphql(response["createBook"])


async def handle_update_book(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle update_book tool call."""
    book_id = arguments["book_id"]

    current_response = await graphql_call(_GET_BOOK_FOR_UPDATE_QUERY, {"id": book_id})
    if "error" in current_response:
        return current_response
    current = current_response.get("book")
    if current is None:
        return {"error": f"Book {book_id} not found"}

    # book_from_graphql expects the full Book shape (id, projectId, etc.) --
    # _conflict only reads updated_at, so build just enough of that shape
    # rather than pulling in fields this query doesn't fetch.
    conflict = _conflict({"updated_at": current["updatedAt"]}, arguments.get("expected_updated_at"))
    if conflict:
        return conflict

    # updateBook's resolver (api/graphql_app/resolvers.py) always overwrites
    # title/synopsis/dedication/asin/isbn/goodreadsId/publishedDate/
    # ageRating/genres (even to null), matching REST's update_book exactly --
    # so unspecified fields must be explicitly re-sent from current, same as
    # the REST-era handler did. wordCount/coverImage/coverX/Y/Zoom are absent
    # from BookUpdateInput entirely (cover management stays REST-only, word
    # count is derived from chapters) -- no need to merge-and-resend them,
    # the resolver never touches them regardless of what's sent.
    input_data: dict[str, Any] = {
        "title": arguments.get("title", current.get("title")),
        "publishToWeb": arguments.get("publish_to_web", current.get("publishToWeb", False)),
    }
    for field, graphql_field in _BOOK_FIELD_TO_GRAPHQL.items():
        input_data[graphql_field] = arguments.get(field, current.get(graphql_field))

    response = await graphql_call(_UPDATE_BOOK_MUTATION, {"id": book_id, "input": input_data})
    if "error" in response:
        return response
    return book_from_graphql(response["updateBook"])


# ── Lore ───────────────────────────────────────────────────────────────────────
#
# create_lore_folder, create_lore_document, update_lore_document,
# archive/unarchive_lore_document migrated to GraphQL (Phase 4 --
# archive/graphql-poc-proposal.md). create_lore_documents_batch
# (bulk import) and convert_lore_document_spelling (utility action, not a
# mutation in the usual sense) stay on REST -- explicitly out of scope,
# same reasoning as when Phase 2's mutations were first scoped.

_CREATE_LORE_FOLDER_MUTATION = """
mutation CreateLoreFolder($input: LoreFolderCreateInput!) {
  createLoreFolder(input: $input) {
    id projectId name parentFolderId position createdAt updatedAt
  }
}
"""

_CREATE_LORE_DOCUMENT_MUTATION = """
mutation CreateLoreDocument($input: LoreDocumentCreateInput!) {
  createLoreDocument(input: $input) {
    id projectId folderId title content position isArchived createdAt updatedAt
  }
}
"""

_GET_LORE_DOCUMENT_FOR_UPDATE_QUERY = """
query GetLoreDocumentForUpdate($id: ID!) {
  loreDocument(id: $id) {
    id projectId folderId title content position isArchived createdAt updatedAt
  }
}
"""

_UPDATE_LORE_DOCUMENT_MUTATION = """
mutation UpdateLoreDocument($id: ID!, $input: LoreDocumentUpdateInput!) {
  updateLoreDocument(id: $id, input: $input) {
    id projectId folderId title content position isArchived createdAt updatedAt
  }
}
"""

_ARCHIVE_LORE_DOCUMENT_MUTATION = """
mutation ArchiveLoreDocument($id: ID!) {
  archiveLoreDocument(id: $id) {
    id projectId folderId title content position isArchived createdAt updatedAt
  }
}
"""

_UNARCHIVE_LORE_DOCUMENT_MUTATION = """
mutation UnarchiveLoreDocument($id: ID!) {
  unarchiveLoreDocument(id: $id) {
    id projectId folderId title content position isArchived createdAt updatedAt
  }
}
"""


async def handle_create_lore_folder(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle create_lore_folder tool call."""
    input_data: dict[str, Any] = {
        "projectId": arguments["project_id"],
        "name": arguments["name"],
    }
    if arguments.get("parent_folder_id") is not None:
        input_data["parentFolderId"] = arguments["parent_folder_id"]
    response = await graphql_call(_CREATE_LORE_FOLDER_MUTATION, {"input": input_data})
    if "error" in response:
        return response
    return lore_folder_from_graphql(response["createLoreFolder"])


async def handle_create_lore_document(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle create_lore_document tool call."""
    input_data: dict[str, Any] = {
        "projectId": arguments["project_id"],
        "title": arguments["title"],
        "content": arguments.get("content") or "",
    }
    if arguments.get("folder_id") is not None:
        input_data["folderId"] = arguments["folder_id"]
    response = await graphql_call(_CREATE_LORE_DOCUMENT_MUTATION, {"input": input_data})
    if "error" in response:
        return response
    return _trim_content_echo(lore_document_from_graphql(response["createLoreDocument"]))


async def handle_create_lore_documents_batch(
    arguments: dict[str, Any],
) -> dict[str, Any] | list[Any]:
    """Handle create_lore_documents_batch tool call."""
    project_id = arguments["project_id"]
    documents = arguments["documents"]
    if not documents:
        return {"error": "documents must be a non-empty list"}

    payload = [
        {
            "project_id": project_id,
            "title": doc["title"],
            "content": doc.get("content") or "",
            "folder_id": doc.get("folder_id"),
        }
        for doc in documents
    ]
    result = await api_call("/lore-documents/batch", params=payload, method="POST")
    if isinstance(result, list):
        return [_trim_content_echo(item) for item in result]
    return result


async def handle_update_lore_document(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle update_lore_document tool call."""
    document_id = arguments["document_id"]

    current_response = await graphql_call(_GET_LORE_DOCUMENT_FOR_UPDATE_QUERY, {"id": document_id})
    if "error" in current_response:
        return current_response
    if current_response.get("loreDocument") is None:
        return {"error": f"Lore document {document_id} not found"}
    current = lore_document_from_graphql(current_response["loreDocument"])

    conflict = _conflict(current, arguments.get("expected_updated_at"))
    if conflict:
        return conflict

    input_data: dict[str, Any] = {}
    for field, graphql_field in (
        ("title", "title"),
        ("content", "content"),
        ("folder_id", "folderId"),
    ):
        if field in arguments:
            input_data[graphql_field] = arguments[field]
    if not input_data:
        return {"error": "Nothing to update: provide title, content, and/or folder_id"}

    response = await graphql_call(
        _UPDATE_LORE_DOCUMENT_MUTATION, {"id": document_id, "input": input_data}
    )
    if "error" in response:
        return response
    return _trim_content_echo(lore_document_from_graphql(response["updateLoreDocument"]))


async def handle_edit_lore_document(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle edit_lore_document tool call (exact-match edits instead of a full rewrite)."""
    document_id = arguments["document_id"]

    current_response = await graphql_call(_GET_LORE_DOCUMENT_FOR_UPDATE_QUERY, {"id": document_id})
    if "error" in current_response:
        return current_response
    if current_response.get("loreDocument") is None:
        return {"error": f"Lore document {document_id} not found"}
    current = lore_document_from_graphql(current_response["loreDocument"])

    conflict = _conflict(current, arguments.get("expected_updated_at"))
    if conflict:
        return conflict

    content = _apply_edits(
        current.get("content") or "", arguments.get("edits") or [], arguments.get("append")
    )
    if isinstance(content, dict):
        return content

    input_data: dict[str, Any] = {"content": content}
    if "title" in arguments:
        input_data["title"] = arguments["title"]

    response = await graphql_call(
        _UPDATE_LORE_DOCUMENT_MUTATION, {"id": document_id, "input": input_data}
    )
    if "error" in response:
        return response
    return _trim_content_echo(lore_document_from_graphql(response["updateLoreDocument"]))


async def handle_convert_lore_document_spelling(
    arguments: dict[str, Any],
) -> dict[str, Any] | list[Any]:
    """Handle convert_lore_document_spelling tool call."""
    document_id = arguments["document_id"]
    return _trim_content_echo(
        await api_call(f"/lore-documents/{document_id}/convert-spelling", method="POST")
    )


async def handle_archive_lore_document(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle archive_lore_document tool call."""
    document_id = arguments["document_id"]
    response = await graphql_call(_ARCHIVE_LORE_DOCUMENT_MUTATION, {"id": document_id})
    if "error" in response:
        return response
    return _trim_content_echo(lore_document_from_graphql(response["archiveLoreDocument"]))


async def handle_unarchive_lore_document(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle unarchive_lore_document tool call."""
    document_id = arguments["document_id"]
    response = await graphql_call(_UNARCHIVE_LORE_DOCUMENT_MUTATION, {"id": document_id})
    if "error" in response:
        return response
    return _trim_content_echo(lore_document_from_graphql(response["unarchiveLoreDocument"]))


# ── Characters (Phase 7 -- see archive/graphql-poc-proposal.md
# "Phase 7: Character") ─────────────────────────────────────────────────────

# americanSpellingsCount included here (unlike characters.py's list/get
# queries) -- REST's create_character/update_character responses always
# compute it, and update_character's tool description explicitly promises
# it, so this is the one place a single extra LanguageTool call per
# mutation is expected REST behavior, not an accidental N+1.
_CHARACTER_MUTATION_FIELDS_GQL = (
    "id projectId name aliases description skipInCharacterFinder isFavourite "
    "portraitImage portraitX portraitY portraitZoom americanSpellingsCount "
    "createdAt updatedAt"
)

_CREATE_CHARACTER_MUTATION = f"""
mutation CreateCharacter($input: CharacterCreateInput!) {{
  createCharacter(input: $input) {{ {_CHARACTER_MUTATION_FIELDS_GQL} }}
}}
"""

_GET_CHARACTER_FOR_UPDATE_QUERY = """
query GetCharacterForUpdate($id: ID!) {
  character(id: $id) {
    name aliases description skipInCharacterFinder isFavourite updatedAt
  }
}
"""

_UPDATE_CHARACTER_MUTATION = f"""
mutation UpdateCharacter($id: ID!, $input: CharacterUpdateInput!) {{
  updateCharacter(id: $id, input: $input) {{ {_CHARACTER_MUTATION_FIELDS_GQL} }}
}}
"""


_ADD_CHARACTER_TO_BOOK_MUTATION = """
mutation AddCharacterToBook($bookId: ID!, $input: AddCharacterToBookInput!) {
  addCharacterToBook(bookId: $bookId, input: $input) { id }
}
"""


async def handle_create_character(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle create_character tool call."""
    input_data = {
        "projectId": arguments["project_id"],
        "name": arguments["name"],
        "description": arguments.get("description") or "",
        "aliases": arguments.get("aliases"),
    }
    response = await graphql_call(_CREATE_CHARACTER_MUTATION, {"input": input_data})
    if "error" in response:
        return response
    result: dict[str, Any] = character_from_graphql(response["createCharacter"])

    # Optionally link the new character to a book so it appears there.
    book_id = arguments.get("book_id")
    if book_id is not None:
        link = await graphql_call(
            _ADD_CHARACTER_TO_BOOK_MUTATION,
            {"bookId": book_id, "input": {"characterId": result["id"], "role": "character"}},
        )
        if "error" in link:
            result = {**result, "book_link_warning": link["error"]}
    return result


async def handle_create_characters_batch(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle create_characters_batch tool call."""
    project_id = arguments["project_id"]
    characters = arguments["characters"]
    if not characters:
        return {"error": "characters must be a non-empty list"}

    payload = [
        {
            "project_id": project_id,
            "name": character["name"],
            "description": character.get("description") or "",
            "aliases": character.get("aliases"),
        }
        for character in characters
    ]
    return await api_call("/characters/batch", params=payload, method="POST")


async def handle_update_character(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle update_character tool call."""
    character_id = arguments["character_id"]

    current_response = await graphql_call(_GET_CHARACTER_FOR_UPDATE_QUERY, {"id": character_id})
    if "error" in current_response:
        return current_response
    current = current_response.get("character")
    if current is None:
        return {"error": f"Character {character_id} not found"}

    conflict = _conflict({"updated_at": current["updatedAt"]}, arguments.get("expected_updated_at"))
    if conflict:
        return conflict

    # updateCharacter's resolver (api/graphql_app/resolvers.py) always
    # overwrites name/aliases/description/skipInCharacterFinder/
    # isFavourite (even to null/false) -- this tool doesn't expose
    # skipInCharacterFinder/isFavourite as arguments at all, so both must
    # be explicitly re-sent from `current` to *preserve* them; omitting
    # them would hit CharacterUpdateInput's `Boolean = false` SDL default
    # and silently reset them on every call. portraitX/Y/Zoom have no
    # such default (skip-if-none in the resolver) and aren't exposed
    # here either, so they're safe to leave out entirely -- unlike Book's
    # word_count/cover fields, this one genuinely needs the resend.
    input_data = {
        "name": arguments.get("name", current.get("name")),
        "aliases": arguments.get("aliases", current.get("aliases")),
        "description": arguments.get("description", current.get("description")),
        "skipInCharacterFinder": current["skipInCharacterFinder"],
        "isFavourite": current["isFavourite"],
    }
    response = await graphql_call(
        _UPDATE_CHARACTER_MUTATION, {"id": character_id, "input": input_data}
    )
    if "error" in response:
        return response
    return character_from_graphql(response["updateCharacter"])


async def handle_convert_character_spelling(
    arguments: dict[str, Any],
) -> dict[str, Any] | list[Any]:
    """Handle convert_character_spelling tool call."""
    character_id = arguments["character_id"]
    return await api_call(f"/characters/{character_id}/convert-spelling", method="POST")
