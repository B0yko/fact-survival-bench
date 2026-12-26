from decimal import Decimal

import pytest

from fact_survival.normalize import normalize, number_spans, parse_number, phrase_spans


@pytest.mark.parametrize(
    ("raw", "number"),
    [
        ("$1,299.00", Decimal("1299")),
        ("1,299", Decimal("1299")),
        ("1\u202f299", Decimal("1299")),  # narrow no-break space
        ("1\u00a0299", Decimal("1299")),  # no-break space
        ("1'299", Decimal("1299")),
        ("\u22123.5", Decimal("-3.5")),  # unicode minus
        ("\u20133.5", Decimal("-3.5")),  # en dash used as a minus
        ("€4,812,000", Decimal("4812000")),
        ("100K+", Decimal("100")),
        ("71.4%", Decimal("71.4")),
    ],
)
def test_parse_number(raw: str, number: Decimal) -> None:
    assert parse_number(raw) == number


@pytest.mark.parametrize("raw", ["12 to 15", "v2.1.3", "no digits", "1.2.3"])
def test_parse_number_rejects_non_single_numbers(raw: str) -> None:
    assert parse_number(raw) is None


def test_plain_space_is_not_a_thousands_separator() -> None:
    # "3 500" could be "3" and "500" ("up to 3 500-word essays"); only no-break and thin
    # spaces group digits.
    assert number_spans(normalize("Up to 3 500 users"), Decimal("3500")) == []


def test_number_tokens_respect_boundaries() -> None:
    text = normalize("v2 costs $29, version 1.29 costs 2900 and 5GB is 5")
    assert len(number_spans(text, Decimal("29"))) == 1
    assert len(number_spans(text, Decimal("5"))) == 2  # "5gb" and "5"
    assert number_spans(text, Decimal("2")) == []  # glued to "v"


def test_glued_footnote_digit_changes_the_number() -> None:
    # A plain <sup>1</sup> after "4,812,000" extracts as "4,812,0001": not the number.
    assert number_spans(normalize("Revenue: €4,812,0001"), Decimal("4812000")) == []


def test_markdown_markup_is_ignored_on_both_sides() -> None:
    assert normalize("**Max\\_conn**: `100`") == normalize("max_conn: 100")
    assert normalize("“Quoted”\u00a0text") == '"quoted" text'


def test_phrase_spans_use_word_boundaries() -> None:
    text = normalize("Pro and Product and pro.")
    assert len(phrase_spans(text, "pro")) == 2
    assert phrase_spans(text, "") == []


def test_units_must_follow_a_declared_number() -> None:
    from fact_survival.normalize import number_unit

    assert number_unit("16 KB") == "KB"
    assert number_unit("16 Kb") == "Kb"
    assert number_unit("$29") == ""
    assert number_unit("10%") == "%"
    text = normalize("Up to 16 MB, or 16 per row; statements up to 16KB")
    assert len(number_spans(text, Decimal("16"), "KB")) == 1
    assert not number_spans(text, Decimal("16"), "kb")
    assert len(number_spans(text, Decimal("16"))) == 3


def test_hyphenated_words_are_one_word() -> None:
    assert phrase_spans(normalize("no-cache"), "no") == []
    assert len(phrase_spans(normalize("No, no-cache"), "no")) == 1


def test_superscript_written_three_ways() -> None:
    for written in ("22.26 km2", "22.26 km <sup>2</sup>", "22.26 km^2"):
        from fact_survival.mdblocks import parse

        (block,) = parse(written)
        assert phrase_spans(block.text, normalize("22.26 km2")), written
    # Digits after digits are not exponents: a glued footnote still changes a number.
    assert phrase_spans(normalize("4,812,0001"), normalize("4,812,000")) == []


def test_space_inside_brackets() -> None:
    assert normalize("\\[ Ar\\] 3d2 ( note )") == "[ar] 3d2 (note)"


def test_minus_at_start_of_declaration_keeps_its_sign() -> None:
    assert parse_number("\u2212 29") == Decimal("-29")
    assert normalize("10 \u2013 20") == "10 - 20"
