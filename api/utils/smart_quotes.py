"""Typographic ("smart") quote conversion for chapter prose.

Converts straight quotes/apostrophes to curly equivalents using the same
rules as the author's external authoring pipeline, so chapter content saved
through this API stays visually consistent regardless of which tool wrote it.

The conversion is idempotent: re-running it on already-curly text first
normalises back to straight quotes, then reapplies the same rules, so
unchanged prose round-trips to itself byte-for-byte.
"""

import re

LEFT_DOUBLE_QUOTE = "“"
RIGHT_DOUBLE_QUOTE = "”"
LEFT_SINGLE_QUOTE = "‘"
RIGHT_SINGLE_QUOTE = "’"

# Characters that can precede an opening quote (start of a quoted span).
_OPEN_BEFORE_DOUBLE = " \n\t*_([–—"
_OPEN_BEFORE_SINGLE = _OPEN_BEFORE_DOUBLE + '"' + LEFT_DOUBLE_QUOTE

_CONTRACTION_RE = re.compile(r"\b(\w+)'(s|t|d|ll|ve|re|m|bout|cause|til|em|round)\b")
_DECADE_RE = re.compile(r"\b'(\d{2})\b")
_SPACE_BEFORE_CLOSE_RE = re.compile(r" +" + RIGHT_DOUBLE_QUOTE)


def _convert_quote_chars(text: str) -> str:
    """Walk the text once, turning straight quotes into curly open/close pairs."""
    result: list[str] = []
    in_double_quote = False
    in_single_quote = False

    for i, char in enumerate(text):
        prev_char = text[i - 1] if i > 0 else " "
        next_char = text[i + 1] if i < len(text) - 1 else " "

        if char == "\n" and next_char == "\n":
            in_double_quote = False
            in_single_quote = False

        if char == '"':
            if not in_double_quote and (prev_char in _OPEN_BEFORE_DOUBLE or i == 0):
                result.append(LEFT_DOUBLE_QUOTE)
                in_double_quote = True
            else:
                result.append(RIGHT_DOUBLE_QUOTE)
                in_double_quote = False
        elif char == "'" and not (prev_char.isalpha() and next_char.isalpha()):
            if not in_single_quote and (prev_char in _OPEN_BEFORE_SINGLE or i == 0):
                result.append(LEFT_SINGLE_QUOTE)
                in_single_quote = True
            else:
                result.append(RIGHT_SINGLE_QUOTE)
                in_single_quote = False
        else:
            result.append(char)

    return "".join(result)


def smarten_quotes(text: str) -> str:
    """Convert straight quotes/apostrophes in `text` to curly equivalents."""
    # Normalise any existing curly quotes back to straight first, so this
    # function is idempotent and safe to run on already-smartened prose.
    text = text.replace(LEFT_DOUBLE_QUOTE, '"')
    text = text.replace(RIGHT_DOUBLE_QUOTE, '"')
    text = text.replace(LEFT_SINGLE_QUOTE, "'")
    text = text.replace(RIGHT_SINGLE_QUOTE, "'")

    # Contractions and decade shorthand ("the '90s") always close.
    text = _CONTRACTION_RE.sub(r"\1" + RIGHT_SINGLE_QUOTE + r"\2", text)
    text = _DECADE_RE.sub(RIGHT_SINGLE_QUOTE + r"\1", text)

    text = _convert_quote_chars(text)

    # Wrapped-line joins can leave a stray space before a closing double quote.
    return _SPACE_BEFORE_CLOSE_RE.sub(RIGHT_DOUBLE_QUOTE, text)
