from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from fact_survival import cli, nodejs
from fact_survival.corpus import fixtures_root

from .conftest import needs_readability_js

ROOT = fixtures_root()
PRICING = ROOT / "authored" / "pricing-table.html"


def test_demo_prints_the_matrix(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["demo"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("fact-survival demo: fixtures/authored/pricing-table.html")
    assert "starter-price" in out and "markdown-route" in out
    assert "kept, controls excluded" in out


def test_run_one_fixture_as_json(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["run", str(PRICING), "--path", "markdown-route", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    (fixture,) = data["fixtures"]
    assert fixture["name"] == "pricing-table"
    statuses = {o["status"] for o in fixture["paths"]["markdown-route"]["outcomes"]}
    assert statuses == {"survived"}


def test_run_without_facts_file_is_a_clear_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    page = tmp_path / "page.html"
    page.write_text("<p>hi</p>")
    assert cli.main(["run", str(page)]) == 2
    assert "no facts file" in capsys.readouterr().err


def test_check_uses_the_servers_negotiation(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    html = PRICING.read_text(encoding="utf-8")
    markdown = PRICING.with_suffix(".md").read_text(encoding="utf-8")
    seen: list[str] = []

    def fake_fetch(url: str, accept: str) -> cli.Fetched:
        seen.append(accept)
        if accept.startswith("text/markdown"):
            return cli.Fetched(markdown, "text/markdown; charset=utf-8", url + "/")
        return cli.Fetched(html, "text/html", url + "/")

    monkeypatch.setattr(cli, "_fetch", fake_fetch)
    facts = ROOT / "authored" / "pricing-table.facts.yaml"
    assert cli.main(["check", "https://notes.example/pricing", "--facts", str(facts)]) == 0
    out = capsys.readouterr().out
    # The fetch server's own Accept header first, then HTML for the HTML-only columns.
    assert seen == ["text/markdown, text/html;q=0.9, */*;q=0.8", "text/html,application/xhtml+xml"]
    assert "mcp-fetch returned the site's own Markdown" in out
    starter = next(line for line in out.splitlines() if line.startswith("starter-price"))
    # mcp-fetch and its first window take the served Markdown; Readability.js loses the price
    # (or, without Node.js, does not run).
    js = "LOST" if nodejs.ready_dir() is not None else "ERROR"
    assert starter.split()[2:5] == ["kept", "kept", js]


def test_check_reports_a_transport_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def failing(url: str, accept: str) -> cli.Fetched:
        raise cli.FetchError(f"{url}: connection refused")

    monkeypatch.setattr(cli, "_fetch", failing)
    facts = ROOT / "authored" / "pricing-table.facts.yaml"
    assert cli.main(["check", "https://notes.example/p", "--facts", str(facts)]) == 1
    assert "connection refused" in capsys.readouterr().err


def test_agent_argv_substitutes_the_url_into_arguments_only() -> None:
    url = "https://x.example/a b'; rm -rf ~ #"
    assert cli.agent_argv("my-agent fetch '{url}'", url) == ["my-agent", "fetch", url]
    assert cli.agent_argv("my-agent --url={url}", url) == ["my-agent", f"--url={url}"]
    assert cli.agent_argv("my-agent fetch", url) == ["my-agent", "fetch", url]


def test_agent_failed_run_is_an_error(capsys: pytest.CaptureFixture[str]) -> None:
    facts = ROOT / "authored" / "controls.facts.yaml"
    code = cli.main(
        [
            "agent",
            "--cmd",
            "false",
            "--url",
            "https://x.example/",
            "--facts",
            str(facts),
            "--runs",
            "1",
        ]
    )
    out, err = capsys.readouterr()
    assert code == 1
    assert "run 1: error: exit 1" in out
    assert "kept per run, controls excluded: error" in out
    assert "1 of 1 runs failed" in err


def test_agent_controls_only_has_no_denominator(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    facts = ROOT / "authored" / "controls.facts.yaml"
    code = cli.main(
        [
            "agent",
            "--cmd",
            "true",
            "--url",
            "https://x.example/",
            "--facts",
            str(facts),
            "--runs",
            "1",
        ]
    )
    assert code == 0
    assert "kept per run, controls excluded: n/a (controls only)" in capsys.readouterr().out


def test_agent_runs_the_command_three_times(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    script = tmp_path / "agent.py"
    script.write_text(
        "import sys\nprint('## Team\\n\\n$29 per month; fetched ' + repr(sys.argv[1:]))\n"
    )
    facts = ROOT / "authored" / "pricing-table.facts.yaml"
    command = f"{sys.executable} {script} {{url}}"
    assert (
        cli.main(
            ["agent", "--cmd", command, "--url", "https://notes.example/p", "--facts", str(facts)]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert out.count("exit 0") == 3
    assert "model-dependent" in out
    team = next(line for line in out.splitlines() if line.startswith("team-price"))
    assert team.split()[1:] == ["kept", "kept", "kept"]


def test_results_check_detects_a_stale_readme(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    demo = cli.run_fixture(cli.load_fixture(PRICING), only=("markdown-route",))
    monkeypatch.setattr(cli, "run_corpus", lambda: [demo])
    monkeypatch.setattr(cli, "demo_text", lambda result, runtime: "demo")
    readme = tmp_path / "README.md"
    readme.write_text(
        "".join(
            f"<!-- fact-survival:begin {n} -->\nold\n<!-- fact-survival:end {n} -->\n"
            for n in cli.readme.blocks([demo], "", {})
        )
    )
    args = ["results", "--out", str(tmp_path / "r"), "--readme", str(readme), "--allow-fallback"]
    assert cli.main([*args, "--check"]) == 1
    assert "differs" in capsys.readouterr().err
    assert cli.main(args) == 0
    assert "$ uv run fact-survival demo\ndemo\n" in readme.read_text()
    assert cli.main([*args, "--check"]) == 0


@needs_readability_js
def test_readme_first_screen_is_computed() -> None:
    """Headline, default window and detailed findings all come from the same run."""
    from fact_survival.cli import demo_text, run_corpus
    from fact_survival.paths import versions
    from fact_survival.readme import blocks

    rendered = blocks(run_corpus(), demo_text(), versions())
    claim = rendered["claim"]
    assert claim.startswith(
        "Fact survival rate on 16 selected documentation and encyclopedia snapshots, as scored "
        "by a positional matcher: 98/101 declared facts"
    )
    # The concept is named once, up front; the opening stays readable (FR04).
    opening = claim.split("These are matcher results")[0]
    assert opening.count("Fact survival rate") == 1
    assert max(len(s.split()) for s in opening.split(". ")) <= 40
    assert "These are matcher results, not facts an agent necessarily received" in claim
    assert "no agent paged in this experiment" in claim
    assert "47 matched only in the full" in claim
    assert "Where facts get lost:" in rendered["authored-table"]
    assert "(`tabs-hidden-panels`): Readability.js 1/4" in rendered["authored-table"]
    assert "\\n" not in claim
    # Keep both denominators next to the worked example, not in the lead.
    example = rendered["example-table"]
    assert "kept 7 of 19 project links" in example
    assert "9/21 before and 21/21 after" in example
    assert "boiko-work" not in claim


def test_results_fail_closed_when_a_path_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:

    monkeypatch.setattr(nodejs, "node_version", lambda: None)
    readme = tmp_path / "README.md"
    readme.write_text("x")
    args = ["results", "--out", str(tmp_path / "r"), "--readme", str(readme)]
    assert cli.main(args) == 2
    assert "Node.js not found" in capsys.readouterr().err
    assert not (tmp_path / "r").exists()


def test_check_json_records_negotiated_markdown(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fake_fetch(url: str, accept: str) -> cli.Fetched:
        if accept.startswith("text/markdown"):
            return cli.Fetched("# Team\n\n$29", "text/markdown", url)
        return cli.Fetched("<html><p>Team: $49</p></html>", "text/html", url)

    monkeypatch.setattr(cli, "_fetch", fake_fetch)
    args = ["check", "https://notes.example/", "--facts", str(PRICING.with_suffix(".facts.yaml"))]
    assert cli.main([*args, "--json"]) == 0
    (page,) = json.loads(capsys.readouterr().out)["fixtures"]
    assert page["paths"]["mcp-fetch"]["engine"] == "site Markdown (negotiated)"
    assert page["markdown_served"] is True


@pytest.mark.parametrize("first_markdown", [False, True])
def test_check_never_scores_plain_text_as_html(
    first_markdown: bool, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fake_fetch(url: str, accept: str) -> cli.Fetched:
        if first_markdown and accept.startswith("text/markdown"):
            return cli.Fetched("# Team\n\n$29", "text/markdown", url)
        return cli.Fetched("Team: $29", "text/plain", url)

    monkeypatch.setattr(cli, "_fetch", fake_fetch)
    args = ["check", "https://notes.example/", "--facts", str(PRICING.with_suffix(".facts.yaml"))]
    assert cli.main(args) == 1
    assert "text/plain" in capsys.readouterr().err


@pytest.mark.parametrize("targets", [[], [ROOT / "authored"], [PRICING, PRICING]])
def test_run_rejects_an_ambiguous_facts_override(
    targets: list[Path], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Do not let a missing target launch the whole bundled corpus.
    monkeypatch.setattr(cli, "discover", lambda *args: [cli.load_fixture(PRICING)])
    code = cli.main(
        [
            "run",
            *map(str, targets),
            "--facts",
            str(PRICING.with_suffix(".facts.yaml")),
            "--path",
            "markdown-route",
        ]
    )
    assert code == 2
    assert "--facts" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("flag", "value"),
    [
        ("--runs", "0"),
        ("--runs", "-1"),
        ("--timeout", "0"),
        ("--timeout", "nan"),
        ("--timeout", "inf"),
    ],
)
def test_agent_rejects_invalid_run_settings_before_execution(
    flag: str, value: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def unexpected_invocation(*args: object, **kwargs: object) -> None:
        pytest.fail("invalid options should never start a command")

    monkeypatch.setattr(cli.subprocess, "run", unexpected_invocation)
    args = [
        "agent",
        "--cmd",
        "true",
        "--url",
        "https://notes.example/",
        "--facts",
        str(PRICING.with_suffix(".facts.yaml")),
    ]
    assert cli.main([*args, flag, value]) == 2
    assert flag in capsys.readouterr().err


def test_results_does_not_rerun_the_demo_after_checking_for_path_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    demo = cli.run_fixture(cli.load_fixture(PRICING), only=("mcp-fetch", "markdown-route"))
    monkeypatch.setattr(cli, "run_corpus", lambda: [demo])

    def no_second_measurement(*args: object) -> None:
        pytest.fail("the README demo must use the same validated run as results.json")

    monkeypatch.setattr(cli, "run_fixture", no_second_measurement)
    template = tmp_path / "README.md"
    template.write_text(
        "".join(
            f"<!-- fact-survival:begin {name} -->\n<!-- fact-survival:end {name} -->\n"
            for name in cli.readme.blocks([demo], "", {})
        )
    )
    args = ["results", "--out", str(tmp_path), "--readme", str(template), "--allow-fallback"]
    assert cli.main(args) == 0
    assert cli.matrix(demo) in template.read_text()
