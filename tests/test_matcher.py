from typing import Any

import pytest

from fact_survival.facts import parse_facts
from fact_survival.matcher import LINEARISED, MISBOUND, MISSING, NOT_APPLICABLE, SURVIVED, match


def facts(*entries: dict[str, Any]) -> Any:
    return parse_facts(
        {"page": "t", "url": "https://site.example/docs/page/", "facts": list(entries)}
    )


PRICES = facts(
    {"id": "starter", "kind": "number", "value": "$9", "label": "Starter"},
    {"id": "team", "kind": "number", "value": "$29", "label": "Team"},
)


def statuses(fs: Any, markdown: str | None) -> dict[str, tuple[str, str]]:
    return {o.fact_id: (o.status, o.bound_to) for o in match(fs, markdown)}


def test_value_under_its_heading_survives() -> None:
    md = "## Starter\n\n$9 per month\n\n## Team\n\n$29 per month\n"
    assert statuses(PRICES, md) == {"starter": (SURVIVED, ""), "team": (SURVIVED, "")}


def test_lost_heading_binds_value_to_previous_label() -> None:
    md = "## Starter\n\n$9 per month\n\n$29 per month\n"
    assert statuses(PRICES, md)["team"] == (MISBOUND, "label 'Starter'")


def test_value_with_no_label_before_it() -> None:
    md = "$9 per month\n\n## Starter\n"
    assert statuses(PRICES, md)["starter"] == (MISBOUND, "no label")


def test_welded_labels_pair_positionally() -> None:
    # Label-value welding: labels first, values after, in one block. Binding cannot use the
    # other declared labels, so "Team" meets "$9" first and is paired with it.
    md = "Starter Team $9 $29\n"
    result = statuses(PRICES, md)
    assert result["starter"] == (SURVIVED, "")
    assert result["team"] == (MISBOUND, "label 'Team' is followed by '$9' first")


def test_missing_value() -> None:
    assert statuses(PRICES, "## Starter\n\nfree\n")["starter"] == (MISSING, "")


def test_not_applicable_when_path_has_no_output() -> None:
    assert {s for s, _ in statuses(PRICES, None).values()} == {NOT_APPLICABLE}


def test_walk_back_stops_at_a_table() -> None:
    md = "| Starter | Team |\n| --- | --- |\n| a | b |\n\n$29 per month\n"
    assert statuses(PRICES, md)["team"] == (MISBOUND, "no label")


def test_row_only_looks_inside_itself() -> None:
    fs = facts({"id": "pop", "kind": "number", "value": "8,804,190", "label": "Population"})
    md = "| Population | 8,804,190 |\n| --- | --- |\n| Area | 783.8 km2 |\n"
    assert statuses(fs, md)["pop"] == (SURVIVED, "")
    md_split = "Population\n\n| Area | 8,804,190 |\n| --- | --- |\n"
    assert statuses(fs, md_split)["pop"] == (MISBOUND, "no label")


def test_label_value_text() -> None:
    fs = facts(
        {"id": "size", "kind": "label_value", "value": "100 MB", "label": "Maximum request size"}
    )
    assert statuses(fs, "Maximum request size\n: 100 MB\n")["size"] == (SURVIVED, "")
    assert statuses(fs, "**Maximum request size**: 100\u00a0MB")["size"] == (SURVIVED, "")


TABLE = facts(
    {"id": "seats", "kind": "table_cell", "value": "15", "row": "Seats", "column": "Team"}
)


def test_table_cell_survives() -> None:
    md = "| Feature | Starter | Team |\n| --- | --- | --- |\n| Seats | 3 | 15 |\n"
    assert statuses(TABLE, md)["seats"] == (SURVIVED, "")


def test_table_cell_in_wrong_column() -> None:
    md = "| Feature | Starter | Team |\n| --- | --- | --- |\n| Seats | 15 | 3 |\n"
    assert statuses(TABLE, md)["seats"] == (MISBOUND, "row 'seats', column 'starter'")


def test_table_cell_flattened_into_text() -> None:
    assert statuses(TABLE, "Seats 3 15\n")["seats"] == (
        LINEARISED,
        "outside any table, with its row key",
    )
    assert statuses(TABLE, "We have 15 desks.\n")["seats"] == (
        MISSING,
        "the value occurs only outside any table, without its row key",
    )
    assert statuses(TABLE, "Seats in Team: 15\n")["seats"] == (
        LINEARISED,
        "outside any table, with its row and column keys",
    )


LINK = facts(
    {
        "id": "guide",
        "kind": "title_link",
        "value": "Backups that restore",
        "link": "/guides/backups/",
    }
)


@pytest.mark.parametrize(
    ("md", "expected"),
    [
        ("### [Backups that restore](/guides/backups/)", (SURVIVED, "")),
        ("[Backups that restore](https://site.example/guides/backups)", (SURVIVED, "")),
        ("[Backups that restore](../../guides/backups/)", (SURVIVED, "")),
        (
            "[![](/img/b.png)](/guides/backups/)\n\n### Backups that restore",
            (MISBOUND, "link on an image"),
        ),
        ("### Backups that restore", (MISBOUND, "no link")),
        ("[Backups that restore](/guides/other/)", (MISBOUND, "link to /guides/other/")),
        ("nothing here", (MISSING, "")),
    ],
)
def test_title_link(md: str, expected: tuple[str, str]) -> None:
    assert statuses(LINK, md)["guide"] == expected


def test_column_key_ignores_a_glued_footnote_marker() -> None:
    fs = facts(
        {
            "id": "r",
            "kind": "table_cell",
            "value": "100,000 per day",
            "row": "Free",
            "column": "Requests",
        }
    )
    md = "| | Requests1, 2, 3, 4 | Duration |\n|---|---|---|\n| Free | 100,000 per day | none |\n"
    assert statuses(fs, md)["r"] == (SURVIVED, "")


def test_caption_row_then_real_header() -> None:
    # trafilatura writes a table caption as a first header row, then the real header.
    md = (
        "| Timeline of Fortran |  |\n|---|---|\n| Year | Informal name |\n|---|---|\n"
        "| 1957 | FORTRAN |\n"
    )
    fs = facts(
        {
            "id": "y",
            "kind": "table_cell",
            "value": "FORTRAN",
            "row": "1957",
            "column": "Informal name",
        }
    )
    assert statuses(fs, md)["y"] == (SURVIVED, "")


def test_evidence_is_centred_on_the_value() -> None:
    fs = facts({"id": "p", "kind": "number", "value": "99", "label": "Population"})
    md = "Population is measured. " + "Filler words here. " * 40 + "Team: 99 now."
    (outcome,) = match(fs, md)
    assert outcome.status == MISBOUND
    assert outcome.evidence.startswith("…") and "Team: 99 now." in outcome.evidence
    assert len(outcome.evidence) <= 242


@pytest.mark.parametrize("omit", [False, True])
def test_similar_plans_cannot_rescue_a_changed_cell(omit: bool) -> None:
    """The two GitHub Free plans share a quota. Mutate the personal plan only."""
    from fact_survival.corpus import fixtures_root, load_fixture

    page = load_fixture(fixtures_root() / "third_party/github-actions-billing.html")
    assert page.markdown is not None
    original = page.markdown.read_text(encoding="utf-8")
    personal = next(line for line in original.splitlines() if line.startswith("| GitHub Free  "))
    assert statuses(page.facts, original)["free-artifact-storage"][0] == SURVIVED
    changed = (
        original.replace(personal + "\n", "")
        if omit
        else original.replace(personal, personal.replace("500 MB", "501 MB"))
    )
    assert changed != original
    scored = statuses(page.facts, changed)
    assert scored["free-org-artifact-storage"][0] == SURVIVED
    assert scored["free-artifact-storage"][0] == MISBOUND


@pytest.mark.parametrize(
    ("row", "column"),
    [("Guest Seats", "Team"), ("Seats", "Team Plus"), ("Seats", "Team2")],
)
def test_whole_table_keys(row: str, column: str) -> None:
    md = f"| Feature | {column} |\n| --- | --- |\n| {row} | 15 |\n"
    assert statuses(TABLE, md)["seats"][0] == MISBOUND


def test_references_are_not_part_of_the_table_key() -> None:
    md = "| Feature | Team [2] |\n| --- | --- |\n| Seats^[d] | 15 |\n"
    assert statuses(TABLE, md)["seats"][0] == SURVIVED


@pytest.mark.parametrize("price", ["-$29", "\u2212$29", "\u2212 $29", "$29,0001", "$29,99"])
def test_a_different_amount_cannot_match_the_price(price: str) -> None:
    assert statuses(PRICES, f"Team: {price}")["team"][0] == MISSING


def test_sign_before_currency_is_preserved_in_declarations_too() -> None:
    balance = facts({"id": "b", "kind": "number", "value": "-€29", "label": "Balance"})
    assert statuses(balance, "Balance: €29")["b"][0] == MISSING
    assert statuses(balance, "Balance: €-29")["b"][0] == SURVIVED
    assert statuses(PRICES, "## Team\n\n- $29")["team"][0] == SURVIVED


def test_price_before_a_preposition_still_owns_its_label() -> None:
    md = "Team: $49 per month. Save $29 on annual billing."
    assert statuses(PRICES, md)["team"][0] == MISBOUND
    assert statuses(PRICES, "Team: $29 per month")["team"][0] == SURVIVED


def test_escaped_opening_bracket_is_a_literal_not_a_link() -> None:
    target = "[Backups that restore](/guides/backups/)"
    assert statuses(LINK, "\\" + target)["guide"][0] == MISBOUND
    assert statuses(LINK, "\\\\" + target)["guide"][0] == SURVIVED


@pytest.mark.parametrize(
    ("expected", "changed"),
    [("16 MB", "16 Mb"), ("5 MiB", "5 Mib"), ("1 GB/s", "1 Gb/s"), ("2 mW", "2 MW")],
)
def test_unit_case_survives_label_case_folding(expected: str, changed: str) -> None:
    fs = facts({"id": "x", "kind": "number", "label": "Limit", "value": expected})
    assert statuses(fs, "LIMIT: " + expected)["x"][0] == SURVIVED
    assert statuses(fs, "LIMIT: " + changed)["x"][0] == MISSING
