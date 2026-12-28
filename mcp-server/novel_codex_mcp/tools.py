"""Tool definitions for Novel Codex MCP Server, organized by category."""

from mcp.types import Tool

# Common parameter descriptions
PROJECT_ID_TO_SEARCH = "The project ID to search within (required)"
NUM_RESULTS_TO_SKIP_FOR_PAGINATION = "Number of results to skip for pagination"
MAX_NUM_RESULTS = "Maximum number of results to return (default: 20, max: 100)"


def get_tools() -> list[Tool]:
    """
    Return all available tools, organized by category and sorted alphabetically within each category.

    Categories:
    - Projects (foundational)
    - Series
    - Books
    - Chapters
    - Characters
    - Lore
    - Utilities
    """
    return [
        # ============ PROJECTS ============
        Tool(
            name="list_projects",
            description="List all writing projects. Each project contains books, characters, and lore. Use this to discover available project IDs.",
            input_schema={
                "type": "object",
                "properties": {},
            },
        ),
        # ============ SERIES ============
        Tool(
            name="search_series_by_title",
            description="Search for series by title. Returns series information including books within each series.",
            input_schema={
                "type": "object",
                "properties": {
                    "project_id": {
                        "type": "integer",
                        "description": PROJECT_ID_TO_SEARCH,
                    },
                    "title_query": {
                        "type": "string",
                        "description": "The title or partial title of the series to search for",
                    },
                    "skip": {
                        "type": "integer",
                        "description": NUM_RESULTS_TO_SKIP_FOR_PAGINATION,
                        "default": 0,
                    },
                    "limit": {
                        "type": "integer",
                        "description": MAX_NUM_RESULTS,
                        "default": 20,
                    },
                    "fields": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Specific fields to return (e.g., ['id', 'title', 'description'])",
                    },
                },
                "required": ["project_id", "title_query"],
            },
        ),
        # ============ BOOKS ============
        Tool(
            name="get_book_characters",
            description="Get all characters associated with a specific book, including their roles and importance. Useful for understanding the cast of a book.",
            input_schema={
                "type": "object",
                "properties": {
                    "book_id": {
                        "type": "integer",
                        "description": "The ID of the book",
                    },
                },
                "required": ["book_id"],
            },
        ),
        Tool(
            name="get_book_details",
            description="Get detailed information about a specific book including title, synopsis, word count, series info, and metadata (ISBN, ASIN, Goodreads ID, published date).",
            input_schema={
                "type": "object",
                "properties": {
                    "book_id": {
                        "type": "integer",
                        "description": "The ID of the book to retrieve",
                    },
                },
                "required": ["book_id"],
            },
        ),
        Tool(
            name="list_books",
            description="List all books in a project, optionally filtered by project. Returns book titles, synopsis, word counts, series information, and metadata (ISBN, ASIN, Goodreads ID, published date).",
            input_schema={
                "type": "object",
                "properties": {
                    "project_id": {
                        "type": "integer",
                        "description": "Filter books by project ID (optional)",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of results (default: 100)",
                        "default": 100,
                    },
                },
            },
        ),
        Tool(
            name="search_books_by_title",
            description="Search for books by title. Returns book titles, synopsis, word counts, series information, and metadata (ISBN, ASIN, Goodreads ID, published date).",
            input_schema={
                "type": "object",
                "properties": {
                    "project_id": {
                        "type": "integer",
                        "description": PROJECT_ID_TO_SEARCH,
                    },
                    "title_query": {
                        "type": "string",
                        "description": "The title or partial title of the book to search for",
                    },
                    "skip": {
                        "type": "integer",
                        "description": NUM_RESULTS_TO_SKIP_FOR_PAGINATION,
                        "default": 0,
                    },
                    "limit": {
                        "type": "integer",
                        "description": MAX_NUM_RESULTS,
                        "default": 20,
                    },
                    "fields": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Specific fields to return (e.g., ['id', 'title', 'synopsis', 'isbn', 'asin', 'goodreads_id', 'published_date'])",
                    },
                },
                "required": ["project_id", "title_query"],
            },
        ),
        # ============ CHAPTERS ============
        Tool(
            name="get_chapter_characters",
            description="Get all characters associated with a specific chapter. Useful for understanding which characters appear in a given chapter.",
            input_schema={
                "type": "object",
                "properties": {
                    "chapter_id": {
                        "type": "integer",
                        "description": "The ID of the chapter",
                    },
                },
                "required": ["chapter_id"],
            },
        ),
        Tool(
            name="get_chapter_content",
            description="Get chapter content (typically 2000-10000 tokens for full content, 50-100 tokens for metadata only). Use include_content=false to get just metadata (title, word count, sequence). Use list_chapters first to browse available chapters efficiently.",
            input_schema={
                "type": "object",
                "properties": {
                    "chapter_id": {
                        "type": "integer",
                        "description": "The ID of the chapter to retrieve",
                    },
                    "include_content": {
                        "type": "boolean",
                        "description": "Whether to include full content (default: true). Set to false for metadata only.",
                        "default": True,
                    },
                },
                "required": ["chapter_id"],
            },
        ),
        Tool(
            name="get_chapters_batch",
            description="Retrieve multiple chapters in one call. More efficient than multiple individual requests. Returns chapter metadata and optionally full content.",
            input_schema={
                "type": "object",
                "properties": {
                    "chapter_ids": {
                        "type": "string",
                        "description": "Comma-separated chapter IDs (e.g., '1,2,3')",
                    },
                    "include_content": {
                        "type": "boolean",
                        "description": "Include full chapter content (default: true)",
                        "default": True,
                    },
                },
                "required": ["chapter_ids"],
            },
        ),
        Tool(
            name="list_chapters",
            description="List chapters in a book (typically 30-80 tokens per chapter with previews). Returns chapter titles, sequences, word counts, and content previews. Does not return full chapter content for performance.",
            input_schema={
                "type": "object",
                "properties": {
                    "book_id": {
                        "type": "integer",
                        "description": "Filter chapters by book ID (optional)",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of results (default: 50)",
                        "default": 50,
                    },
                },
            },
        ),
        Tool(
            name="search_chapter_content",
            description="Search for text or regex patterns within chapter content and return matching paragraphs with context. MUCH more efficient than loading full chapters. Use this to find character mentions, check consistency, or locate specific text. Returns snippets with surrounding context and chapter metadata.",
            input_schema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Text or regex pattern to search for (e.g., character name, phrase)",
                    },
                    "project_id": {
                        "type": "integer",
                        "description": "Filter search to a specific project (optional)",
                    },
                    "book_id": {
                        "type": "integer",
                        "description": "Filter search to a specific book (optional)",
                    },
                    "use_regex": {
                        "type": "boolean",
                        "description": "Treat query as regex pattern (default: false)",
                        "default": False,
                    },
                    "return_lines": {
                        "type": "boolean",
                        "description": "Return line numbers instead of snippets (default: false)",
                        "default": False,
                    },
                    "context_chars": {
                        "type": "integer",
                        "description": "Characters of context to show around each match (default: 200)",
                        "default": 200,
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of matches to return (default: 50)",
                        "default": 50,
                    },
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="search_chapters_by_title",
            description="Search for chapters by title within a specific book or project. Returns chapter titles, sequences, word counts, and content previews.",
            input_schema={
                "type": "object",
                "properties": {
                    "project_id": {
                        "type": "integer",
                        "description": "The project ID to search within (required if book_id is not provided)",
                    },
                    "book_id": {
                        "type": "integer",
                        "description": "The book ID to search within (optional, but recommended for more precise results)",
                    },
                    "title_query": {
                        "type": "string",
                        "description": "The title or partial title of the chapter to search for",
                    },
                    "skip": {
                        "type": "integer",
                        "description": NUM_RESULTS_TO_SKIP_FOR_PAGINATION,
                        "default": 0,
                    },
                    "limit": {
                        "type": "integer",
                        "description": MAX_NUM_RESULTS,
                        "default": 20,
                    },
                    "fields": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Specific fields to return (e.g., ['id', 'title', 'sequence_number'])",
                    },
                },
                "required": ["title_query"],
            },
        ),
        # ============ CHARACTERS ============
        Tool(
            name="find_characters_in_text",
            description="Analyze text to find character mentions using Novel Codex's intelligent character finder. Returns detected characters with confidence scores and context.",
            input_schema={
                "type": "object",
                "properties": {
                    "text": {
                        "type": "string",
                        "description": "The text to analyze for character mentions",
                    },
                    "project_id": {
                        "type": "integer",
                        "description": "The project ID to search characters in",
                    },
                },
                "required": ["text", "project_id"],
            },
        ),
        Tool(
            name="get_character_details",
            description="Get full details for a specific character (typically 100-300 tokens) including name, aliases, description, and the IDs of books they appear in (books field). Use this when you need complete information about a character.",
            input_schema={
                "type": "object",
                "properties": {
                    "character_id": {
                        "type": "integer",
                        "description": "The ID of the character to retrieve",
                    },
                    "fields": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Specific fields to return (e.g., ['id', 'name', 'description'])",
                    },
                },
                "required": ["character_id"],
            },
        ),
        Tool(
            name="get_characters_batch",
            description="Get multiple characters by IDs in one efficient call (typically 50-200 tokens per character in summary mode, 100-300 tokens with full details). More efficient than multiple individual calls.",
            input_schema={
                "type": "object",
                "properties": {
                    "character_ids": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": "List of character IDs to retrieve",
                    },
                    "summary_only": {
                        "type": "boolean",
                        "description": "Return only id, name, and project_id (default: true)",
                        "default": True,
                    },
                    "fields": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Specific fields to return. Overrides summary_only.",
                    },
                },
                "required": ["character_ids"],
            },
        ),
        Tool(
            name="search_characters",
            description="Search for characters in the codex (typically 50-200 tokens per character with full details, 20-50 tokens in summary mode). Returns characters filtered by project_id. Use summary_only for efficient browsing, then fetch full details as needed.",
            input_schema={
                "type": "object",
                "properties": {
                    "project_id": {
                        "type": "integer",
                        "description": PROJECT_ID_TO_SEARCH,
                    },
                    "skip": {
                        "type": "integer",
                        "description": NUM_RESULTS_TO_SKIP_FOR_PAGINATION,
                        "default": 0,
                    },
                    "limit": {
                        "type": "integer",
                        "description": MAX_NUM_RESULTS,
                        "default": 20,
                    },
                    "summary_only": {
                        "type": "boolean",
                        "description": "Return only id, name, and project_id (default: true for efficient browsing)",
                        "default": True,
                    },
                    "fields": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Specific fields to return (e.g., ['id', 'name', 'description']). Overrides summary_only.",
                    },
                },
                "required": ["project_id"],
            },
        ),
        # ============ NAME REGISTRY ============
        Tool(
            name="check_name_availability",
            description=(
                "Check whether a candidate character name collides with one already used in "
                "a project — a registered Character (by surname) or a name already seen in "
                "scanned prose. Use this before naming a new character, especially when "
                "drafting a brand-new book/outline that hasn't been created in the codex yet "
                "(no prior scan needed). status: 'known' (surname match — probably reused), "
                "'same-forename' (shares a forename only — worth a look, may be a genuine "
                "coincidence), 'new' (no collision found). Set all_projects=true to check the "
                "name against every project in one call (e.g. a shared universe of series) "
                "instead of one project_id at a time — response shape differs in that case: "
                "checked_projects/collisions/results rather than a single status."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "project_id": {
                        "type": "integer",
                        "description": f"{PROJECT_ID_TO_SEARCH} Omit when all_projects=true.",
                    },
                    "name": {
                        "type": "string",
                        "description": "The candidate name to check, e.g. 'Marcus Steele'",
                    },
                    "all_projects": {
                        "type": "boolean",
                        "description": (
                            "Check against every project instead of just project_id — one MCP "
                            "call, one API call per project internally"
                        ),
                        "default": False,
                    },
                },
                "required": ["name"],
            },
        ),
        Tool(
            name="search_name_registry",
            description=(
                "Browse names already scanned from chapter prose for a project (populated by "
                "scripts/scan_character_names.py, run periodically inside the API container). "
                "Use this to review the full cast/name landscape at once — e.g. before "
                "brainstorming a large batch of new names — rather than checking one name at "
                "a time with check_name_availability. Excludes author-dismissed noise (place "
                "names, honorifics, org names) by default."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "project_id": {"type": "integer", "description": PROJECT_ID_TO_SEARCH},
                    "query": {
                        "type": "string",
                        "description": "Optional substring filter on the name (case-insensitive)",
                    },
                    "include_ignored": {
                        "type": "boolean",
                        "description": "Include entries the author dismissed as noise (default: false)",
                        "default": False,
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum results to return (default: 500)",
                        "default": 500,
                    },
                },
                "required": ["project_id"],
            },
        ),
        # ============ LORE ============
        Tool(
            name="browse_lore_folder",
            description="Browse a specific folder to see its subfolders and documents. Use this to explore the lore structure step-by-step after using get_lore_tree. Returns subfolder names with document counts and document titles with previews.",
            input_schema={
                "type": "object",
                "properties": {
                    "folder_id": {
                        "type": "integer",
                        "description": "The ID of the folder to browse",
                    },
                },
                "required": ["folder_id"],
            },
        ),
        Tool(
            name="get_lore_document",
            description="Get a lore document (typically 200-2000 tokens for full content, 50-100 tokens for metadata only). Use include_content=false for just metadata. Use search_lore_documents with preview_only first to browse efficiently. Content over ~20000 chars is automatically truncated (_preview_truncated/_original_length are set) so an unusually large document can't fail the call outright — pass max_length to raise or lower that ceiling, or preview_only=true to force a short 500-char preview.",
            input_schema={
                "type": "object",
                "properties": {
                    "document_id": {
                        "type": "integer",
                        "description": "The ID of the lore document",
                    },
                    "include_content": {
                        "type": "boolean",
                        "description": "Include full content (default: true). Set to false for metadata only.",
                        "default": True,
                    },
                    "preview_only": {
                        "type": "boolean",
                        "description": "Force a short (500-char) content preview regardless of document size",
                        "default": False,
                    },
                    "max_length": {
                        "type": "integer",
                        "description": "Override the auto-truncation ceiling (default ~20000 chars) for large documents",
                    },
                    "fields": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Specific fields to return (e.g., ['id', 'title', 'content'])",
                    },
                },
                "required": ["document_id"],
            },
        ),
        Tool(
            name="get_lore_documents_batch",
            description="Get multiple lore documents by IDs in one efficient call (typically 30-80 tokens per doc with preview, 200-2000 tokens with full content). More efficient than multiple individual calls.",
            input_schema={
                "type": "object",
                "properties": {
                    "document_ids": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": "List of lore document IDs to retrieve",
                    },
                    "include_content": {
                        "type": "boolean",
                        "description": "Include full content (default: false for efficiency)",
                        "default": False,
                    },
                    "preview_only": {
                        "type": "boolean",
                        "description": "Return only first 500 chars of content (default: true when include_content=true)",
                        "default": True,
                    },
                    "fields": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Specific fields to return",
                    },
                },
                "required": ["document_ids"],
            },
        ),
        Tool(
            name="get_lore_tree",
            description="Get the complete hierarchical folder structure for a project with paths like /worldbuilding/locations/cities. Use this FIRST to understand the lore organization before searching. Shows folder paths, document counts, and nested structure - helping you make smart decisions about what to read.",
            input_schema={
                "type": "object",
                "properties": {
                    "project_id": {
                        "type": "integer",
                        "description": "The project ID to get the lore tree for",
                    },
                },
                "required": ["project_id"],
            },
        ),
        Tool(
            name="list_lore_folders",
            description="List all lore folders in a project. Lore folders organize worldbuilding documents hierarchically.",
            input_schema={
                "type": "object",
                "properties": {
                    "project_id": {
                        "type": "integer",
                        "description": "The project ID to list folders for",
                    },
                },
                "required": ["project_id"],
            },
        ),
        Tool(
            name="search_lore_documents",
            description="Search lore documents (typically 100-500 tokens per doc with full content, 30-80 tokens with preview). Can filter by project and/or folder. Use preview_only=true (default) for efficient browsing, then fetch full content with get_lore_document as needed.",
            input_schema={
                "type": "object",
                "properties": {
                    "project_id": {
                        "type": "integer",
                        "description": "Filter by project ID (optional)",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Filter by lore folder ID (optional)",
                    },
                    "skip": {
                        "type": "integer",
                        "description": NUM_RESULTS_TO_SKIP_FOR_PAGINATION,
                        "default": 0,
                    },
                    "limit": {
                        "type": "integer",
                        "description": MAX_NUM_RESULTS,
                        "default": 20,
                    },
                    "preview_only": {
                        "type": "boolean",
                        "description": "Return only first 500 chars of content with truncation indicator (default: true)",
                        "default": True,
                    },
                    "fields": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Specific fields to return (e.g., ['id', 'title', 'folder_id']). Overrides preview_only.",
                    },
                    "include_archived": {
                        "type": "boolean",
                        "description": "Include archived documents, which are excluded by default (default: false)",
                        "default": False,
                    },
                },
            },
        ),
        Tool(
            name="search_lore_text",
            description="Fuzzy text search within lore document content and titles. Returns documents containing the search query with context snippets showing surrounding text. Use this to find specific topics like 'magic system' or 'character backstory'. Results include folder paths for context.",
            input_schema={
                "type": "object",
                "properties": {
                    "project_id": {
                        "type": "integer",
                        "description": "The project ID to search within",
                    },
                    "query": {
                        "type": "string",
                        "description": "Search query (fuzzy text search)",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum results to return (default: 20)",
                        "default": 20,
                    },
                },
                "required": ["project_id", "query"],
            },
        ),
        # ============ SEMANTIC SEARCH ============
        Tool(
            name="semantic_search_chapters",
            description=(
                "Find chapters semantically similar to a natural-language query using "
                "vector embeddings (nomic-embed-text). Returns the k closest chapters "
                "with a cosine distance score (0–2; lower = more similar). Use this "
                "when keyword search misses conceptual or thematic matches, e.g. "
                "'scenes where the protagonist doubts herself' or 'battle in the rain'. "
                "Always pass book_id or project_id to restrict the search — without a "
                "filter results are drawn from all books across all projects."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Natural-language description of what you are looking for",
                    },
                    "k": {
                        "type": "integer",
                        "description": "Number of results to return (default: 5, max: 20)",
                        "default": 5,
                    },
                    "book_id": {
                        "type": "integer",
                        "description": "Restrict results to a specific book (recommended)",
                    },
                    "project_id": {
                        "type": "integer",
                        "description": "Restrict results to a specific project (use if book_id is unknown)",
                    },
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="semantic_search_lore",
            description=(
                "Find lore documents semantically similar to a natural-language query "
                "using vector embeddings. Returns the k closest lore entries with a "
                "cosine distance score (0–2; lower = more similar). Use this to find "
                "worldbuilding entries by concept rather than exact title, e.g. "
                "'currency and trade' or 'how magic drains energy'. "
                "Always pass project_id to restrict the search — without it results "
                "come from all projects."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Natural-language description of what you are looking for",
                    },
                    "k": {
                        "type": "integer",
                        "description": "Number of results to return (default: 5, max: 20)",
                        "default": 5,
                    },
                    "project_id": {
                        "type": "integer",
                        "description": "Restrict results to a specific project (recommended)",
                    },
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="semantic_search_characters",
            description=(
                "Find characters whose descriptions are semantically similar to a "
                "natural-language query using vector embeddings. Returns the k closest "
                "characters with a cosine distance score (0–2; lower = more similar). "
                "Use this to find characters by role or trait rather than name, e.g. "
                "'ruthless tactician with a troubled past' or 'healer who lost faith'. "
                "Always pass project_id to restrict the search — without it results "
                "come from all projects."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Natural-language description of the character you are looking for",
                    },
                    "k": {
                        "type": "integer",
                        "description": "Number of results to return (default: 5, max: 20)",
                        "default": 5,
                    },
                    "project_id": {
                        "type": "integer",
                        "description": "Restrict results to a specific project (recommended)",
                    },
                },
                "required": ["query"],
            },
        ),
        # ============ FTS SEARCH ============
        Tool(
            name="fts_search_chapters",
            description=(
                "Find chapters using FTS5 full-text search with BM25 relevance ranking. "
                "Unlike semantic search (which finds conceptual similarity), FTS excels at "
                "exact terms, proper nouns, and high-frequency keywords — if a word appears "
                "10 times in one chapter, BM25 will surface that chapter first. "
                "Uses porter stemming so 'practitioner' also matches 'practice', 'practicing'. "
                "Returns a rank (more negative = more relevant) and a snippet with matched "
                "terms highlighted by [[ and ]]. "
                "Always pass book_id or project_id to restrict the search."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Keywords or phrase to search for",
                    },
                    "k": {
                        "type": "integer",
                        "description": "Number of results to return (default: 10, max: 50)",
                        "default": 10,
                    },
                    "book_id": {
                        "type": "integer",
                        "description": "Restrict results to a specific book (recommended)",
                    },
                    "project_id": {
                        "type": "integer",
                        "description": "Restrict results to a specific project (use if book_id is unknown)",
                    },
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="fts_search_lore",
            description=(
                "Find lore documents using FTS5 full-text search with BM25 relevance ranking. "
                "Surfaces documents where the search terms appear most frequently — ideal for "
                "finding specific concepts, terms, or names in worldbuilding notes. "
                "Uses porter stemming for flexible matching. "
                "Returns a rank and a content snippet with matched terms highlighted. "
                "Always pass project_id to restrict the search."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Keywords or phrase to search for",
                    },
                    "k": {
                        "type": "integer",
                        "description": "Number of results to return (default: 10, max: 50)",
                        "default": 10,
                    },
                    "project_id": {
                        "type": "integer",
                        "description": "Restrict results to a specific project (recommended)",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Further restrict to a specific lore folder (optional)",
                    },
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="fts_search_characters",
            description=(
                "Find characters using FTS5 full-text search with BM25 relevance ranking. "
                "Searches across name, aliases, and description. "
                "Ideal for finding characters by title, role, or specific terms in their "
                "description — e.g. 'practitioner', 'detective', 'vampire'. "
                "Uses porter stemming for flexible matching. "
                "Always pass project_id to restrict the search."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Keywords or phrase to search for",
                    },
                    "k": {
                        "type": "integer",
                        "description": "Number of results to return (default: 10, max: 50)",
                        "default": 10,
                    },
                    "project_id": {
                        "type": "integer",
                        "description": "Restrict results to a specific project (recommended)",
                    },
                },
                "required": ["query"],
            },
        ),
        # ============ HYBRID SEARCH ============
        Tool(
            name="hybrid_search_chapters",
            description=(
                "Find chapters using hybrid BM25 + semantic search fused with Reciprocal Rank "
                "Fusion (RRF). This is the best default search for chapters — it combines the "
                "precision of FTS (exact terms, proper nouns, high-frequency keywords) with the "
                "recall of semantic search (conceptual and thematic matches). Use this instead of "
                "calling fts_search_chapters and semantic_search_chapters separately. "
                "Results include ``rrf_score`` (higher = more relevant), ``snippet`` and "
                "``fts_rank`` when the FTS index matched, and ``distance`` and ``content_preview`` "
                "when the semantic index matched. "
                "Always pass book_id or project_id to restrict the search."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query — natural language, keywords, or a mix",
                    },
                    "k": {
                        "type": "integer",
                        "description": "Number of results to return (default: 10, max: 50)",
                        "default": 10,
                    },
                    "book_id": {
                        "type": "integer",
                        "description": "Restrict results to a specific book (recommended)",
                    },
                    "project_id": {
                        "type": "integer",
                        "description": "Restrict results to a specific project (use if book_id is unknown)",
                    },
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="hybrid_search_lore",
            description=(
                "Find lore documents using hybrid BM25 + semantic search fused with RRF. "
                "Best default search for lore — handles both exact term lookups (e.g. a magic "
                "system name) and conceptual queries (e.g. 'how currency works in this world'). "
                "Always pass project_id to restrict the search."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query — natural language, keywords, or a mix",
                    },
                    "k": {
                        "type": "integer",
                        "description": "Number of results to return (default: 10, max: 50)",
                        "default": 10,
                    },
                    "project_id": {
                        "type": "integer",
                        "description": "Restrict results to a specific project (recommended)",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Further restrict to a specific lore folder (optional)",
                    },
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="hybrid_search_characters",
            description=(
                "Find characters using hybrid BM25 + semantic search fused with RRF. "
                "Best default search for characters — handles both exact name/alias lookups "
                "and trait-based queries (e.g. 'ruthless tactician with a troubled past'). "
                "Always pass project_id to restrict the search."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query — name, alias, role, trait, or description",
                    },
                    "k": {
                        "type": "integer",
                        "description": "Number of results to return (default: 10, max: 50)",
                        "default": 10,
                    },
                    "project_id": {
                        "type": "integer",
                        "description": "Restrict results to a specific project (recommended)",
                    },
                },
                "required": ["query"],
            },
        ),
        # ============ UTILITIES ============
        Tool(
            name="check_pronoun_usage",
            description="Find potential pronoun mismatches for a character. Searches for character mentions and checks nearby pronouns for consistency. Useful for quality checking character pronoun usage throughout the text.",
            input_schema={
                "type": "object",
                "properties": {
                    "character_name": {
                        "type": "string",
                        "description": "Name of the character to check (e.g., 'Viktorija Liska')",
                    },
                    "expected_pronouns": {
                        "type": "string",
                        "description": "Expected pronoun set: 'he/him', 'she/her', or 'they/them'",
                        "enum": ["he/him", "she/her", "they/them"],
                    },
                    "project_id": {
                        "type": "integer",
                        "description": "Filter to a specific project (optional)",
                    },
                    "book_id": {
                        "type": "integer",
                        "description": "Filter to a specific book (optional)",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of mismatches to return (default: 100)",
                        "default": 100,
                    },
                },
                "required": ["character_name", "expected_pronouns"],
            },
        ),
        # ============ WRITE TOOLS ============
        # All writes go through the REST API: FTS + embedding indexes refresh
        # automatically and DB triggers snapshot the previous version of any
        # update, so AI edits are reversible from the app's History UI.
        Tool(
            name="create_chapter",
            description=(
                "Create a new chapter in a book. Use this to file drafted prose into the codex "
                "(e.g. after drafting a scene or chapter the user asked for). Omit sequence to "
                "append after the book's last chapter. Content is Markdown; word count is "
                "computed automatically. The response's american_spellings_count field counts "
                "American spellings found — if non-zero, tell the user the count and offer "
                "convert_chapter_spelling; don't re-fetch the content to check yourself."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "book_id": {"type": "integer", "description": "The book to add the chapter to"},
                    "title": {"type": "string", "description": "Chapter title"},
                    "content": {"type": "string", "description": "Chapter prose in Markdown"},
                    "sequence": {
                        "type": "integer",
                        "description": "Chapter number; omit to append after the last chapter",
                    },
                },
                "required": ["book_id", "title", "content"],
            },
        ),
        Tool(
            name="update_chapter_content",
            description=(
                "Replace a chapter's content (and optionally its title). The previous version is "
                "snapshotted to chapter history automatically, so this is reversible. Pass "
                "expected_updated_at (the updated_at from when you read the chapter) so the write "
                "is rejected if the author saved a newer version in the meantime. The response's "
                "american_spellings_count field counts American spellings found — if non-zero, "
                "tell the user the count and offer convert_chapter_spelling; don't re-fetch the "
                "content to check yourself."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "chapter_id": {"type": "integer", "description": "The chapter to update"},
                    "content": {
                        "type": "string",
                        "description": "The full replacement chapter content in Markdown",
                    },
                    "title": {"type": "string", "description": "New title (optional)"},
                    "expected_updated_at": {
                        "type": "string",
                        "description": (
                            "The chapter's updated_at from your last read; write is rejected "
                            "with a conflict if it has changed since (strongly recommended)"
                        ),
                    },
                },
                "required": ["chapter_id", "content"],
            },
        ),
        Tool(
            name="edit_chapter_content",
            description=(
                "Patch a chapter's content with exact-match edits instead of resending the whole "
                "text — use this for small changes. Fetch the chapter first, then send only the "
                "changed passages. On a no-match or multi-match error you get the match count and "
                "nearby snippets so you can correct the anchor without re-fetching. The previous "
                "version is snapshotted to history automatically. Pass expected_updated_at from "
                "your last read. The response's american_spellings_count field counts American "
                "spellings found — if non-zero, tell the user the count and offer convert_chapter_spelling."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "chapter_id": {"type": "integer", "description": "The chapter to edit"},
                    "edits": {
                        "type": "array",
                        "description": (
                            "Ordered edits, applied all-or-nothing; each sees the result of the "
                            "previous. Each item is {old_string, new_string, replace_all?} or "
                            "{insert_after, text}. Anchors must match exactly one place unless "
                            "replace_all; straight and curly quotes are treated as equal."
                        ),
                        "items": {
                            "type": "object",
                            "properties": {
                                "old_string": {"type": "string"},
                                "new_string": {"type": "string"},
                                "replace_all": {"type": "boolean"},
                                "insert_after": {"type": "string"},
                                "text": {"type": "string"},
                            },
                        },
                    },
                    "append": {
                        "type": "string",
                        "description": "Text added at the end (after a blank line), after all edits",
                    },
                    "title": {"type": "string", "description": "New title (optional)"},
                    "expected_updated_at": {
                        "type": "string",
                        "description": (
                            "The chapter's updated_at from your last read; write is rejected "
                            "with a conflict if it has changed since (strongly recommended)"
                        ),
                    },
                },
                "required": ["chapter_id"],
            },
        ),
        Tool(
            name="delete_chapter",
            description=(
                "Permanently delete a chapter. Only use when the user has explicitly asked to "
                "delete that specific chapter. There is no restore button: the last content is "
                "kept in chapter history, but getting it back is manual. Fetch the chapter first "
                "and pass its exact title and updated_at. Refused if other chapters' timeline "
                "positions depend on it. Remaining chapters are not renumbered."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "chapter_id": {"type": "integer", "description": "The chapter to delete"},
                    "title": {
                        "type": "string",
                        "description": "The chapter's exact current title, as confirmation",
                    },
                    "expected_updated_at": {
                        "type": "string",
                        "description": "The chapter's updated_at from your last read",
                    },
                },
                "required": ["chapter_id", "title", "expected_updated_at"],
            },
        ),
        Tool(
            name="convert_chapter_spelling",
            description=(
                "Replace American spellings in a chapter's content with British equivalents "
                "(e.g. 'color' -> 'colour'), server-side — content never passes through you, "
                "so don't fetch the chapter to check first. create_chapter and "
                "update_chapter_content responses already include american_spellings_count; "
                "for a chapter written before this feature existed, use "
                "check_chapter_spelling instead to get the count. Either way, tell the user "
                "the count and ask whether to convert before calling this. The previous "
                "version is snapshotted to chapter history automatically, so it's reversible "
                "via the app's History UI."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "chapter_id": {"type": "integer", "description": "The chapter to convert"},
                },
                "required": ["chapter_id"],
            },
        ),
        Tool(
            name="check_chapter_spelling",
            description=(
                "Count American spellings in a chapter's content without transferring the "
                "content itself — for a retrospective check on a chapter written before the "
                "spelling-conversion feature existed (create_chapter and "
                "update_chapter_content responses already carry the count for new writes, so "
                "you don't normally need this for those). One chapter at a time. Follow up "
                "with convert_chapter_spelling if the user wants to convert."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "chapter_id": {"type": "integer", "description": "The chapter to check"},
                },
                "required": ["chapter_id"],
            },
        ),
        Tool(
            name="create_book",
            description=(
                "Create a book within a project. Only title and project_id are required; "
                "everything else (synopsis, dedication, series linkage, publishing metadata) "
                "can be filled in later via the app or a follow-up update_book call."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "project_id": {"type": "integer", "description": "The project to create it in"},
                    "title": {"type": "string", "description": "Book title"},
                    "synopsis": {"type": "string", "description": "Back-cover-style summary"},
                    "dedication": {
                        "type": "string",
                        "description": "Dedication page text (Markdown; supports *italics*)",
                    },
                    "series_id": {
                        "type": "integer",
                        "description": "Series this book belongs to, if any",
                    },
                    "series_number": {
                        "type": "integer",
                        "description": "Position within the series",
                    },
                    "genres": {
                        "type": "string",
                        "description": "Comma-separated, e.g. 'Fantasy, Adventure'",
                    },
                    "age_rating": {
                        "type": "string",
                        "description": "e.g. '0-2', '3-5', '6-8', '9-12', '13-17', '18+'",
                    },
                    "published_date": {
                        "type": "string",
                        "description": "ISO 8601 datetime, if already published",
                    },
                    "publish_to_web": {"type": "boolean", "description": "Default: false"},
                    "asin": {"type": "string", "description": "Amazon ASIN"},
                    "isbn": {"type": "string", "description": "ISBN"},
                    "goodreads_id": {"type": "string", "description": "Goodreads book id"},
                },
                "required": ["project_id", "title"],
            },
        ),
        Tool(
            name="update_book",
            description=(
                "Update a book's title, synopsis, dedication, series linkage, or publishing "
                "metadata. Unspecified fields are preserved (read via get_book_details first if "
                "you need to see current values before deciding what to change). Cover image and "
                "word count aren't editable here — cover image is uploaded via the app, and word "
                "count is derived automatically from chapters. Pass expected_updated_at from your "
                "last read to avoid clobbering newer edits."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "book_id": {"type": "integer", "description": "The book to update"},
                    "title": {"type": "string", "description": "New title (optional)"},
                    "synopsis": {"type": "string", "description": "Back-cover-style summary"},
                    "dedication": {
                        "type": "string",
                        "description": "Dedication page text (Markdown; supports *italics*)",
                    },
                    "series_id": {
                        "type": "integer",
                        "description": "Series this book belongs to, if any",
                    },
                    "series_number": {
                        "type": "integer",
                        "description": "Position within the series",
                    },
                    "genres": {
                        "type": "string",
                        "description": "Comma-separated, e.g. 'Fantasy, Adventure'",
                    },
                    "age_rating": {
                        "type": "string",
                        "description": "e.g. '0-2', '3-5', '6-8', '9-12', '13-17', '18+'",
                    },
                    "published_date": {
                        "type": "string",
                        "description": "ISO 8601 datetime, if already published",
                    },
                    "publish_to_web": {"type": "boolean", "description": "Default: false"},
                    "asin": {"type": "string", "description": "Amazon ASIN"},
                    "isbn": {"type": "string", "description": "ISBN"},
                    "goodreads_id": {"type": "string", "description": "Goodreads book id"},
                    "expected_updated_at": {
                        "type": "string",
                        "description": (
                            "The book's updated_at from your last read; write is rejected "
                            "with a conflict if it has changed since (strongly recommended)"
                        ),
                    },
                },
                "required": ["book_id"],
            },
        ),
        Tool(
            name="create_lore_folder",
            description=(
                "Create a lore folder (optionally nested) for organising worldbuilding documents, "
                "e.g. 'Chapter Guides/Book 2' or 'Worldbuilding/Magic'. Use list_lore_folders "
                "first to check whether a suitable folder already exists."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "project_id": {"type": "integer", "description": "The project to create it in"},
                    "name": {"type": "string", "description": "Folder name"},
                    "parent_folder_id": {
                        "type": "integer",
                        "description": "Parent folder id for nesting; omit for a root folder",
                    },
                },
                "required": ["project_id", "name"],
            },
        ),
        Tool(
            name="create_lore_document",
            description=(
                "Create a lore/reference document (Markdown). Use this to crystallise ideas from "
                "conversation into the codex — worldbuilding notes, chapter guides, outlines. The "
                "document is immediately searchable by the lore search tools."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "project_id": {"type": "integer", "description": "The project to create it in"},
                    "title": {"type": "string", "description": "Document title"},
                    "content": {"type": "string", "description": "Document content in Markdown"},
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder to file it in; omit for the root level",
                    },
                },
                "required": ["project_id", "title", "content"],
            },
        ),
        Tool(
            name="create_lore_documents_batch",
            description=(
                "Create multiple lore documents in one call (one API transaction, not N "
                "individual create_lore_document calls) — e.g. filing a whole set of chapter "
                "guides or worldbuilding notes for a new book at once. All documents share the "
                "same project_id; each entry sets its own title/content/folder_id."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "project_id": {
                        "type": "integer",
                        "description": "The project to create them in",
                    },
                    "documents": {
                        "type": "array",
                        "description": "The documents to create",
                        "items": {
                            "type": "object",
                            "properties": {
                                "title": {"type": "string", "description": "Document title"},
                                "content": {
                                    "type": "string",
                                    "description": "Document content in Markdown",
                                },
                                "folder_id": {
                                    "type": "integer",
                                    "description": "Folder to file it in; omit for the root level",
                                },
                            },
                            "required": ["title", "content"],
                        },
                    },
                },
                "required": ["project_id", "documents"],
            },
        ),
        Tool(
            name="update_lore_document",
            description=(
                "Update a lore document's content, title, and/or folder — e.g. updating a chapter "
                "guide with what actually happened after drafting. The previous version is "
                "snapshotted to lore history automatically. Pass expected_updated_at from your "
                "last read to avoid clobbering newer edits."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "document_id": {"type": "integer", "description": "The document to update"},
                    "content": {
                        "type": "string",
                        "description": "Full replacement content in Markdown (optional)",
                    },
                    "title": {"type": "string", "description": "New title (optional)"},
                    "folder_id": {
                        "type": "integer",
                        "description": "Move to this folder (optional)",
                    },
                    "expected_updated_at": {
                        "type": "string",
                        "description": (
                            "The document's updated_at from your last read; write is rejected "
                            "with a conflict if it has changed since (strongly recommended)"
                        ),
                    },
                },
                "required": ["document_id"],
            },
        ),
        Tool(
            name="edit_lore_document",
            description=(
                "Patch a lore document's content with exact-match edits instead of resending the whole "
                "text — use this for small changes. Fetch the lore document first, then send only the "
                "changed passages. On a no-match or multi-match error you get the match count and "
                "nearby snippets so you can correct the anchor without re-fetching. The previous "
                "version is snapshotted to history automatically. Pass expected_updated_at from "
                "your last read."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "document_id": {"type": "integer", "description": "The document to edit"},
                    "edits": {
                        "type": "array",
                        "description": (
                            "Ordered edits, applied all-or-nothing; each sees the result of the "
                            "previous. Each item is {old_string, new_string, replace_all?} or "
                            "{insert_after, text}. Anchors must match exactly one place unless "
                            "replace_all; straight and curly quotes are treated as equal."
                        ),
                        "items": {
                            "type": "object",
                            "properties": {
                                "old_string": {"type": "string"},
                                "new_string": {"type": "string"},
                                "replace_all": {"type": "boolean"},
                                "insert_after": {"type": "string"},
                                "text": {"type": "string"},
                            },
                        },
                    },
                    "append": {
                        "type": "string",
                        "description": "Text added at the end (after a blank line), after all edits",
                    },
                    "title": {"type": "string", "description": "New title (optional)"},
                    "expected_updated_at": {
                        "type": "string",
                        "description": (
                            "The lore document's updated_at from your last read; write is rejected "
                            "with a conflict if it has changed since (strongly recommended)"
                        ),
                    },
                },
                "required": ["document_id"],
            },
        ),
        Tool(
            name="convert_lore_document_spelling",
            description=(
                "Replace American spellings in a lore document's content with British "
                "equivalents (e.g. 'color' -> 'colour'), server-side — content never passes "
                "through you, so don't fetch the document to check first. "
                "Use check_lore_document_spelling to get the count, tell the user, and ask "
                "whether to convert before calling this. "
                "The previous version is snapshotted to lore history automatically, so it's "
                "reversible via the app's History UI."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "document_id": {"type": "integer", "description": "The document to convert"},
                },
                "required": ["document_id"],
            },
        ),
        Tool(
            name="check_lore_document_spelling",
            description=(
                "Count American spellings in a lore document's content without transferring "
                "the content itself — to see whether a lore document needs spelling "
                "conversion. One document at a time. Follow up "
                "with convert_lore_document_spelling if the user wants to convert."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "document_id": {"type": "integer", "description": "The document to check"},
                },
                "required": ["document_id"],
            },
        ),
        Tool(
            name="archive_lore_document",
            description=(
                "Archive a lore document — hides it from search_lore_documents, get_lore_tree, "
                "browse_lore_folder, and the search tools, and drops it from the FTS/embedding "
                "indexes, without deleting it. Still fetchable at any time with get_lore_document "
                "by ID. Use for bulky raw source material (e.g. an unwieldy brainstorm transcript "
                "that's already been mined into smaller documents) that should stay out of normal "
                "browsing but remain available for provenance. Use unarchive_lore_document to undo."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "document_id": {"type": "integer", "description": "The document to archive"},
                },
                "required": ["document_id"],
            },
        ),
        Tool(
            name="unarchive_lore_document",
            description="Restore an archived lore document to normal visibility and re-index it for search.",
            input_schema={
                "type": "object",
                "properties": {
                    "document_id": {"type": "integer", "description": "The document to unarchive"},
                },
                "required": ["document_id"],
            },
        ),
        Tool(
            name="create_character",
            description=(
                "Create a character profile. Use this to bring a character discussed in "
                "conversation to life in the codex — the description is immediately searchable "
                "and the character finder will detect them in chapters. Check search_characters "
                "first to avoid duplicates. Optionally link them to a book. The response's "
                "american_spellings_count field counts American spellings found in the "
                "description — if non-zero, tell the user the count and offer "
                "convert_character_spelling."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "project_id": {
                        "type": "integer",
                        "description": "The project to create them in",
                    },
                    "name": {"type": "string", "description": "Character name"},
                    "description": {
                        "type": "string",
                        "description": "Character profile/description in Markdown",
                    },
                    "aliases": {
                        "type": "string",
                        "description": "Comma-separated other names/nicknames (optional)",
                    },
                    "book_id": {
                        "type": "integer",
                        "description": "Also link the character to this book (optional)",
                    },
                },
                "required": ["project_id", "name", "description"],
            },
        ),
        Tool(
            name="create_characters_batch",
            description=(
                "Create multiple character profiles in one call (one API transaction, not N "
                "individual create_character calls) — e.g. filing a whole cast for a new book "
                "at once. All characters share the same project_id; each entry sets its own "
                "name/description/aliases. Does not support linking to a book — use "
                "create_character with book_id for that, or link afterward."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "project_id": {
                        "type": "integer",
                        "description": "The project to create them in",
                    },
                    "characters": {
                        "type": "array",
                        "description": "The characters to create",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string", "description": "Character name"},
                                "description": {
                                    "type": "string",
                                    "description": "Character profile/description in Markdown",
                                },
                                "aliases": {
                                    "type": "string",
                                    "description": "Comma-separated other names/nicknames (optional)",
                                },
                            },
                            "required": ["name", "description"],
                        },
                    },
                },
                "required": ["project_id", "characters"],
            },
        ),
        Tool(
            name="update_character",
            description=(
                "Update a character's description, name, and/or aliases. Unspecified fields are "
                "preserved. The previous description is snapshotted to character history "
                "automatically. Pass expected_updated_at from your last read to avoid clobbering "
                "newer edits. The response's american_spellings_count field counts American "
                "spellings found in the description — if non-zero, tell the user the count and "
                "offer convert_character_spelling."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "character_id": {"type": "integer", "description": "The character to update"},
                    "description": {
                        "type": "string",
                        "description": "Full replacement description in Markdown (optional)",
                    },
                    "name": {"type": "string", "description": "New name (optional)"},
                    "aliases": {
                        "type": "string",
                        "description": "Comma-separated other names (optional)",
                    },
                    "expected_updated_at": {
                        "type": "string",
                        "description": (
                            "The character's updated_at from your last read; write is rejected "
                            "with a conflict if it has changed since (strongly recommended)"
                        ),
                    },
                },
                "required": ["character_id"],
            },
        ),
        Tool(
            name="convert_character_spelling",
            description=(
                "Replace American spellings in a character's description with British "
                "equivalents (e.g. 'color' -> 'colour'), server-side. create_character and "
                "update_character responses already include american_spellings_count; for a "
                "character written before this feature existed, use "
                "check_character_spelling instead to get the count. Either way, tell the user "
                "the count and ask whether to convert before calling this. The previous "
                "version is snapshotted to character history automatically, so it's "
                "reversible via the app's History UI."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "character_id": {
                        "type": "integer",
                        "description": "The character to convert",
                    },
                },
                "required": ["character_id"],
            },
        ),
        Tool(
            name="check_character_spelling",
            description=(
                "Count American spellings in a character's description without transferring "
                "the description itself — for a retrospective check on a character written "
                "before the spelling-conversion feature existed (create_character and "
                "update_character responses already carry the count for new writes, so you "
                "don't normally need this for those). One character at a time. Follow up with "
                "convert_character_spelling if the user wants to convert."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "character_id": {
                        "type": "integer",
                        "description": "The character to check",
                    },
                },
                "required": ["character_id"],
            },
        ),
        # ============ TEMPORAL TIMELINE ============
        Tool(
            name="set_chapter_temporal_marker",
            description=(
                "Place a chapter on the story timeline by recording its temporal relation, or "
                "patch fields on its existing marker (one marker per chapter). Only the fields "
                "you pass are changed — the existing relation target is left alone unless you "
                "pass clear_relation_target=true. Record only relations — absolute day "
                "positions are derived by the solver. relation_type is required when creating a "
                "chapter's first marker (optional when just patching one that already exists): "
                "ABSOLUTE (pin to a day via duration_value), AFTER_PREVIOUS (offset from the "
                "previous chapter's end), AFTER_CHAPTER / AFTER_EVENT (offset from a target's "
                "end/day), CONCURRENT (same start as target — e.g. the same scene from another "
                "POV), FLASHBACK (offset *before* the target). Always include the verbatim "
                "evidence_quote supporting the relation, plus precision (how firmly the text "
                "states it) and confidence (how sure you are it's the right reading) — the two "
                "genuinely differ. Contradictions don't fail the write; they surface in "
                "get_timeline_conflicts, which is the point."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "chapter_id": {"type": "integer", "description": "The chapter to place"},
                    "relation_type": {
                        "type": "string",
                        "enum": [
                            "ABSOLUTE",
                            "AFTER_PREVIOUS",
                            "AFTER_CHAPTER",
                            "AFTER_EVENT",
                            "CONCURRENT",
                            "FLASHBACK",
                        ],
                        "description": "How this chapter's start relates to its target",
                    },
                    "relation_target_chapter_id": {
                        "type": "integer",
                        "description": "Target chapter (AFTER_CHAPTER/CONCURRENT/FLASHBACK)",
                    },
                    "relation_target_event_id": {
                        "type": "integer",
                        "description": "Target timeline event (AFTER_EVENT/CONCURRENT/FLASHBACK)",
                    },
                    "duration_value": {
                        "type": "integer",
                        "description": (
                            "Offset from the target to this chapter's start (for ABSOLUTE: "
                            "the absolute day number). Pair with duration_unit."
                        ),
                    },
                    "duration_unit": {
                        "type": "string",
                        "enum": ["MINUTES", "HOURS", "DAYS", "WEEKS", "MONTHS", "YEARS"],
                        "description": "Unit for duration_value",
                    },
                    "chapter_duration_value": {
                        "type": "integer",
                        "description": (
                            "How much story-time this chapter's own action covers "
                            "(derives its end day). Pair with chapter_duration_unit."
                        ),
                    },
                    "chapter_duration_unit": {
                        "type": "string",
                        "enum": ["MINUTES", "HOURS", "DAYS", "WEEKS", "MONTHS", "YEARS"],
                        "description": "Unit for chapter_duration_value",
                    },
                    "temporal_relation": {
                        "type": "string",
                        "description": (
                            "The relation as written in the text, e.g. 'the third day after "
                            "the ridge action' — kept for provenance/display"
                        ),
                    },
                    "precision": {
                        "type": "string",
                        "enum": ["EXACT", "APPROXIMATE", "VAGUE"],
                        "description": "How firmly the text states the relation",
                    },
                    "confidence": {
                        "type": "string",
                        "enum": ["HIGH", "MEDIUM", "LOW"],
                        "description": "How sure you are this is the correct reading",
                    },
                    "evidence_quote": {
                        "type": "string",
                        "description": "Verbatim sentence(s) from the text supporting the relation",
                    },
                    "notes": {
                        "type": "string",
                        "description": (
                            "Ambiguities or conflicts the structured fields can't capture "
                            "(e.g. 'contradicts ch.23 — needs author review')"
                        ),
                    },
                    "source": {
                        "type": "string",
                        "enum": ["ai", "user"],
                        "description": "Attribution; defaults to 'ai' when set via MCP",
                    },
                    "clear_relation_target": {
                        "type": "boolean",
                        "description": (
                            "Explicitly null out both relation_target_chapter_id and "
                            "relation_target_event_id on an existing marker. Only needed when "
                            "removing a target outright, not when leaving it unchanged."
                        ),
                    },
                },
                "required": ["chapter_id"],
            },
        ),
        Tool(
            name="create_timeline_event",
            description=(
                "Create a named timeline event — a stable anchor point chapters can relate to "
                "across books ('The Ridge Action', 'The Coronation'). Set is_anchor=true and a "
                "calculated_day for the series' pinned reference point (usually day 0); other "
                "events can carry a day derived from analysis. Refuses duplicate names within "
                "the project."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "project_id": {"type": "integer", "description": "The project it belongs to"},
                    "name": {"type": "string", "description": "Event name, e.g. 'The Battle'"},
                    "description": {"type": "string", "description": "Optional context"},
                    "calculated_day": {
                        "type": "integer",
                        "description": "Day position on the timeline (required for anchors)",
                    },
                    "is_anchor": {
                        "type": "boolean",
                        "description": "True for a manually pinned reference point",
                    },
                    "series_id": {
                        "type": "integer",
                        "description": "Series scope for cross-book references (optional)",
                    },
                    "source_chapter_id": {
                        "type": "integer",
                        "description": "Chapter in which the event occurs (optional)",
                    },
                },
                "required": ["project_id", "name"],
            },
        ),
        Tool(
            name="update_timeline_event",
            description=(
                "Patch fields on an existing timeline event (create_timeline_event has no edit "
                "path). Only the fields you pass are changed. Use this to correct an anchor's "
                "calculated_day or fix a name/description, without recreating the event."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "event_id": {"type": "integer", "description": "The event to update"},
                    "name": {"type": "string", "description": "New name"},
                    "description": {"type": "string", "description": "New description"},
                    "calculated_day": {
                        "type": "integer",
                        "description": "New day position on the timeline",
                    },
                    "is_anchor": {"type": "boolean", "description": "New anchor status"},
                    "series_id": {"type": "integer", "description": "New series scope"},
                    "source_chapter_id": {
                        "type": "integer",
                        "description": "New source chapter",
                    },
                    "expected_updated_at": {
                        "type": "string",
                        "description": (
                            "The event's updated_at from your last read; write is rejected "
                            "with a conflict if it has changed since (strongly recommended)"
                        ),
                    },
                },
                "required": ["event_id"],
            },
        ),
        Tool(
            name="delete_timeline_event",
            description=(
                "Permanently delete a timeline event; there is no history to restore it from. "
                "Only use when the user has explicitly asked to delete that event. Read it first "
                "with get_timeline without book_id (events with no source chapter are hidden "
                "from book views) and pass its exact name and updated_at. Refused if chapter "
                "temporal markers target it. To keep an event and show it on a book again, use "
                "update_timeline_event with source_chapter_id instead."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "event_id": {"type": "integer", "description": "The event to delete"},
                    "name": {
                        "type": "string",
                        "description": "The event's exact current name, as confirmation",
                    },
                    "expected_updated_at": {
                        "type": "string",
                        "description": "The event's updated_at from your last read",
                    },
                },
                "required": ["event_id", "name", "expected_updated_at"],
            },
        ),
        Tool(
            name="get_timeline",
            description=(
                "Get a project's chronological timeline: chapters grouped by story-time day "
                "(concurrent chapters together), plus named events and the unplaced-chapter "
                "tray (chapters with no marker or a broken calculation). Optionally filter to "
                "one book or series."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "project_id": {"type": "integer", "description": PROJECT_ID_TO_SEARCH},
                    "book_id": {"type": "integer", "description": "Filter to one book (optional)"},
                    "series_id": {
                        "type": "integer",
                        "description": "Filter to one series (optional)",
                    },
                },
                "required": ["project_id"],
            },
        ),
        Tool(
            name="get_timeline_conflicts",
            description=(
                "Get continuity findings for a project's timeline: calculation errors "
                "(circular or broken relations), missing references, chapters without markers, "
                "and suspiciously large story-time gaps. Run after placing markers — "
                "contradictions surfacing here are the product, not failures."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "project_id": {"type": "integer", "description": PROJECT_ID_TO_SEARCH},
                    "gap_warning_days": {
                        "type": "integer",
                        "description": "Warn on gaps larger than this many days (default 180)",
                    },
                },
                "required": ["project_id"],
            },
        ),
        Tool(
            name="recalculate_timeline",
            description=(
                "Re-run the timeline solver across a whole project, deriving every chapter's "
                "day position from the relation graph. Reports per-chapter failures without "
                "stopping. Use after bulk marker changes."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "project_id": {"type": "integer", "description": "The project to recalculate"},
                },
                "required": ["project_id"],
            },
        ),
    ]
