"""The supported no-Node mode, with its explicit expectations.

Runs where Node.js is absent and FACT_SURVIVAL_EXPECT_NO_NODE=1 (the CI job `test-no-node`
hides Node.js and sets it). Elsewhere it is skipped: a machine with Node.js tests the
Readability.js path instead.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from fact_survival import cli, nodejs, paths
from fact_survival.corpus import fixtures_root, load_fixture, run_fixture
from fact_survival.matcher import ERROR, SURVIVED

pytestmark = pytest.mark.skipif(
    os.environ.get("FACT_SURVIVAL_EXPECT_NO_NODE") != "1",
    reason="set FACT_SURVIVAL_EXPECT_NO_NODE=1 where Node.js is absent",
)


def test_node_is_absent() -> None:
    assert nodejs.node_version() is None
    assert nodejs.not_ready_reason() == "Node.js not found on PATH"


def test_mcp_fetch_is_the_servers_fallback_and_readability_js_an_error() -> None:
    r = run_fixture(load_fixture(fixtures_root() / "authored" / "pricing-table.html"))
    mcp, js = r.paths["mcp-fetch"], r.paths["readability-js"]
    assert mcp.output.engine == paths.ENGINE_FALLBACK
    assert mcp.output.note == "Node.js not found on PATH"
    assert mcp.outcomes[0].status == SURVIVED  # readabilipy keeps the plan price
    assert {o.status for o in js.outcomes} == {ERROR}
    assert r.paths["mcp-fetch-first-5000"].output.engine == paths.ENGINE_FALLBACK


def test_demo_names_the_fallback(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["demo"]) == 0
    out = capsys.readouterr().out
    assert "mcp-fetch fell back to readabilipy's pure-Python extractor" in out
    assert "readability-js: error (Node.js not found on PATH)" in out


def test_committed_results_fail_closed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    readme = tmp_path / "README.md"
    readme.write_text("x")
    assert cli.main(["results", "--check", "--readme", str(readme)]) == 2
    assert "Node.js not found on PATH" in capsys.readouterr().err


def test_allow_fallback_headline_names_the_engine(tmp_path: Path) -> None:
    from fact_survival.report import claim_line

    results = cli.run_corpus()
    line = claim_line(results, paths.versions())
    assert "its pure-Python fallback on 10" in line
    assert "The Readability.js HTML conversion alone did not run" in line
