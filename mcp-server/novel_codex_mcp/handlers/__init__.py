"""Handler modules for Novel Codex MCP Server."""

from .batch import (
    handle_get_chapters_batch,
    handle_get_characters_batch,
    handle_get_lore_documents_batch,
)
from .books import (
    handle_search_books_by_title,
    handle_search_chapter_content,
    handle_search_chapters_by_title,
    handle_search_series_by_title,
)
from .characters import (
    handle_check_pronoun_usage,
    handle_get_character_details,
    handle_search_characters,
)
from .lore import handle_get_lore_document, handle_search_lore_documents
from .name_registry import handle_check_name_availability, handle_search_name_registry
from .search import (
    handle_fts_search_chapters,
    handle_fts_search_characters,
    handle_fts_search_lore,
    handle_hybrid_search_chapters,
    handle_hybrid_search_characters,
    handle_hybrid_search_lore,
    handle_semantic_search_chapters,
    handle_semantic_search_characters,
    handle_semantic_search_lore,
)
from .simple import handle_simple_tool
from .temporal import (
    handle_create_timeline_event,
    handle_delete_timeline_event,
    handle_get_timeline,
    handle_get_timeline_conflicts,
    handle_recalculate_timeline,
    handle_set_chapter_temporal_marker,
    handle_update_timeline_event,
)
from .write import (
    handle_archive_lore_document,
    handle_convert_chapter_spelling,
    handle_convert_character_spelling,
    handle_convert_lore_document_spelling,
    handle_create_book,
    handle_create_chapter,
    handle_create_character,
    handle_create_characters_batch,
    handle_create_lore_document,
    handle_create_lore_documents_batch,
    handle_create_lore_folder,
    handle_delete_chapter,
    handle_edit_chapter_content,
    handle_edit_lore_document,
    handle_unarchive_lore_document,
    handle_update_book,
    handle_update_chapter_content,
    handle_update_character,
    handle_update_lore_document,
)

__all__ = [
    # Characters
    "handle_search_characters",
    "handle_get_character_details",
    "handle_check_pronoun_usage",
    # Books/Series/Chapters
    "handle_search_series_by_title",
    "handle_search_books_by_title",
    "handle_search_chapters_by_title",
    "handle_search_chapter_content",
    # Lore
    "handle_search_lore_documents",
    "handle_get_lore_document",
    # Name registry
    "handle_check_name_availability",
    "handle_search_name_registry",
    # Batch
    "handle_get_characters_batch",
    "handle_get_lore_documents_batch",
    "handle_get_chapters_batch",
    # Semantic Search
    "handle_semantic_search_chapters",
    "handle_semantic_search_lore",
    "handle_semantic_search_characters",
    # FTS Search
    "handle_fts_search_chapters",
    "handle_fts_search_lore",
    "handle_fts_search_characters",
    # Hybrid Search
    "handle_hybrid_search_chapters",
    "handle_hybrid_search_lore",
    "handle_hybrid_search_characters",
    # Simple
    "handle_simple_tool",
    # Write
    "handle_create_book",
    "handle_update_book",
    "handle_create_chapter",
    "handle_delete_chapter",
    "handle_edit_chapter_content",
    "handle_edit_lore_document",
    "handle_update_chapter_content",
    "handle_convert_chapter_spelling",
    "handle_create_lore_folder",
    "handle_create_lore_document",
    "handle_create_lore_documents_batch",
    "handle_update_lore_document",
    "handle_convert_lore_document_spelling",
    "handle_archive_lore_document",
    "handle_unarchive_lore_document",
    "handle_create_character",
    "handle_create_characters_batch",
    "handle_update_character",
    "handle_convert_character_spelling",
    # Temporal timeline
    "handle_set_chapter_temporal_marker",
    "handle_create_timeline_event",
    "handle_delete_timeline_event",
    "handle_update_timeline_event",
    "handle_get_timeline",
    "handle_get_timeline_conflicts",
    "handle_recalculate_timeline",
]
