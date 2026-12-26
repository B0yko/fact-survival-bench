"""The bundled fixtures: controls, the misbinding fixture, the worked example, licences."""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path

import pytest

from fact_survival import nodejs
from fact_survival.corpus import (
    Fixture,
    FixtureResult,
    discover,
    fixtures_root,
    load_fixture,
    run_fixture,
)
from fact_survival.matcher import ERROR, MISBOUND, SURVIVED
from fact_survival.paths import PATH_NAMES

from .conftest import needs_readability_js

ROOT = fixtures_root()


@cache
def result(relative: str) -> FixtureResult:
    return run_fixture(load_fixture(ROOT / relative))


def outcome(r: FixtureResult, path: str, fact_id: str) -> tuple[str, str]:
    ids = [f.id for f in r.fixture.facts.facts]
    o = r.paths[path].outcomes[ids.index(fact_id)]
    return o.status, o.bound_to


def test_positive_controls_survive_every_path() -> None:
    """Every path that ran keeps the positive controls; a path that did not run (Readability.js
    without Node.js) reports an error, never a lost control."""
    r = result("authored/controls.html")
    for path in PATH_NAMES:
        ran = not r.paths[path].output.error
        for fact in ("support-hours", "first-reply"):
            assert outcome(r, path, fact)[0] == (SURVIVED if ran else ERROR), (path, fact)
    if nodejs.ready_dir() is not None:
        assert all(not pr.output.error for pr in r.paths.values())


def test_negative_controls_are_reported_not_counted() -> None:
    from fact_survival.report import matrix, totals

    r = result("authored/controls.html")
    assert "escalation-code (negative control)" in matrix(r)
    # Controls never enter totals: this fixture has only controls.
    assert all(c.applicable == 0 for c in totals([r]).values())
    # Readabilipy ignores the hidden attribute: the fact is in its output.
    assert outcome(r, "readabilipy", "escalation-code")[0] == SURVIVED


def test_repeated_labels_bind_each_price_to_the_previous_card() -> None:
    r = result("authored/repeated-labels.html")
    for path in ("readabilipy", "trafilatura", "raw-markdownify"):
        assert outcome(r, path, "compact-price") == (MISBOUND, "no label")
        assert outcome(r, path, "long-price") == (MISBOUND, "label 'Aurora Compact'")
        assert outcome(r, path, "family-price") == (MISBOUND, "label 'Aurora Long'")
    assert outcome(r, "markdown-route", "long-price") == (SURVIVED, "")


@needs_readability_js
def test_repeated_labels_on_readability_js() -> None:
    r = result("authored/repeated-labels.html")
    assert r.paths["readability-js"].output.engine == "Readability.js"
    assert outcome(r, "readability-js", "long-price") == (MISBOUND, "label 'Aurora Compact'")


@needs_readability_js
def test_boiko_work_example_direction() -> None:
    """Readability.js loses most project tiles before the 22.11 fix and keeps them after."""
    before = result("example/boiko-work-before.html")
    after = result("example/boiko-work-after.html")

    def kept(r: FixtureResult) -> int:
        tiles = [f.id for f in r.fixture.facts.facts if f.kind == "title_link"]
        return sum(outcome(r, "readability-js", t)[0] == SURVIVED for t in tiles)

    assert kept(before) < 19 / 2
    assert kept(after) == 19


def test_every_fixture_loads_and_markdown_versions_keep_every_fact() -> None:
    """The owner's Markdown version is the reference: every declared fact survives it."""
    fixtures = discover()
    assert {f.group for f in fixtures} >= {"authored", "example"}
    for fixture in fixtures:
        if fixture.markdown is None or fixture.group == "third_party":
            continue
        r = run_fixture(fixture, only=("markdown-route",))
        for fact, o in zip(fixture.facts.facts, r.paths["markdown-route"].outcomes, strict=True):
            if fact.control != "negative":
                assert o.status == SURVIVED, (fixture.name, fact.id, o)


def _third_party() -> list[Fixture]:
    return [f for f in discover() if f.group == "third_party"]


def test_third_party_facts_survive_the_control_path() -> None:
    """Facts are declared correctly: the whole-page conversion keeps every one of them."""
    for fixture in _third_party():
        r = run_fixture(fixture, only=("raw-markdownify",))
        for fact, o in zip(fixture.facts.facts, r.paths["raw-markdownify"].outcomes, strict=True):
            assert o.status == SURVIVED, (fixture.name, fact.id, o)


def test_every_third_party_fixture_has_its_licence_recorded() -> None:
    licences = (ROOT / "LICENSES.md").read_text(encoding="utf-8")
    rows = {}
    for line in licences.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 7 and cells[0] not in ("fixture", "---") and not set(cells[0]) <= {"-"}:
            rows[cells[0]] = cells
    for fixture in _third_party():
        assert fixture.name in rows, f"{fixture.name} missing from fixtures/LICENSES.md"
        _, url, retrieved, licence, licence_url, attribution, _ = rows[fixture.name]
        assert url.startswith("https://"), fixture.name
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", retrieved), fixture.name
        assert licence and licence_url.startswith("https://") and attribution, fixture.name
        assert fixture.facts.meta.get("licence"), fixture.name


def test_third_party_corpus_size() -> None:
    fixtures = _third_party()
    if not fixtures:
        pytest.skip("third-party corpus not present")
    assert len(fixtures) >= 12


def test_runs_are_deterministic() -> None:
    fixture = load_fixture(ROOT / "authored/pricing-table.html")
    a, b = run_fixture(fixture), run_fixture(fixture)
    for path in PATH_NAMES:
        assert a.paths[path].output.markdown == b.paths[path].output.markdown
        assert a.paths[path].outcomes == b.paths[path].outcomes


def test_fixture_files_are_utf8(tmp_path: Path) -> None:
    for fixture in discover():
        fixture.html.read_text(encoding="utf-8")


# An address with a letters-only top-level domain that is not a file extension ("logo@2x.png").
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})\b")
_NOT_DOMAINS = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".avif")
_ALLOWED = ("example.com", "example.org", "example.net", "users.noreply.github.com")


def test_fixtures_hold_no_personal_email_address() -> None:
    """Personal contact addresses are redacted to contact@example.com (fixtures/LICENSES.md)."""
    found = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or path.suffix not in (".html", ".md", ".yaml"):
            continue
        for m in _EMAIL.finditer(path.read_text(encoding="utf-8")):
            domain = m.group(1).lower()
            if domain.endswith(_NOT_DOMAINS) or domain.endswith(_ALLOWED):
                continue
            found.append(f"{path.relative_to(ROOT)}: <masked>@{domain}")
    assert found == []


def test_no_declared_fact_uses_the_redacted_address() -> None:
    for fixture in discover():
        for fact in fixture.facts.facts:
            fields = (fact.value, fact.label, fact.link, fact.row, fact.column)
            used = any(f and "contact@example.com" in f for f in fields)
            assert not used, (fixture.name, fact.id)
