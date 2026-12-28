"""Simple tool handlers for Novel Codex MCP Server."""

from typing import Any

from ..utils import (
    api_call,
    book_character_from_graphql,
    book_from_graphql,
    chapter_character_from_graphql,
    chapter_from_graphql,
    chapter_summary_from_graphql,
    graphql_call,
    lore_search_result_from_graphql,
    project_from_graphql,
)

# get_lore_tree/list_lore_folders mirror REST's recursive folder-tree
# endpoints (api/services/lore_search.py's build_folder_path,
# api/routes/lore_folders.py's 3-level selectinload, both genuinely
# unbounded/deep in a way a GraphQL query can't express the way a
# recursive Python function can), but this project's real data never
# goes past 2 levels in practice (see the benchmark data earlier in this
# doc). Both go 3 levels of subfolders deep -- one level of headroom past
# the actual real depth, not infinite. Documented here rather than
# silently assumed sufficient.
#
# list_lore_folders' own tool description ("list all lore folders") is
# thin next to get_lore_tree's ("use this FIRST", paths + counts, lighter
# payload) and browse_lore_folder's explicit step-two role -- it looks
# functionally superseded. Migrated anyway rather than left on REST:
# keeping it on GraphQL costs nothing once written and tested, and
# whether it's actually used is a question about the tool itself, not
# about which transport backs it -- reverting it to "investigate later"
# would have discarded working, verified code for no benefit. See the
# doc's open questions for the actual usage investigation, tracked
# separately from this migration.

_LIST_LORE_FOLDERS_QUERY = """
query ListLoreFolders($projectId: ID!) {
  loreFolders(projectId: $projectId) {
    id projectId name parentFolderId position createdAt updatedAt
    documents { id projectId folderId title contentPreview position isArchived createdAt updatedAt }
    subfolders {
      id projectId name parentFolderId position createdAt updatedAt
      documents { id projectId folderId title contentPreview position isArchived createdAt updatedAt }
      subfolders {
        id projectId name parentFolderId position createdAt updatedAt
        documents { id projectId folderId title contentPreview position isArchived createdAt updatedAt }
      }
    }
  }
}
"""

_GET_LORE_TREE_QUERY = """
query GetLoreTree($projectId: ID!) {
  loreFolders(projectId: $projectId) {
    id name path documentCount
    subfolders {
      id name path documentCount
      subfolders {
        id name path documentCount
        subfolders { id name path documentCount }
      }
    }
  }
  loreDocuments(projectId: $projectId) {
    id title folderId
  }
}
"""

_BROWSE_FOLDER_QUERY = """
query BrowseLoreFolder($id: ID!) {
  loreFolder(id: $id) {
    id name path
    subfolders { id name documentCount }
    documents { id title contentPreview }
  }
}
"""

_SEARCH_LORE_TEXT_QUERY = """
query SearchLoreText($projectId: ID!, $query: String!, $limit: Int) {
  searchLore(projectId: $projectId, query: $query, limit: $limit) {
    documentId title folderPath fullPath titleMatch contentSnippets updatedAt
  }
}
"""

# Project + Book (Phase 6, MCP pass -- see
# archive/graphql-poc-proposal.md "Phase 6: Project + Series +
# Book"). Field list matches book_from_graphql (utils.py) exactly.
_BOOK_FIELDS_GQL = (
    "id projectId seriesId seriesNumber seriesTitle title synopsis dedication "
    "coverImage coverImageThumbnail coverX coverY coverZoom wordCount asin isbn "
    "goodreadsId publishedDate publishToWeb ageRating genres createdAt updatedAt"
)

_LIST_PROJECTS_QUERY = "query ListProjects { projects { id title description createdAt } }"

_LIST_BOOKS_QUERY = f"""
query ListBooks($projectId: ID, $limit: Int) {{
  books(projectId: $projectId, limit: $limit) {{ {_BOOK_FIELDS_GQL} }}
}}
"""

_GET_BOOK_QUERY = f"""
query GetBook($id: ID!) {{
  book(id: $id) {{ {_BOOK_FIELDS_GQL} }}
}}
"""

# Project + Series + Book + Character + Act + Chapter (Phase 9 -- see
# archive/graphql-poc-proposal.md "Phase 9: Chapter").
_CHAPTER_SUMMARY_FIELDS_GQL = (
    "id bookId sequence title contentPreview wordCount createdAt updatedAt"
)
_CHAPTER_FIELDS_GQL = "id bookId sequence title content wordCount createdAt updatedAt"

_LIST_CHAPTERS_QUERY = f"""
query ListChapters($bookId: ID, $limit: Int) {{
  chapters(bookId: $bookId, limit: $limit) {{ {_CHAPTER_SUMMARY_FIELDS_GQL} }}
}}
"""

_GET_CHAPTER_QUERY = f"""
query GetChapter($id: ID!) {{
  chapter(id: $id) {{ {_CHAPTER_FIELDS_GQL} }}
}}
"""

# Phase 10 -- see archive/graphql-poc-proposal.md "Phase 10:
# Book/Chapter Character relationships". get_book_characters uses the
# real, live bookCharacters query (routes/books.py's book-scoped
# endpoint, not the dead generic /book-characters/* router).
_GET_BOOK_CHARACTERS_QUERY = """
query GetBookCharacters($bookId: ID!) {
  bookCharacters(bookId: $bookId) { id bookId characterId role notes createdAt }
}
"""

_GET_CHAPTER_CHARACTERS_QUERY = """
query GetChapterCharacters($chapterId: ID!) {
  chapterCharacters(chapterId: $chapterId) { id chapterId characterId notes createdAt }
}
"""


def _map_folder_with_documents(folder: dict[str, Any]) -> dict[str, Any]:
    """Recursive REST-shaped mapping for list_lore_folders -- matches
    LoreFolderResponse's nested subfolders/documents shape."""
    return {
        "id": int(folder["id"]),
        "project_id": int(folder["projectId"]),
        "name": folder["name"],
        "parent_folder_id": (
            int(folder["parentFolderId"]) if folder.get("parentFolderId") is not None else None
        ),
        "position": folder.get("position"),
        "created_at": folder["createdAt"],
        "updated_at": folder["updatedAt"],
        "documents": [
            {
                "id": int(doc["id"]),
                "project_id": int(doc["projectId"]),
                "folder_id": int(doc["folderId"]) if doc.get("folderId") is not None else None,
                "title": doc["title"],
                "content_preview": doc.get("contentPreview"),
                "position": doc.get("position"),
                "is_archived": doc["isArchived"],
                "created_at": doc["createdAt"],
                "updated_at": doc["updatedAt"],
            }
            for doc in folder.get("documents", [])
        ],
        "subfolders": [_map_folder_with_documents(sf) for sf in folder.get("subfolders", [])],
    }


def _map_tree_folder(folder: dict[str, Any]) -> dict[str, Any]:
    """Recursive REST-shaped mapping for get_lore_tree -- matches
    LoreFolderTreeNode's lightweight (counts, not full documents) shape."""
    return {
        "id": int(folder["id"]),
        "name": folder["name"],
        "path": folder["path"],
        "document_count": folder["documentCount"],
        "subfolders": [_map_tree_folder(sf) for sf in folder.get("subfolders", [])],
    }


async def _handle_list_lore_folders(project_id: int) -> dict[str, Any] | list[Any]:
    response = await graphql_call(_LIST_LORE_FOLDERS_QUERY, {"projectId": project_id})
    if "error" in response:
        return response
    return [_map_folder_with_documents(folder) for folder in response["loreFolders"]]


async def _handle_get_lore_tree(project_id: int) -> dict[str, Any] | list[Any]:
    response = await graphql_call(_GET_LORE_TREE_QUERY, {"projectId": project_id})
    if "error" in response:
        return response
    root_documents = [
        {"id": int(doc["id"]), "title": doc["title"], "path": f"/{doc['title']}"}
        for doc in response["loreDocuments"]
        if doc.get("folderId") is None
    ]
    return {
        "project_id": project_id,
        "root_folders": [_map_tree_folder(folder) for folder in response["loreFolders"]],
        "root_documents": root_documents,
    }


async def _handle_browse_lore_folder(folder_id: int) -> dict[str, Any] | list[Any]:
    response = await graphql_call(_BROWSE_FOLDER_QUERY, {"id": folder_id})
    if "error" in response:
        return response
    folder = response.get("loreFolder")
    if folder is None:
        return {"error": "Folder not found"}
    return {
        "folder_id": int(folder["id"]),
        "folder_name": folder["name"],
        "folder_path": folder["path"],
        "subfolders": [
            {"id": int(sf["id"]), "name": sf["name"], "document_count": sf["documentCount"]}
            for sf in folder["subfolders"]
        ],
        "documents": [
            {
                "id": int(doc["id"]),
                "title": doc["title"],
                "content_preview": doc.get("contentPreview"),
            }
            for doc in folder["documents"]
        ],
    }


async def _handle_search_lore_text(
    project_id: int, query: str, limit: int
) -> dict[str, Any] | list[Any]:
    response = await graphql_call(
        _SEARCH_LORE_TEXT_QUERY, {"projectId": project_id, "query": query, "limit": limit}
    )
    if "error" in response:
        return response
    return [lore_search_result_from_graphql(result) for result in response["searchLore"]]


async def _handle_list_projects() -> dict[str, Any] | list[Any]:
    response = await graphql_call(_LIST_PROJECTS_QUERY)
    if "error" in response:
        return response
    return [project_from_graphql(project) for project in response["projects"]]


async def _handle_list_books(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    variables: dict[str, Any] = {"limit": arguments.get("limit", 50)}
    if "project_id" in arguments:
        variables["projectId"] = arguments["project_id"]
    response = await graphql_call(_LIST_BOOKS_QUERY, variables)
    if "error" in response:
        return response
    return [book_from_graphql(book) for book in response["books"]]


async def _handle_get_book_details(book_id: int) -> dict[str, Any] | list[Any]:
    response = await graphql_call(_GET_BOOK_QUERY, {"id": book_id})
    if "error" in response:
        return response
    book = response.get("book")
    if book is None:
        return {"error": f"Book {book_id} not found"}
    return book_from_graphql(book)


async def _handle_list_chapters(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    variables: dict[str, Any] = {"limit": arguments.get("limit", 50)}
    if "book_id" in arguments:
        variables["bookId"] = arguments["book_id"]
    response = await graphql_call(_LIST_CHAPTERS_QUERY, variables)
    if "error" in response:
        return response
    return [chapter_summary_from_graphql(chapter) for chapter in response["chapters"]]


async def _handle_get_chapter_content(
    chapter_id: int, include_content: bool
) -> dict[str, Any] | list[Any]:
    response = await graphql_call(_GET_CHAPTER_QUERY, {"id": chapter_id})
    if "error" in response:
        return response
    chapter = response.get("chapter")
    if chapter is None:
        return {"error": f"Chapter {chapter_id} not found"}
    result = chapter_from_graphql(chapter)
    if not include_content:
        # Matches REST's read_chapter exactly: fetches the full row either
        # way, then nulls the field for the response rather than never
        # selecting it -- same behavior, not a regression.
        result["content"] = None
    return result


async def _handle_get_book_characters(book_id: int) -> dict[str, Any] | list[Any]:
    response = await graphql_call(_GET_BOOK_CHARACTERS_QUERY, {"bookId": book_id})
    if "error" in response:
        return response
    return [book_character_from_graphql(link) for link in response["bookCharacters"]]


async def _handle_get_chapter_characters(chapter_id: int) -> dict[str, Any] | list[Any]:
    response = await graphql_call(_GET_CHAPTER_CHARACTERS_QUERY, {"chapterId": chapter_id})
    if "error" in response:
        return response
    return [chapter_character_from_graphql(link) for link in response["chapterCharacters"]]


async def handle_simple_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle simple tool calls that don't need special processing."""
    handlers = {
        "get_book_details": lambda: _handle_get_book_details(arguments["book_id"]),
        "get_chapter_characters": lambda: _handle_get_chapter_characters(arguments["chapter_id"]),
        "get_book_characters": lambda: _handle_get_book_characters(arguments["book_id"]),
        "list_lore_folders": lambda: _handle_list_lore_folders(arguments["project_id"]),
        "get_lore_tree": lambda: _handle_get_lore_tree(arguments["project_id"]),
        "browse_lore_folder": lambda: _handle_browse_lore_folder(arguments["folder_id"]),
        "list_projects": lambda: _handle_list_projects(),
        "check_chapter_spelling": lambda: api_call(
            f"/chapters/{arguments['chapter_id']}/spelling-check"
        ),
        "check_lore_document_spelling": lambda: api_call(
            f"/lore-documents/{arguments['document_id']}/spelling-check"
        ),
        "check_character_spelling": lambda: api_call(
            f"/characters/{arguments['character_id']}/spelling-check"
        ),
    }

    if name == "list_books":
        return await _handle_list_books(arguments)
    elif name == "list_chapters":
        return await _handle_list_chapters(arguments)
    elif name == "get_chapter_content":
        return await _handle_get_chapter_content(
            arguments["chapter_id"], arguments.get("include_content", True)
        )
    elif name == "search_lore_text":
        return await _handle_search_lore_text(
            arguments["project_id"], arguments["query"], arguments.get("limit", 20)
        )
    elif name == "find_characters_in_text":
        return await api_call(
            "/character-finder/find",
            params={"text": arguments["text"], "project_id": arguments["project_id"]},
            method="POST",
        )
    elif name in handlers:
        return await handlers[name]()

    return {"error": f"Unknown tool: {name}"}
