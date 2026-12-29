"""Fixtures on disk and running every path over them.

A fixture is three sibling files that share a stem:

    <stem>.html        the page as served
    <stem>.md          optional: the page's own Markdown version (the markdown-route path)
    <stem>.facts.yaml  the facts its owner declares

The facts file's `markdown_served` key says whether the site answers Accept: text/markdown
with that Markdown (it decides what the `mcp-fetch` path gets); default: whenever a .md
exists. Authored layouts set it to false: their .md is the owner's reference version.

Fixtures live in groups (`fixtures/<group>/`): `third_party` (the main table: open-licensed
pages, licences in `fixtures/LICENSES.md`), `authored` (one layout per failure) and
`example` (the worked example).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from .facts import FactsError, FactSet, load_facts
from .matcher import ERROR, Outcome, match
from .paths import PATH_NAMES, PathOutput, run_all

GROUPS = ("third_party", "authored", "example")
FACTS_SUFFIX = ".facts.yaml"
DEMO_FIXTURE = Path("authored") / "pricing-table.html"


@dataclass(frozen=True)
class Fixture:
    name: str
    group: str
    html: Path
    markdown: Path | None
    facts: FactSet
    markdown_served: bool = False


@dataclass
class PathResult:
    output: PathOutput
    outcomes: list[Outcome]


@dataclass
class FixtureResult:
    fixture: Fixture
    paths: dict[str, PathResult] = field(default_factory=dict)


def demo_result(results: list[FixtureResult]) -> FixtureResult | None:
    for r in results:
        if r.fixture.group == DEMO_FIXTURE.parent.name and r.fixture.name == DEMO_FIXTURE.stem:
            return r
    return None


def fixtures_root() -> Path:
    """The bundled fixtures: inside an installed wheel, else the source checkout's."""
    bundled = resources.files("fact_survival") / "_data" / "fixtures"
    if bundled.is_dir():
        return Path(str(bundled))
    return Path(__file__).resolve().parents[2] / "fixtures"


def facts_path_for(html: Path) -> Path:
    return html.with_name(html.name.removesuffix(".html") + FACTS_SUFFIX)


def load_fixture(html: Path, facts_file: Path | None = None, group: str = "") -> Fixture:
    html = html.resolve()
    if not html.is_file():
        raise FactsError(f"{html}: no such file")
    facts_file = facts_file or facts_path_for(html)
    if not facts_file.is_file():
        raise FactsError(f"{html}: no facts file (expected {facts_file.name}, or pass --facts)")
    md = html.with_name(html.name.removesuffix(".html") + ".md")
    facts = load_facts(facts_file)
    served = facts.meta.get("markdown_served", md.is_file())
    if not isinstance(served, bool):
        raise FactsError(f"{facts_file}: markdown_served must be true or false")
    if served and not md.is_file():
        raise FactsError(f"{facts_file}: markdown_served is true but {md.name} is missing")
    return Fixture(
        name=html.name.removesuffix(".html"),
        group=group or html.parent.name,
        html=html,
        markdown=md if md.is_file() else None,
        facts=facts,
        markdown_served=served,
    )


def discover(root: Path | None = None) -> list[Fixture]:
    """Every fixture under `root` (default: the bundled corpus), sorted by group and name."""
    root = root or fixtures_root()
    found = []
    for facts_file in sorted(root.rglob("*" + FACTS_SUFFIX)):
        html = facts_file.with_name(facts_file.name.removesuffix(FACTS_SUFFIX) + ".html")
        if not html.is_file():
            raise FactsError(f"{facts_file}: missing HTML fixture {html.name}")
        found.append(load_fixture(html, facts_file, facts_file.parent.name))
    order = {g: i for i, g in enumerate(GROUPS)}
    return sorted(found, key=lambda f: (order.get(f.group, len(GROUPS)), f.name))


def run_fixture(fixture: Fixture, only: tuple[str, ...] = PATH_NAMES) -> FixtureResult:
    html = fixture.html.read_text(encoding="utf-8")
    markdown = fixture.markdown.read_text(encoding="utf-8") if fixture.markdown else None
    result = FixtureResult(fixture)
    outputs = run_all(html, markdown, fixture.facts.url, only, fixture.markdown_served)
    for name, output in outputs.items():
        result.paths[name] = PathResult(output, outcomes_for(fixture.facts, output))
    return result


def outcomes_for(facts: FactSet, output: PathOutput, base: str | None = None) -> list[Outcome]:
    """The matcher's outcomes, or one `error` per fact when the path failed on the page."""
    if output.error:
        return [Outcome(f.id, ERROR, output.error) for f in facts.facts]
    return match(facts, output.markdown, base)
