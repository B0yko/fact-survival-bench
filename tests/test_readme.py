"""The result generator must not accept a benchmark it cannot reproduce."""

from dataclasses import replace
from pathlib import Path

import pytest

from fact_survival import paths, readme
from fact_survival.corpus import (
    Fixture,
    FixtureResult,
    PathResult,
    fixtures_root,
    load_fixture,
    outcomes_for,
)
from fact_survival.facts import Fact, FactSet
from fact_survival.matcher import MISBOUND, SURVIVED
from fact_survival.report import claim_line


def _block(name: str, body: str) -> str:
    return f"<!-- fact-survival:begin {name} -->\n{body}\n<!-- fact-survival:end {name} -->\n"


@pytest.mark.parametrize(
    "extra",
    [
        "Main table: 17 open-licensed snapshots.",
        "The first screen's 8 of 19 links are 10/21 here.",
        "The score was **99%**.",
        _block("claim", "stale"),
        _block("retired-table", "obsolete"),
        "<!-- fact-survival:begin claim -->",
        "<!-- fact-survival:end retired-table -->",
    ],
)
def test_check_rejects_unmanaged_claims(tmp_path: Path, extra: str) -> None:
    target = tmp_path / "README.md"
    blocks = {"claim": "fresh\n"}
    target.write_text(extra + "\n" + _block("claim", "fresh"))
    assert readme.check(target, blocks), "a fresh block must not hide a second claim"


@pytest.mark.parametrize("committed", ["[]", "null", '{"versions": []}'])
def test_invalid_results_are_a_difference_not_a_crash(committed: str) -> None:
    assert not readme.same_results(committed, '{"versions": {}}')


def _score(fixture: Fixture, *outputs: paths.PathOutput) -> FixtureResult:
    return FixtureResult(
        fixture,
        {o.path: PathResult(o, outcomes_for(fixture.facts, o)) for o in outputs},
    )


def test_a_full_only_match_does_not_locate_the_text_beyond_the_cut() -> None:
    # Title in the first line; only the reference definition lies outside the window.
    fact = Fact("plans", "title_link", "Plans", link="/plans")
    fs = FactSet("site", "https://example.test/", (fact,))
    fixture = Fixture("site", "third_party", Path("test.html"), None, fs, True)
    md = "[Plans][ref]\n\n" + "x" * paths.FETCH_DEFAULT_MAX_LENGTH + "\n\n[ref]: /plans"
    full = paths.run_mcp_fetch("", md)
    prefix = paths.first_window(full)
    result = _score(fixture, full, prefix)
    assert result.paths[full.path].outcomes[0].status == SURVIVED
    assert result.paths[prefix.path].outcomes[0].status == MISBOUND
    line = claim_line([result], {})
    assert "appear only beyond" not in line
    assert "1 matched only in the full" in line


def test_example_excludes_controls_and_uses_each_snapshots_denominator() -> None:
    def snapshot(side: str) -> FixtureResult:
        page = load_fixture(fixtures_root() / f"example/boiko-work-{side}.html")
        if side == "before":
            first, *rest = page.facts.facts
            first = replace(first, control="positive")
            page = replace(page, facts=replace(page.facts, facts=(first, *rest)))
        assert page.markdown is not None
        return _score(
            page, paths.PathOutput("readability-js", page.markdown.read_text(), paths.ENGINE_JS)
        )

    text = readme.example_finding([snapshot("before"), snapshot("after")])
    assert "18 of 18 project links" in text
    assert "19 of 19 after" in text
    assert "20/20" in text and "21/21" in text


def test_failed_paths_cannot_be_described_as_lossless() -> None:
    page = load_fixture(fixtures_root() / "third_party/github-actions-billing.html")
    failed = paths.PathOutput("readability-js", None, "not run", error="missing")
    result = _score(page, failed)
    output = readme.blocks([result], "demo", {})
    assert "`readability-js`: no scored declarations." in output["main-table"]


def test_update_cannot_silently_leave_a_stale_claim(tmp_path: Path) -> None:
    target = tmp_path / "README.md"
    original = _block("claim", "old") + "\nThe score is 80%.\n"
    target.write_text(original)
    with pytest.raises(ValueError, match="outside"):
        readme.update(target, {"claim": "fresh\n"})
    assert target.read_text() == original
