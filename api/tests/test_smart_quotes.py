"""Tests for the smart-quote conversion utility."""

from utils.smart_quotes import smarten_quotes


def test_converts_straight_double_quotes():
    assert smarten_quotes('He said "hello there".') == "He said “hello there”."


def test_converts_apostrophe_contraction():
    assert smarten_quotes("it's fine") == "it’s fine"


def test_converts_decade_shorthand():
    # The decade regex only fires when the apostrophe directly abuts a word
    # character (no preceding whitespace) -- matching the original tool's
    # behaviour exactly, quirks included, since existing content depends on it.
    assert smarten_quotes("class of'90s") == "class of’90s"


def test_handles_nested_quotes():
    result = smarten_quotes("She said, 'he told me \"no\" yesterday' and left.")
    assert result == "She said, ‘he told me “no” yesterday’ and left."


def test_idempotent_on_already_curly_text():
    curly = "“Come in, Dave,” she called. “Unless you’re here to tell me?”"
    assert smarten_quotes(curly) == curly


def test_leaves_text_without_quotes_unchanged():
    assert smarten_quotes("No quotes in this sentence at all.") == (
        "No quotes in this sentence at all."
    )


def test_resets_quote_state_across_paragraph_breaks():
    text = '"Unclosed quote at end of one paragraph.\n\n"New paragraph starts clean."'
    result = smarten_quotes(text)
    assert result == "“Unclosed quote at end of one paragraph.\n\n“New paragraph starts clean.”"
