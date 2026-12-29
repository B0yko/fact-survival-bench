"""Command line: demo, run, check, agent, results, setup-node."""

from __future__ import annotations

import argparse
import math
import shlex
import subprocess
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from . import __version__, nodejs, readme
from .corpus import (
    DEMO_FIXTURE,
    Fixture,
    FixtureResult,
    PathResult,
    demo_result,
    discover,
    fixtures_root,
    load_fixture,
    outcomes_for,
    run_fixture,
)
from .facts import FactsError, load_facts
from .matcher import SURVIVED, match
from .paths import PATH_NAMES, quiet_import, run_all, versions
from .report import (
    CELL,
    claim_line,
    dumps,
    engine_line,
    losses,
    markdown_report,
    matrix,
    to_json,
    totals,
)

USER_AGENT = f"fact-survival/{__version__} (+https://github.com/B0yko/fact-survival-bench)"


def demo_text(result: FixtureResult | None = None, runtime: dict[str, str] | None = None) -> str:
    """Run the standalone demo, or render the already checked corpus measurement."""
    if result is None:
        result = run_fixture(load_fixture(fixtures_root() / DEMO_FIXTURE))
    n = len(result.fixture.facts.facts)
    lines = [
        f"fact-survival demo: fixtures/{DEMO_FIXTURE.as_posix()} "
        f"({n} declared facts, {len(result.paths)} paths, offline)",
        "",
        matrix(result),
        "",
    ]
    lost = losses(result, "mcp-fetch")
    if lost:
        lines.append("Not kept on mcp-fetch:")
        lines += [f"  {line}" for line in lost]
        lines.append("")
    lines.append(engine_line(result, runtime if runtime is not None else versions()))
    lines.append(
        "Whole corpus: fact-survival run. Your own page: fact-survival check URL --facts F."
    )
    return "\n".join(lines)


def _print_result(result: FixtureResult, show_output: str | None) -> None:
    fx = result.fixture
    print(f"== {fx.group}/{fx.name}  {fx.facts.url}")
    print(matrix(result))
    for name in PATH_NAMES:
        if name in result.paths:
            for line in losses(result, name):
                print(f"  {name}: {line}")
    if show_output and show_output in result.paths:
        print(f"-- {show_output} output --")
        print(result.paths[show_output].output.markdown or "")
    print()


def _targets(args: argparse.Namespace) -> list[Fixture]:
    if args.facts and (len(args.target) != 1 or Path(args.target[0]).is_dir()):
        raise FactsError("--facts requires a single HTML file as the target")
    fixtures: list[Fixture] = [] if args.target else discover()
    for target in args.target:
        path = Path(target)
        if path.is_dir():
            group = discover(path)
            if not group:
                raise FactsError(f"{path}: no fixtures found")
            fixtures += group
        else:
            facts = Path(args.facts) if args.facts else None
            fixtures.append(load_fixture(path, facts))
    if not fixtures:
        raise FactsError("no fixtures found (a fixture is NAME.html next to NAME.facts.yaml)")
    seen: set[tuple[str, str]] = set()
    for fixture in fixtures:
        identity = fixture.group, fixture.name
        if identity in seen:
            raise FactsError(f"duplicate fixture: {fixture.group}/{fixture.name}")
        seen.add(identity)
    return fixtures


def _path_errors(results: list[FixtureResult]) -> list[str]:
    return [
        f"{r.fixture.group}/{r.fixture.name} {name}: {pr.output.error}"
        for r in results
        for name, pr in r.paths.items()
        if pr.output.error
    ]


def _status(results: list[FixtureResult], strict: bool) -> int:
    errors = _path_errors(results)
    if strict and errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    only = tuple(args.path) if args.path else PATH_NAMES
    if args.show_output and args.show_output not in only:
        raise FactsError("--show-output requires a selected path")
    results = [run_fixture(f, only) for f in _targets(args)]
    if args.json:
        sys.stdout.write(dumps(to_json(results, versions())))
        return _status(results, args.strict)
    for result in results:
        _print_result(result, args.show_output)
    groups = sorted({r.fixture.group for r in results})
    for group in groups:
        t = totals(results, group)
        summary = ", ".join(
            f"{n} {c.survived}/{c.applicable}" for n, c in t.items() if c.applicable
        )
        print(f"{group}: kept, controls excluded: {summary}")
    if results and "mcp-fetch" in results[0].paths:
        print(engine_line(results[0], versions()))
    return _status(results, args.strict)


class FetchError(RuntimeError):
    """The page could not be fetched (transport error, HTTP error, or over the size limit)."""


@dataclass(frozen=True)
class Fetched:
    text: str
    content_type: str
    url: str  # where the page was finally served from (after redirects)


def _fetch(url: str, accept: str) -> Fetched:
    """One GET with the given Accept header, read up to the pinned server's own limit and
    decoded with its own rules (mcp_server_fetch.server MAX_RESPONSE_BYTES, decode_page)."""
    import httpx

    server = quiet_import("mcp_server_fetch.server")
    limit = int(server.MAX_RESPONSE_BYTES)
    headers = {"Accept": accept, "User-Agent": USER_AGENT}
    try:
        with (
            httpx.Client(follow_redirects=True, timeout=30.0) as client,
            client.stream("GET", url, headers=headers) as response,
        ):
            response.raise_for_status()
            data = bytearray()
            for chunk in response.iter_bytes():
                data += chunk
                if len(data) > limit:
                    raise FetchError(f"{url}: response is over {limit:,} bytes")
            text = str(server.decode_page(response, bytes(data)))
            return Fetched(text, response.headers.get("content-type", ""), str(response.url))
    except httpx.HTTPError as e:
        raise FetchError(f"{url}: {e}") from e


def cmd_check(args: argparse.Namespace) -> int:
    """A live page: fetched now, run through every path, nothing stored.

    The first request is the pinned fetch server's own (its Accept header asks for Markdown
    first); a Markdown answer, by its rule for the Content-Type, is what `mcp-fetch` and
    `markdown-route` get. The HTML columns then need the HTML, fetched with an HTML Accept."""
    server = quiet_import("mcp_server_fetch.server")
    facts = load_facts(Path(args.facts))
    first = _fetch(args.url, str(server.MARKDOWN_ACCEPT))
    markdown: str | None = None
    html_page = first
    if server._is_markdown(first.content_type):
        markdown = first.text
        html_page = _fetch(args.url, "text/html,application/xhtml+xml")
        if server._is_markdown(html_page.content_type):
            raise FetchError(f"{args.url}: answers Markdown even when HTML is asked for")
    # The server returns other media as raw text (server.py:927-945). Running HTML
    # extractors on them would measure a conversion the server never performs.
    content_type = html_page.content_type.lower()
    if not (
        "<html" in html_page.text[:100]
        or "text/html" in content_type
        or "application/xhtml+xml" in content_type
        or (not content_type and server._body_looks_like_html(html_page.text))
    ):
        kind = content_type or "no Content-Type"
        raise FetchError(f"{html_page.url}: HTML required for comparison, got {kind}")
    fixture = Fixture(
        name=args.url,
        group="live",
        html=Path(args.url),
        markdown=None,
        facts=facts,
        markdown_served=markdown is not None,
    )
    result = FixtureResult(fixture)
    outputs = run_all(html_page.text, markdown, html_page.url, markdown_served=markdown is not None)
    for name, output in outputs.items():
        base = (
            first.url
            if name in ("mcp-fetch", "mcp-fetch-first-5000", "markdown-route")
            else (html_page.url)
        )
        result.paths[name] = PathResult(output, outcomes_for(facts, output, base))
    if args.json:
        sys.stdout.write(dumps(to_json([result], versions())))
        return _status([result], args.strict)
    _print_result(result, args.show_output)
    if markdown is None:
        kind = first.content_type.split(";")[0].strip() or "no Content-Type"
        print(f"markdown-route: the URL answered the fetch server's Accept header with {kind}.")
    print(engine_line(result, versions()))
    return _status([result], args.strict)


def agent_argv(command: str, url: str) -> list[str]:
    """The command as an argv, the URL substituted into its arguments (never into shell
    source): every `{url}` is replaced, or the URL is appended when there is none."""
    try:
        argv = shlex.split(command)
    except ValueError as exc:
        raise FactsError(f"--cmd: {exc}") from exc
    if not argv:
        raise FactsError("--cmd is empty")
    if "{url}" in argv[0]:
        raise FactsError("--cmd: {url} belongs in an argument, not the executable")
    if any("{url}" in a for a in argv):
        return [a.replace("{url}", url) for a in argv]
    return [*argv, url]


def cmd_agent(args: argparse.Namespace) -> int:
    """Black-box: what an agent CLI printed after fetching the URL, over several runs. A
    run that fails (non-zero exit, timeout, not startable) is an error, not lost facts."""
    if args.runs < 1:
        raise FactsError("--runs must be a positive integer")
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        raise FactsError("--timeout must be a positive finite number of seconds")
    facts = load_facts(Path(args.facts))
    argv = agent_argv(args.cmd, args.url)
    scored = [f for f in facts.facts if f.control is None]
    print(f"agent (model-dependent, {args.runs} runs): {shlex.join(argv)}")
    columns: list[list[str] | None] = []
    failed = 0
    for i in range(args.runs):
        start = time.monotonic()
        try:
            done = subprocess.run(
                argv, capture_output=True, encoding="utf-8", timeout=args.timeout, check=False
            )
        except (OSError, UnicodeDecodeError, subprocess.TimeoutExpired) as e:
            print(f"run {i + 1}: error: {e}")
            columns.append(None)
            failed += 1
            continue
        took = time.monotonic() - start
        if done.returncode != 0:
            print(f"run {i + 1}: error: exit {done.returncode} after {took:.1f} s")
            columns.append(None)
            failed += 1
            continue
        print(f"run {i + 1}: exit 0, {len(done.stdout)} chars, {took:.1f} s")
        columns.append([o.status for o in match(facts, done.stdout)])
    header = ["fact", *[f"run {i + 1}" for i in range(args.runs)]]
    widths = [max(len(header[0]), *(len(f.id) + 10 for f in facts.facts)), *[8] * args.runs]
    print("  ".join(h.ljust(w) for h, w in zip(header, widths, strict=True)).rstrip())
    for j, fact in enumerate(facts.facts):
        label = fact.id + (f" ({fact.control})" if fact.control else "")
        cells = [label, *[CELL[col[j]] if col else "ERROR" for col in columns]]
        print("  ".join(c.ljust(w) for c, w in zip(cells, widths, strict=True)).rstrip())
    ids = [f.id for f in facts.facts]
    per_run = []
    for col in columns:
        if col is None:
            per_run.append("error")
        elif not scored:
            per_run.append("n/a (controls only)")
        else:
            kept = sum(col[ids.index(f.id)] == SURVIVED for f in scored)
            per_run.append(f"{kept}/{len(scored)}")
    print("kept per run, controls excluded: " + ", ".join(per_run))
    print(
        "These outcomes depend on the agent's model and settings; they are not extractor results."
    )
    if failed:
        print(f"error: {failed} of {args.runs} runs failed; they are not counted", file=sys.stderr)
        return 1
    return 0


def run_corpus() -> list[FixtureResult]:
    return [run_fixture(f) for f in discover()]


def cmd_results(args: argparse.Namespace) -> int:
    if not args.allow_fallback and nodejs.ready_dir() is None:
        print(
            f"error: {nodejs.not_ready_reason()}. Committed results always use Readability.js; "
            "pass --allow-fallback to run without it.",
            file=sys.stderr,
        )
        return 2
    results = run_corpus()
    v = versions()
    failures = _path_errors(results)
    if failures and not args.allow_fallback:
        for line in failures:
            print(f"error: {line}", file=sys.stderr)
        print(
            "Committed results need every path to run on every page; nothing was written.",
            file=sys.stderr,
        )
        return 2
    files = {
        "results.json": dumps(to_json(results, v)),
        "report.md": markdown_report(results, v),
    }
    out = Path(args.out)
    demo = demo_result(results)
    if demo is None:
        raise FactsError(f"missing demo fixture: {DEMO_FIXTURE}")
    blocks = readme.blocks(results, demo_text(demo, v), v)
    readme_path = Path(args.readme)
    if args.check:
        problems = []
        for name, content in files.items():
            committed = out / name
            current = committed.read_text(encoding="utf-8") if committed.is_file() else ""
            if name == "results.json":
                same = readme.same_results(current, content)
            else:
                same = current == content
            if not same:
                problems.append(f"{committed} differs from a fresh run")
        problems += readme.check(readme_path, blocks)
        for p in problems:
            print(f"error: {p}", file=sys.stderr)
        if problems:
            print("Run `make results` and commit the changes.", file=sys.stderr)
            return 1
        print(f"results and {readme_path} match a fresh run ({len(results)} fixtures).")
        return 0
    # Validate the README template before replacing any results.
    readme.update(readme_path, blocks)
    out.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (out / name).write_text(content, encoding="utf-8")
    print(f"wrote {out}/results.json, {out}/report.md and the generated blocks of {readme_path}")
    print(claim_line(results, v))
    return 0


def cmd_setup_node(args: argparse.Namespace) -> int:
    target = nodejs.setup(stream_output=True)
    v = nodejs.versions()
    print(
        f"Readability.js {v['@mozilla/readability']} on jsdom {v['jsdom']} "
        f"(Node {v['node']}) installed in {target}"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fact-survival",
        description=(
            "Which declared facts on a web page survive open extractors (Readability.js in "
            "the MCP fetch server, trafilatura, a Markdown version) still bound to their label."
        ),
    )
    parser.add_argument("--version", action="version", version=f"fact-survival {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("demo", help="the pricing-table fixture through every path (offline)")

    run = sub.add_parser("run", help="fixtures on disk (default: the bundled corpus)")
    run.add_argument("target", nargs="*", help="NAME.html (with NAME.facts.yaml) or a directory")
    run.add_argument("--facts", help="facts file for a single HTML target")
    run.add_argument("--path", action="append", choices=PATH_NAMES, help="only these paths")
    run_format = run.add_mutually_exclusive_group()
    run_format.add_argument("--show-output", choices=PATH_NAMES, help="print this path's Markdown")
    run_format.add_argument("--json", action="store_true", help="print results as JSON")
    run.add_argument("--strict", action="store_true", help="return nonzero on extractor errors")

    check = sub.add_parser("check", help="a live URL through every path; stores nothing")
    check.add_argument("url")
    check.add_argument("--facts", required=True, help="the page's facts file (YAML)")
    check_format = check.add_mutually_exclusive_group()
    check_format.add_argument(
        "--show-output", choices=PATH_NAMES, help="print this path's Markdown"
    )
    check_format.add_argument("--json", action="store_true", help="print results as JSON")
    check.add_argument("--strict", action="store_true", help="return nonzero on extractor errors")

    agent = sub.add_parser(
        "agent", help="black-box: what an agent CLI printed for a URL (model-dependent)"
    )
    agent.add_argument(
        "--cmd",
        required=True,
        help="command and arguments (split like a shell, run without one); {url} in an "
        "argument is replaced by the URL, else the URL is appended",
    )
    agent.add_argument("--url", required=True)
    agent.add_argument("--facts", required=True)
    agent.add_argument("--runs", type=int, default=3, help="positive run count (default: 3)")
    agent.add_argument("--timeout", type=float, default=600.0, help="positive seconds per run")

    results = sub.add_parser("results", help="regenerate results/ and the README numbers")
    results.add_argument("--out", default="results")
    results.add_argument("--readme", default="README.md")
    results.add_argument("--check", action="store_true", help="fail if anything differs")
    results.add_argument("--allow-fallback", action="store_true", help=argparse.SUPPRESS)

    sub.add_parser("setup-node", help="install the pinned Readability.js for mcp-fetch (once)")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    handlers = {
        "demo": lambda a: print(demo_text()) or 0,
        "run": cmd_run,
        "check": cmd_check,
        "agent": cmd_agent,
        "results": cmd_results,
        "setup-node": cmd_setup_node,
    }
    try:
        code: int = handlers[args.command](args)
    except FactsError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except (RuntimeError, OSError, ValueError, subprocess.CalledProcessError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return code


if __name__ == "__main__":
    raise SystemExit(main())
