"""The MCP columns: the server's negotiation, its first window, and the engine that ran."""

from __future__ import annotations

import inspect
import re

import pytest

from fact_survival import nodejs, paths
from fact_survival.corpus import fixtures_root, load_fixture, run_fixture
from fact_survival.facts import parse_facts
from fact_survival.matcher import ERROR, MISSING, SURVIVED, match

from .conftest import needs_readability_js

PRICING = fixtures_root() / "authored" / "pricing-table.html"


def test_conversion_forwards_the_servers_timeout_and_cancellation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = paths.quiet_import("mcp_server_fetch.server")
    token = object()

    def extract(page: str, timeout: float, cancel: object) -> str:
        assert (page, timeout, cancel) == ("html", 3.5, token)
        return "article"

    def convert(page: str, use_readability_js: bool) -> str:
        assert use_readability_js
        return str(server.extract_article(page, 3.5, token))

    monkeypatch.setattr(server, "extract_article", extract)
    monkeypatch.setattr(server, "extract_content_from_html", convert)
    assert paths._convert("html", True) == ("article", True, "")
    assert server.extract_article is extract


def test_window_and_negotiation_match_the_pinned_server() -> None:
    server = paths.quiet_import("mcp_server_fetch.server")
    source = inspect.getsource(server)
    default = re.search(r"max_length: Annotated\[.*?\] = (\d+),", source, re.S)
    assert default is not None and int(default.group(1)) == paths.FETCH_DEFAULT_MAX_LENGTH
    start = re.search(r"start_index: Annotated\[.*?\] = (\d+),", source, re.S)
    assert start is not None and start.group(1) == "0"
    assert "content[start_index : start_index + max_length]" in source
    assert server.MARKDOWN_ACCEPT == "text/markdown, text/html;q=0.9, */*;q=0.8"
    assert server._is_markdown("text/markdown; charset=utf-8")
    assert not server._is_markdown("text/x-markdown")
    assert "if _is_markdown(content_type):\n        return page_raw" in source


def test_first_window_cuts_like_the_server() -> None:
    full = paths.PathOutput("mcp-fetch", "a" * 6000 + "TAIL", paths.ENGINE_JS)
    window = paths.first_window(full)
    assert window.path == "mcp-fetch-first-5000"
    assert window.markdown == "a" * 5000
    assert window.engine == paths.ENGINE_JS
    assert window.note == "first 5,000 of 6,004 characters"


def test_first_window_of_a_failed_page_is_an_error() -> None:
    failed = paths.PathOutput("mcp-fetch", None, "error", error="simplification failed")
    assert paths.first_window(failed).error == "simplification failed"


def test_a_fact_past_the_window_is_missing_only_there() -> None:
    facts = parse_facts(
        {
            "page": "p",
            "url": "https://x.example/",
            "facts": [{"id": "late", "kind": "number", "value": "$29", "label": "Team"}],
        }
    )
    markdown = "filler line.\n\n" * 500 + "## Team\n\n$29 per month\n"
    full = paths.PathOutput("mcp-fetch", markdown, paths.ENGINE_JS)
    assert match(facts, full.markdown)[0].status == SURVIVED
    assert match(facts, paths.first_window(full).markdown)[0].status == MISSING


def test_mcp_fetch_takes_the_served_markdown() -> None:
    out = paths.run_all("<p>html</p>", "# Site Markdown\n", only=("mcp-fetch", "readabilipy"))
    assert out["mcp-fetch"].markdown == "# Site Markdown\n"
    assert out["mcp-fetch"].engine == paths.ENGINE_SITE_MARKDOWN
    unserved = paths.run_all(
        "<p>html</p>", "# Site Markdown\n", only=("mcp-fetch",), markdown_served=False
    )
    assert unserved["mcp-fetch"].engine != paths.ENGINE_SITE_MARKDOWN


def test_readability_js_runs_once_for_both_columns(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def fake(html: str) -> paths.PathOutput:
        calls.append(html)
        return paths.PathOutput("readability-js", "x" * 10, paths.ENGINE_JS)

    monkeypatch.setattr(paths, "run_readability_js", fake)
    names = ("mcp-fetch", "mcp-fetch-first-5000", "readability-js")
    out = paths.run_all("<p>x</p>", None, only=names)
    assert list(out) == list(names)
    assert len(calls) == 1


@needs_readability_js
def test_engine_is_observed_per_page(monkeypatch: pytest.MonkeyPatch) -> None:
    """Upstream falls back per page when Readability.js returns nothing: the result says so,
    and the readability-js column reports an error instead of a page of lost facts."""
    server = paths.quiet_import("mcp_server_fetch.server")
    monkeypatch.setattr(server, "extract_article", lambda html, *args, **kwargs: None)
    r = run_fixture(load_fixture(PRICING), only=("mcp-fetch", "readability-js"))
    js, mcp = r.paths["readability-js"], r.paths["mcp-fetch"]
    assert js.output.engine == paths.ENGINE_FALLBACK
    assert js.output.error.startswith("fell back")
    assert {o.status for o in js.outcomes} == {ERROR}
    assert mcp.output.engine == paths.ENGINE_FALLBACK  # the server's real behaviour
    assert mcp.outcomes[0].status == SURVIVED  # readabilipy keeps the price


@needs_readability_js
def test_readability_js_engine_when_it_runs() -> None:
    r = run_fixture(load_fixture(PRICING), only=("readability-js",))
    assert r.paths["readability-js"].output.engine == paths.ENGINE_JS
    assert r.paths["readability-js"].output.error == ""


def test_server_failure_sentinel_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    server = paths.quiet_import("mcp_server_fetch.server")
    simplify = paths.quiet_import("mcp_server_fetch.simplify")
    monkeypatch.setattr(
        server, "extract_content_from_html", lambda html, use_readability_js=True: simplify.FAILED
    )
    r = run_fixture(load_fixture(PRICING), only=("readabilipy",))
    assert r.paths["readabilipy"].output.error.startswith("simplification failed")
    assert {o.status for o in r.paths["readabilipy"].outcomes} == {ERROR}


def test_without_node_mcp_fetch_falls_back_and_readability_js_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(nodejs, "node_version", lambda: None)
    r = run_fixture(load_fixture(PRICING), only=("mcp-fetch", "readability-js"))
    assert r.paths["mcp-fetch"].output.engine == paths.ENGINE_FALLBACK
    assert r.paths["mcp-fetch"].output.note == "Node.js not found on PATH"
    assert r.paths["readability-js"].output.error == "Node.js not found on PATH"


def test_node_engine_ranges_come_from_the_lockfile() -> None:
    ranges = nodejs.engine_ranges()
    assert ranges["node_modules/jsdom"] == "^22.22.2 || ^24.15.0 || >=26.0.0"
    assert nodejs.unsupported_by((24, 20, 0)) == []
    assert nodejs.unsupported_by((22, 23, 5)) == []
    assert nodejs.unsupported_by((24, 10, 0))  # below jsdom's ^24.15.0
    assert nodejs.unsupported_by((23, 5, 0))
    assert nodejs.unsupported_by((26, 1, 0)) == []
