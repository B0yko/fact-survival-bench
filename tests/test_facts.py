from pathlib import Path
from typing import Any

import pytest

from fact_survival.facts import FactsError, load_facts, parse_facts


def base(**fact: Any) -> dict[str, Any]:
    entry = {"id": "f", "kind": "number", "value": "1", "label": "L"}
    entry.update(fact)
    return {"page": "p", "url": "https://x.example/", "facts": [entry]}


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ([], "expected a mapping"),
        ({"page": "p", "url": "u", "facts": []}, "non-empty list"),
        (base(kind="score"), "kind must be one of"),
        (base(label=None), "'label' is required"),
        (base(value="12 to 15"), "is not one number"),
        (base(kind="title_link", label=None), "'link' is required"),
        (base(kind="table_cell", row="r"), "'column' is required"),
        (base(control="maybe"), "control must be"),
    ],
)
def test_invalid_facts(data: Any, message: str) -> None:
    with pytest.raises(FactsError, match=message):
        parse_facts(data)


def test_duplicate_ids() -> None:
    data = base()
    data["facts"].append(dict(data["facts"][0]))
    with pytest.raises(FactsError, match="duplicate id"):
        parse_facts(data)


def test_load_reports_yaml_errors(tmp_path: Path) -> None:
    bad = tmp_path / "x.facts.yaml"
    bad.write_text("facts: [link: /a?b}")
    with pytest.raises(FactsError, match="not valid YAML"):
        load_facts(bad)


def test_labels_keep_declared_spelling() -> None:
    fs = parse_facts(base(label="Team  Plan"))
    assert fs.labels == ("team plan",)
    assert fs.label_names == {"team plan": "Team  Plan"}


def test_malformed_declared_link_is_a_facts_error() -> None:
    # An ERROR outcome for one declaration discards the whole page from path totals.
    with pytest.raises(FactsError, match="link"):
        parse_facts(base(kind="title_link", value="Plans", link="https://[broken"))
