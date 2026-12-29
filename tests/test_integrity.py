"""Fixture selection and errors must not silently change a denominator."""

import json
from pathlib import Path

import pytest

from fact_survival import cli, nodejs, readme
from fact_survival.corpus import DEMO_FIXTURE, fixtures_root
from fact_survival.facts import FactsError, load_facts

PAGE = fixtures_root() / DEMO_FIXTURE
YAML = """page: example
url: https://example.test/
facts:
  - id: plan
    kind: label_value
    label: Plan
    value: Starter
"""


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("page: first\n" + YAML, "duplicate key 'page'"),
        (YAML + "    value: Premium\n", "duplicate key 'value'"),
        (YAML + "    contrl: negative\n", "unknown fact field"),
        (YAML.replace("Starter", "[a, b]"), "must be text"),
        (YAML.replace("Starter", "false"), "quote literal"),
        (YAML.replace("Starter", ".nan"), "finite number"),
        (YAML.replace("Starter", "!!python/object:invalid {}"), "not valid YAML"),
    ],
)
def test_ambiguous_yaml(tmp_path: Path, text: str, message: str) -> None:
    facts = tmp_path / "example.facts.yaml"
    facts.write_text(text)
    with pytest.raises(FactsError, match=message):
        load_facts(facts)


def test_literal_boolean_and_numeric_values(tmp_path: Path) -> None:
    p = tmp_path / "example.facts.yaml"
    for text, expected in (("'false'", "false"), ("12", "12")):
        p.write_text(YAML.replace("Starter", text))
        assert load_facts(p).facts[0].value == expected


@pytest.mark.parametrize("problem", ["duplicate", "orphan", "empty", "wrong-path"])
def test_invalid_selection_before_extraction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, problem: str
) -> None:
    def fail(*args: object) -> None:
        pytest.fail("invalid inputs should not start extraction")

    monkeypatch.setattr(cli, "run_fixture", fail)
    extra = [str(tmp_path)]
    if problem == "duplicate":
        extra = [str(PAGE)]
    elif problem == "orphan":
        (tmp_path / "gone.facts.yaml").write_text(YAML)
    elif problem == "wrong-path":
        extra = ["--path", "trafilatura", "--show-output", "mcp-fetch"]
    assert cli.main(["run", str(PAGE), *extra]) == 2


def test_strict_run_keeps_machine_readable_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(nodejs, "node_version", lambda: None)
    args = ["run", str(PAGE), "--path", "readability-js", "--json"]
    assert cli.main(args) == 0
    normal = capsys.readouterr()
    assert cli.main([*args, "--strict"]) == 1
    strict = capsys.readouterr()
    assert json.loads(strict.out) == json.loads(normal.out)
    assert "readability-js" in strict.err
    assert cli.main(["run", str(PAGE), "--path", "markdown-route", "--strict"]) == 0


@pytest.mark.parametrize("bad", ['"kept": true', '"kept": 0, "kept": 1', '"kept": 1.0'])
def test_json_verification_checks_types_and_keys(bad: str) -> None:
    fresh = '{"versions": {"node": "24"}, "kept": 1}'
    assert not readme.same_results('{"versions": {}, ' + bad + "}", fresh)
    assert readme.same_results('{"kept": 1, "versions": {"node": "26"}}', fresh)


@pytest.mark.parametrize("cmd", ["{url} fetch", "agent '"])
def test_agent_url_cannot_choose_executable(cmd: str) -> None:
    with pytest.raises(FactsError, match="--cmd"):
        cli.agent_argv(cmd, "https://example.test/")
