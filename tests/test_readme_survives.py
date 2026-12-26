"""The README as a page: which of its own key facts each path keeps, stated per path.

The README is rendered to HTML with relative links rewritten the way GitHub rewrites them
(to https://github.com/B0yko/fact-survival-bench/blob/main/...), and the facts declare those
canonical URLs, so a link that resolves elsewhere cannot pass. Known losses are asserted
explicitly: this is a regression record, not a claim that the README survives every path.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from markdown_it import MarkdownIt

from fact_survival import nodejs, paths
from fact_survival.corpus import outcomes_for
from fact_survival.facts import load_facts
from fact_survival.matcher import SURVIVED

REPO = Path(__file__).resolve().parents[1]
FACTS = load_facts(REPO / "tests" / "readme.facts.yaml")
BLOB = "https://github.com/B0yko/fact-survival-bench/blob/main/"

KEPT = SURVIVED
# Per path: fact -> status. Everything not listed is kept.
EXPECTED_LOSSES: dict[str, dict[str, str]] = {
    "mcp-fetch": {},
    # The installation instructions now fit. Licences and related work are farther down.
    "mcp-fetch-first-5000": {
        "licences-link": "missing",
        "webmainbench": "missing",
    },
    "readability-js": {},
    # readabilipy's pure-Python extractor drops every link (see results/report.md).
    "readabilipy": {"method-link": "misbound", "licences-link": "misbound"},
    "trafilatura": {},
    "markdown-route": {},
    "raw-markdownify": {},
}
NEEDS_NODE = ("mcp-fetch", "mcp-fetch-first-5000", "readability-js")


def _absolute(href: str) -> str:
    return href if re.match(r"[a-z]+:|#", href) else BLOB + href


def readme_page() -> str:
    text = (REPO / "README.md").read_text(encoding="utf-8")
    body = MarkdownIt("commonmark").enable("table").render(text)
    body = re.sub(r'href="([^"]*)"', lambda m: f'href="{_absolute(m.group(1))}"', body)
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>B0yko/fact-survival</title>"
        f"</head><body><main><article class='markdown-body'>{body}</article></main></body></html>"
    )


@pytest.mark.parametrize("path", sorted(EXPECTED_LOSSES))
def test_readme_facts_per_path(path: str) -> None:
    if path in NEEDS_NODE and nodejs.ready_dir() is None:
        pytest.skip(f"Readability.js not available: {nodejs.not_ready_reason()}")
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    output = paths.run_all(readme_page(), readme, FACTS.url, only=(path,), markdown_served=False)[
        path
    ]
    # GitHub resolves the README's own relative links against the blob URL.
    base = BLOB if path == "markdown-route" else FACTS.url
    got = {o.fact_id: o.status for o in outcomes_for(FACTS, output, base)}
    want = {f.id: EXPECTED_LOSSES[path].get(f.id, KEPT) for f in FACTS.facts}
    assert got == want


def test_relative_readme_links_resolve_to_this_repository() -> None:
    page = readme_page()
    assert f'href="{BLOB}docs/method.md"' in page
    assert 'href="docs/' not in page
