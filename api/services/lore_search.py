"""Shared lore search/path-building helpers.

Used to be REST routes (GET /lore/tree, /lore/search, /lore/browse/{id}) --
all three were retired once the frontend and MCP fully migrated Lore to
GraphQL (archive/graphql-poc-proposal.md). build_folder_path and
search_lore_content stay as plain functions rather than being deleted
outright: api/graphql_app/resolvers.py imports and calls both directly
(LoreFolder.path and the searchLore query respectively), reusing this
logic rather than reimplementing it -- removing the FastAPI route
decorator, not the function.
"""

from models import LoreDocument, LoreFolder
from sqlalchemy import or_
from sqlalchemy.orm import Session


def build_folder_path(folder_id: int | None, db: Session) -> str:
    """Build a path string like /worldbuilding/locations/cities from a folder_id."""
    if folder_id is None:
        return "/"

    path_parts = []
    current_folder_id = folder_id

    # Walk up the tree to root
    while current_folder_id is not None:
        folder = db.query(LoreFolder).filter(LoreFolder.id == current_folder_id).first()
        if folder is None:
            break
        path_parts.insert(0, folder.name)
        current_folder_id = folder.parent_folder_id

    return "/" + "/".join(path_parts) if path_parts else "/"


def search_lore_content(
    project_id: int,
    db: Session,
    query: str,
    limit: int = 20,
) -> list[dict]:
    """
    Fuzzy search within lore document content and titles.
    Splits the query into individual words and searches for documents containing any of them.
    Returns documents ranked by relevance (number of matching words).

    Example: query="magic system" returns documents containing "magic" OR "system"
    Example: query="Xuelong Chinese helicopter ship" returns documents containing any of those words
    """
    # Split query into individual words and filter out very short ones
    search_terms = [term.strip().lower() for term in query.split() if len(term.strip()) > 2]

    if not search_terms:
        # If no valid search terms, fall back to original query
        search_terms = [query.lower()]

    # Build OR conditions for each term in title or content
    conditions = []
    for term in search_terms:
        pattern = f"%{term}%"
        conditions.append(
            or_(
                LoreDocument.title.ilike(pattern),
                LoreDocument.content.ilike(pattern),
            )
        )

    # Get all documents matching any of the search terms
    documents = (
        db.query(LoreDocument)
        .filter(
            LoreDocument.project_id == project_id,
            LoreDocument.is_archived.is_(False),
            or_(*conditions),
        )
        .all()
    )

    # Score and sort documents by relevance
    scored_docs = []
    for doc in documents:
        content_lower = doc.content.lower() if doc.content else ""
        title_lower = doc.title.lower()

        # Count how many search terms match
        title_matches = sum(1 for term in search_terms if term in title_lower)
        content_matches = sum(1 for term in search_terms if term in content_lower)

        # Calculate relevance score (title matches worth more)
        score = (title_matches * 3) + content_matches

        scored_docs.append((doc, score, title_matches > 0))

    # Sort by score (descending) and limit results
    scored_docs.sort(key=lambda x: x[1], reverse=True)
    scored_docs = scored_docs[:limit]

    results = []
    for doc, _score, title_match in scored_docs:
        # Build folder path
        folder_path = build_folder_path(doc.folder_id, db)
        full_path = f"{folder_path}{doc.title}"

        # Find context snippets for each matching term
        snippets = []
        if doc.content:
            content_lower = doc.content.lower()
            seen_positions = set()

            # Find snippets for each search term
            for term in search_terms:
                if term not in content_lower:
                    continue

                index = 0
                # Find up to 2 occurrences per term
                for _ in range(2):
                    pos = content_lower.find(term, index)
                    if pos == -1:
                        break

                    # Skip if we already have a snippet near this position
                    if any(abs(pos - seen_pos) < 100 for seen_pos in seen_positions):
                        index = pos + len(term)
                        continue

                    seen_positions.add(pos)

                    # Extract context (100 chars before/after)
                    start = max(0, pos - 100)
                    end = min(len(doc.content), pos + len(term) + 100)
                    snippet = doc.content[start:end]

                    # Add ellipsis if not at edges
                    if start > 0:
                        snippet = "..." + snippet
                    if end < len(doc.content):
                        snippet = snippet + "..."

                    snippets.append(snippet)
                    index = pos + len(term)

                    # Limit total snippets
                    if len(snippets) >= 4:
                        break

                if len(snippets) >= 4:
                    break

        results.append(
            {
                "document_id": doc.id,
                "title": doc.title,
                "folder_path": folder_path,
                "full_path": full_path,
                "title_match": title_match,
                "content_snippets": snippets[:4],  # Limit to 4 snippets max
                "updated_at": doc.updated_at,
            }
        )

    return results
