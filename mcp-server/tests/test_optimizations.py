#!/usr/bin/env python3
"""Test script for MCP server optimizations."""

from novel_codex_mcp.utils import (
    add_pagination_metadata,
    apply_preview_mode,
    filter_fields,
    truncate_content,
)


def test_truncate_content():
    """Test content truncation."""
    # Short content - should not be truncated
    short = "Hello world"
    assert truncate_content(short, 500) == short  # nosec

    # Long content - should be truncated
    long = "a" * 600
    result = truncate_content(long, 500)
    assert len(result) == 503  # 500 + "..." # nosec
    assert result.endswith("...")  # nosec

    print("✓ truncate_content works correctly")


def test_add_pagination_metadata():
    """Test pagination metadata."""
    items = [{"id": 1}, {"id": 2}, {"id": 3}]
    result = add_pagination_metadata(items, skip=0, limit=20)

    assert "items" in result  # nosec
    assert "pagination" in result  # nosec
    assert result["pagination"]["skip"] == 0  # nosec
    assert result["pagination"]["limit"] == 20  # nosec
    assert result["pagination"]["returned"] == 3  # nosec
    assert result["pagination"]["has_more"] is False  # nosec

    # Test when we might have more
    items_full = [{"id": i} for i in range(20)]
    result_full = add_pagination_metadata(items_full, skip=0, limit=20)
    assert result_full["pagination"]["has_more"] is True  # nosec

    print("✓ add_pagination_metadata works correctly")


def test_filter_fields():
    """Test field filtering."""
    # Single dict
    data = {"id": 1, "name": "Test", "description": "Long text", "extra": "data"}
    filtered = filter_fields(data, ["id", "name"])
    assert filtered == {"id": 1, "name": "Test"}  # nosec

    # List of dicts
    data_list = [
        {"id": 1, "name": "A", "extra": "x"},
        {"id": 2, "name": "B", "extra": "y"},
    ]
    filtered_list = filter_fields(data_list, ["id", "name"])
    assert filtered_list == [{"id": 1, "name": "A"}, {"id": 2, "name": "B"}]  # nosec

    # No fields specified - should return original
    assert filter_fields(data, None) == data  # nosec

    print("✓ filter_fields works correctly")


def test_apply_preview_mode():
    """Test preview mode application."""
    items = [
        {"id": 1, "title": "Doc 1", "content": "Short"},
        {"id": 2, "title": "Doc 2", "content": "a" * 600},
    ]

    result = apply_preview_mode(items, "content", 500)

    # First item should be unchanged
    assert result[0]["content"] == "Short"  # nosec
    assert "_preview_truncated" not in result[0]  # nosec

    # Second item should be truncated
    assert len(result[1]["content"]) == 503  # 500 + "..." # nosec
    assert result[1]["_preview_truncated"] is True  # nosec
    assert result[1]["_original_length"] == 600  # nosec

    print("✓ apply_preview_mode works correctly")


def main():
    """Run all tests."""
    print("Testing MCP server optimizations...\n")

    test_truncate_content()
    test_add_pagination_metadata()
    test_filter_fields()
    test_apply_preview_mode()

    print("\n✅ All optimization tests passed!")


if __name__ == "__main__":
    main()
