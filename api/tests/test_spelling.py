"""Tests for the American-to-British spelling conversion service."""

from unittest.mock import Mock, patch

import httpx
import pytest
import services.spelling as spelling
from services.spelling import convert_to_british, count_american_spellings


@pytest.fixture(autouse=True)
def _no_languagetool_by_default(monkeypatch):
    # Pin dictionary-only behaviour regardless of whether this suite happens
    # to run somewhere LANGUAGETOOL_URL is genuinely set (e.g. the dev
    # container once wired to the languagetool service) — tests that want
    # the LanguageTool path override this explicitly within their own scope.
    monkeypatch.setattr(spelling, "LANGUAGETOOL_URL", "")


def test_counts_known_american_spellings():
    text = "The color of the armor was analyzed by the defense team."
    assert count_american_spellings(text) == 4


def test_count_zero_for_empty_content():
    assert count_american_spellings("") == 0
    assert count_american_spellings(None) == 0


def test_count_zero_for_already_british_text():
    assert count_american_spellings("The colour of the armour was analysed.") == 0


def test_converts_lowercase_word():
    assert convert_to_british("the color is red") == "the colour is red"


def test_preserves_capitalised_case():
    assert convert_to_british("Color is important") == "Colour is important"


def test_preserves_all_caps():
    assert convert_to_british("COLOR IS IMPORTANT") == "COLOUR IS IMPORTANT"


def test_does_not_touch_unrelated_words():
    text = "The colonel colored the map."
    # "colored" -> "coloured", "colonel" is untouched (not in the dictionary)
    assert convert_to_british(text) == "The colonel coloured the map."


def test_handles_possessive_and_multiword_mappings():
    assert convert_to_british("the armor's northeast corner") == ("the armour's north-east corner")


def test_conversion_leaves_zero_american_spellings_after():
    text = "The color and armor were analyzed by the defense team."
    converted = convert_to_british(text)
    assert count_american_spellings(converted) == 0


def test_empty_content_returns_unchanged():
    assert convert_to_british("") == ""
    assert convert_to_british(None) is None


def test_does_not_convert_words_with_a_sense_that_matches_in_both_dialects():
    # These were removed from the dictionary because the American spelling
    # is also correct British English for a common sense of the word:
    # "draft" (a document), "discrete" (separate) is not even a spelling
    # variant of "discreet" (tactful), "tire" (to grow weary), "license"
    # (verb), "practice" (noun), "program" (a computer program).
    text = (
        "She read the draft again, a discrete task from the rest. "
        "It didn't tire her. The board would license the design once "
        "the practice was approved and the program compiled."
    )
    assert count_american_spellings(text) == 0
    assert convert_to_british(text) == text


def test_does_not_convert_manila_the_proper_noun():
    # "manila=manilla" was removed: it collided with Manila, the Philippine
    # capital, a plausible place name in prose. "gray=grey" has the same
    # class of proper-noun risk (e.g. a character surnamed Gray) but was
    # kept as an accepted tradeoff.
    text = "She flew to Manila last spring."
    assert count_american_spellings(text) == 0
    assert convert_to_british(text) == text


def _languagetool_response(spans: list[tuple[int, int]]) -> Mock:
    response = Mock()
    response.raise_for_status = Mock()
    response.json.return_value = {
        "matches": [{"offset": start, "length": end - start} for start, end in spans]
    }
    return response


def test_languagetool_not_configured_never_calls_out():
    text = "The color and armor were analyzed."
    with patch.object(spelling, "httpx") as mock_httpx:
        assert count_american_spellings(text) == 3
        mock_httpx.post.assert_not_called()


def test_languagetool_confirming_all_matches_keeps_them():
    text = "The color and armor were analyzed."
    spans = [
        (text.index("color"), text.index("color") + len("color")),
        (text.index("armor"), text.index("armor") + len("armor")),
        (text.index("analyzed"), text.index("analyzed") + len("analyzed")),
    ]
    with (
        patch.object(spelling, "LANGUAGETOOL_URL", "http://fake-lt:8010"),
        patch.object(spelling.httpx, "post", return_value=_languagetool_response(spans)),
    ):
        assert count_american_spellings(text) == 3
        assert convert_to_british(text) == "The colour and armour were analysed."


def test_languagetool_filters_out_unconfirmed_matches():
    # LanguageTool only confirms "color"; "armor" is left as-is (e.g. it
    # judged that occurrence correct in context, however that happens).
    text = "The color and armor were analyzed."
    span = (text.index("color"), text.index("color") + len("color"))
    with (
        patch.object(spelling, "LANGUAGETOOL_URL", "http://fake-lt:8010"),
        patch.object(spelling.httpx, "post", return_value=_languagetool_response([span])),
    ):
        assert count_american_spellings(text) == 1
        assert convert_to_british(text) == "The colour and armor were analyzed."


def test_languagetool_unreachable_falls_back_to_dictionary():
    text = "The color and armor were analyzed."
    with (
        patch.object(spelling, "LANGUAGETOOL_URL", "http://fake-lt:8010"),
        patch.object(spelling.httpx, "post", side_effect=httpx.ConnectError("refused")),
    ):
        assert count_american_spellings(text) == 3
        assert convert_to_british(text) == "The colour and armour were analysed."
