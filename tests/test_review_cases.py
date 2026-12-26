"""The mutation cases of the independent code review (F02-F05), one test each.

Statuses are plain strings so this file also runs against the matcher before the fixes;
each `wrong` case below scored "survived" (or crashed) there. Positive controls (`right`)
must hold before and after.
"""

from __future__ import annotations

from typing import Any

import pytest

from fact_survival.corpus import fixtures_root, load_fixture
from fact_survival.facts import parse_facts
from fact_survival.matcher import match
from fact_survival.paths import run_raw_markdownify

URL = "https://site.example/docs/page/"


def facts(*entries: dict[str, Any]) -> Any:
    return parse_facts({"page": "t", "url": URL, "facts": list(entries)})


def status(fs: Any, markdown: str, fact_id: str) -> str:
    return {o.fact_id: o.status for o in match(fs, markdown)}[fact_id]


TEAM = {"id": "team", "kind": "number", "value": "$29", "label": "Team"}
PERSONAL = {"id": "personal", "kind": "number", "value": "$0", "label": "Personal"}


# F02: binding scope -------------------------------------------------------------------


def test_f02_sibling_item_does_not_lend_its_label() -> None:
    assert status(facts(TEAM), "- Team: $49\n- Personal: $29\n", "team") != "survived"


@pytest.mark.parametrize(
    "markdown",
    [
        "- Team: $49\n- Personal: $29\n",
        "## Team\n\n$49 per month\n\nPersonal: $29\n",
        "Team: $49\n\nThe plans differ in seats.\n\nPostage: $29\n",
        "## Team\n\n$29 per month\n",
        "Team: $29. Personal: $0.\n",
    ],
)
def test_f02_survival_is_invariant_to_an_unrelated_declaration(markdown: str) -> None:
    alone = status(facts(TEAM), markdown, "team")
    with_other = status(facts(TEAM, PERSONAL), markdown, "team")
    assert alone == with_other


def test_f02_separate_paragraphs_with_their_own_labels() -> None:
    md = "Team: $49\n\nThe plans differ in seats.\n\nPostage: $29\n"
    assert status(facts(TEAM), md, "team") != "survived"


def test_f02_right_value_under_its_heading_still_survives() -> None:
    assert status(facts(TEAM), "## Team\n\n$29 per month\n", "team") == "survived"


# F03: whole numeric tokens -------------------------------------------------------------


def _dawn_raw() -> tuple[Any, str]:
    fixture = load_fixture(fixtures_root() / "third_party" / "wikipedia-dawn.html")
    markdown = run_raw_markdownify(fixture.html.read_text(encoding="utf-8")).markdown
    assert markdown is not None
    return fixture.facts, markdown


def test_f03_compound_unit_on_a_real_output() -> None:
    fs, markdown = _dawn_raw()
    assert status(fs, markdown, "vesta-survey-length") == "survived"
    assert markdown.count("14-month") >= 1
    mutated = markdown.replace("14-month", "14-second")
    assert status(fs, mutated, "vesta-survey-length") != "survived"


@pytest.mark.parametrize(
    "written", ["Team: 29e3 per month", "Team: \u2212 29 per month", "Team: -29 per month"]
)
def test_f03_exponent_and_sign_are_part_of_the_number(written: str) -> None:
    assert status(facts(TEAM), written, "team") != "survived"


def test_f03_unit_must_match() -> None:
    fs = facts({"id": "u", "kind": "number", "value": "16 KB", "label": "URL size"})
    assert status(fs, "URL size: 16 MB", "u") != "survived"
    assert status(fs, "URL size: 16 KB", "u") == "survived"


@pytest.mark.parametrize("written", ["\u22121,299.00", "\u22121\u202f299", "-1299"])
def test_f03_negative_controls_still_match(written: str) -> None:
    fs = facts({"id": "n", "kind": "number", "value": "\u22121,299", "label": "Balance"})
    assert status(fs, f"Balance: {written}", "n") == "survived"


# F04: links ----------------------------------------------------------------------------

LIMITS = {"id": "l", "kind": "title_link", "value": "Limits", "link": "../plans/#free"}


def test_f04_declared_fragment_is_preserved() -> None:
    assert status(facts(LIMITS), "[Limits](../plans/#paid)", "l") != "survived"
    assert status(facts(LIMITS), "[Limits](../plans/#free)", "l") == "survived"


def test_f04_code_literal_is_not_a_link() -> None:
    assert status(facts(LIMITS), "Write `[Limits](../plans/#free)` in your page.", "l") != (
        "survived"
    )


def test_f04_reference_style_link() -> None:
    md = "See [Limits][free] for details.\n\n[free]: ../plans/#free\n"
    assert status(facts(LIMITS), md, "l") == "survived"


def test_f04_malformed_neighbour_does_not_abort_scoring() -> None:
    md = "[Broken](http://[::1) and [Limits](../plans/#free)"
    assert status(facts(LIMITS), md, "l") == "survived"


def test_f04_two_sections_on_one_page() -> None:
    md = "## Paid\n\n[Limits](../plans/#paid)\n\n## Free\n\n[Limits](../plans/#free)\n"
    assert status(facts(LIMITS), md, "l") == "survived"
    only_paid = "## Paid\n\n[Limits](../plans/#paid)\n\n## Free\n\nLimits\n"
    assert status(facts(LIMITS), only_paid, "l") != "survived"


# F05: tables ---------------------------------------------------------------------------

SEATS = {"id": "s", "kind": "table_cell", "value": "15", "row": "Seats", "column": "Team"}


def test_f05_another_cell_cannot_impersonate_the_row_key() -> None:
    md = (
        "| Feature | Starter | Team | Note |\n| --- | --- | --- | --- |\n"
        "| Storage | 5 GB | 15 | Seats |\n"
    )
    assert status(facts(SEATS), md, "s") != "survived"


def test_f05_table_without_outer_pipes() -> None:
    md = "Feature | Starter | Team\n--- | --- | ---\nSeats | 3 | 15\n"
    assert status(facts(SEATS), md, "s") == "survived"


def test_f05_linearised_is_not_attached_to_a_wrong_row() -> None:
    assert status(facts(SEATS), "- Seats: Team: 15\n", "s") == "linearised"
