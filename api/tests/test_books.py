"""Tests for the REST add_character_to_book endpoint.

Book CRUD, with-characters, characters-batch, plain characters/chapters
list, and update/remove-character-from-book all moved to GraphQL (see
test_graphql_books.py, test_graphql_character_relationships.py,
test_graphql_chapters.py, and archive/graphql-poc-proposal.md).
POST /{book_id}/characters stays REST -- see routes/books.py's comment on
why it's kept (MCP's create_character tool calls it directly).
"""
