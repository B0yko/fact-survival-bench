"""The README's generated blocks: every number in the README comes from here.

A block sits between `<!-- fact-survival:begin NAME -->` and `<!-- fact-survival:end NAME -->`.
`fact-survival results` rewrites the blocks; `fact-survival results --check` (run in CI)
also rejects stale, duplicate or unmarked quantities.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from typing import Any

import yaml

from . import nodejs
from .corpus import FixtureResult, demo_result
from .matcher import LINEARISED, MISBOUND, MISSING, SURVIVED
from .paths import FETCH_DEFAULT_MAX_LENGTH
from .report import VOLATILE_VERSIONS, claim_line, counted, totals, totals_table

_BLOCK = re.compile(
    r"(<!-- fact-survival:begin (?P<name>[\w-]+) -->\n)(?P<body>.*?)"
    r"(<!-- fact-survival:end (?P=name) -->)",
    re.S,
)


def _first_loss(results: list[FixtureResult], path: str) -> str:
    """The first lost fact of a path in the main table: a missing one if any, else misbound."""
    for wanted in (MISSING, MISBOUND, LINEARISED):
        for r in results:
            if r.fixture.group != "third_party" or path not in r.paths:
                continue
            facts = r.fixture.facts.facts
            for fact, outcome in zip(facts, r.paths[path].outcomes, strict=True):
                if counted(fact) and outcome.status == wanted:
                    how = {
                        MISSING: "not in the output",
                        MISBOUND: f"present but bound to {outcome.bound_to}",
                        LINEARISED: f"present, {outcome.bound_to}",
                    }[wanted]
                    return (
                        f"`{path}` on [{r.fixture.name}]({r.fixture.facts.url}): "
                        f"{fact.value!r} ({fact.anchor}), {how}."
                    )
    if not totals(results, "third_party")[path].applicable:
        return f"`{path}`: no scored declarations."
    return f"`{path}`: no losses on scored pages."


def per_fixture_table(results: list[FixtureResult], group: str) -> list[str]:
    """Kept facts per fixture and path (controls excluded), then the group's totals."""
    names = list(totals([]))
    rows = ["| fixture | " + " | ".join(names) + " |", "|---|" + "---:|" * len(names)]
    members = [r for r in results if r.fixture.group == group]
    for r in members:
        t = totals([r])
        cells = [
            f"{c.survived}/{c.applicable}" if c.applicable else "error" if c.error_pages else "n/a"
            for c in t.values()
        ]
        if all(c == "n/a" for c in cells):
            continue  # controls only: reported in results/report.md
        rows.append(f"| {r.fixture.name} | " + " | ".join(cells) + " |")
    t = totals(members)
    cells = [f"**{c.survived}/{c.applicable}**" if c.applicable else "n/a" for c in t.values()]
    rows.append("| all | " + " | ".join(cells) + " |")
    return rows


LAYOUT_PATHS = (
    ("readability-js", "Readability.js"),
    ("trafilatura", "trafilatura"),
    ("readabilipy", "no-Node fallback"),
)


def _kept(r: FixtureResult, path: str) -> tuple[int, int]:
    c = totals([r])[path]
    return c.survived, c.applicable


def layout_findings(results: list[FixtureResult]) -> str:
    """Which authored layouts lose facts, on which path, and how many: what an owner can fix."""
    layouts = [r for r in results if r.fixture.group == "authored"]
    lines = []
    for r in layouts:
        counts = {p: _kept(r, p) for p, _ in LAYOUT_PATHS}
        if not any(n for _, n in counts.values()):
            continue  # controls only, or no path ran
        if all(k == n for k, n in counts.values()):
            continue
        summary = str(r.fixture.facts.meta.get("summary") or r.fixture.name)
        parts = [
            f"{label} {counts[p][0]}/{counts[p][1]}" if counts[p][1] else f"{label} did not run"
            for p, label in LAYOUT_PATHS
        ]
        route = _kept(r, "markdown-route")
        if route[1]:
            parts.append(f"Markdown version {route[0]}/{route[1]}")
        lines.append(f"- {summary.capitalize()} (`{r.fixture.name}`): " + ", ".join(parts) + ".")
    scored = sum(1 for r in layouts if totals([r])["raw-markdownify"].applicable)
    head = (
        f"Where facts get lost: {len(lines)} of {scored} authored layouts, each built to isolate "
        "one way a fact goes missing, lose facts on at least one extractor (kept of declared):"
    )
    return head + "\n\n" + "\n".join(lines)


def example_finding(results: list[FixtureResult]) -> str:
    """The worked example: project links kept before and after the fix, then the same page
    over all its declared facts (the denominator of the example table)."""
    example = {r.fixture.name: r for r in results if r.fixture.group == "example"}
    before, after = example.get("boiko-work-before"), example.get("boiko-work-after")
    if before is None or after is None:
        return ""

    def links(r: FixtureResult, path: str) -> str:
        pr = r.paths.get(path)
        if pr is None or pr.output.error or pr.output.markdown is None:
            return "n/a"
        outcomes = [
            o
            for f, o in zip(r.fixture.facts.facts, pr.outcomes, strict=True)
            if counted(f) and f.kind == "title_link"
        ]
        if not outcomes:
            return "n/a"
        return f"{sum(o.status == SURVIVED for o in outcomes)} of {len(outcomes)}"

    def declared(r: FixtureResult) -> str:
        c = totals([r])["readability-js"]
        return f"{c.survived}/{c.applicable}" if c.applicable else "n/a"

    return (
        f"Readability.js kept {links(before, 'readability-js')} project links before the fix "
        f"and {links(after, 'readability-js')} after it. For trafilatura the counts were "
        f"{links(before, 'trafilatura')} and {links(after, 'trafilatura')}. "
        f"The full `mcp-fetch` path kept {links(before, 'mcp-fetch')} before "
        f"and {links(after, 'mcp-fetch')} after, when the site also served Markdown.\n\n"
        f"The table includes the numbers as well as the links. On Readability.js that gives "
        f"{declared(before)} before and {declared(after)} after."
    )


FIRST_LOSS_PATHS = ("mcp-fetch", "readability-js", "trafilatura", "markdown-route")


def blocks(results: list[FixtureResult], demo: str, versions: dict[str, str]) -> dict[str, str]:
    major = versions.get("node-major", "")
    setup = (
        f"Use Node.js {major} with npm to reproduce these results "
        "([why the major version matters](docs/limitations.md))."
        if major.isdigit()
        else "Readability.js needs Node.js with npm."
    )
    out = {
        "claim": claim_line(results, versions),
        "setup": f"{setup} The pinned jsdom requires "
        f"`{nodejs.engine_ranges()['node_modules/jsdom']}`.",
        "demo": "```text\n$ uv run fact-survival demo\n" + demo + "\n```",
        "main-table": "\n".join(totals_table(results, "third_party"))
        + "\n\nExamples of unmatched declarations:\n\n"
        + "\n".join(f"- {_first_loss(results, p)}" for p in FIRST_LOSS_PATHS),
        "authored-table": "\n".join(per_fixture_table(results, "authored"))
        + "\n\n"
        + layout_findings(results),
    }
    if any(r.fixture.group == "example" for r in results):
        out["example-table"] = (
            example_finding(results) + "\n\n" + "\n".join(per_fixture_table(results, "example"))
        )
    pricing = demo_result(results)
    if pricing is not None:
        fs = pricing.fixture.facts
        sample = [
            {k: v for k, v in asdict(f).items() if v is not None}
            for f in fs.facts
            if f.id in ("team-price", "team-signup", "team-seats", "cancel-retention")
        ]
        data = {"page": fs.page, "url": fs.url, "facts": sample}
        out["facts-example"] = "```yaml\n" + yaml.safe_dump(data, sort_keys=False) + "```"
    return {k: v.rstrip("\n") + "\n" for k, v in out.items()}


def _render(text: str, new: dict[str, str]) -> str:
    def replace(m: re.Match[str]) -> str:
        name = m.group("name")
        body = new.get(name, m.group("body"))
        return m.group(1) + body + m.group(4)

    return _BLOCK.sub(replace, text)


# Exempt identifiers, links and ISO dates, never unmarked benchmark quantities.
_IDENTIFIERS = re.compile(
    r"https?://[^\s)]+|Apache-\d+\.\d+|CC BY(?:-SA)? \d+\.\d+|arXiv:\d+\.\d+"
    rf"|\b\d{{4}}-\d{{2}}-\d{{2}}\b|`mcp-fetch-first-{FETCH_DEFAULT_MAX_LENGTH}`"
)


def _template_problems(path: Path, text: str, new: dict[str, str]) -> list[str]:
    """Require one pair of markers per generated block and no other numeric claims."""
    names = Counter(m["name"] for m in _BLOCK.finditer(text))
    problems = []
    if text.count("<!-- fact-survival:") != 2 * sum(names.values()):
        problems.append(f"{path}: unmatched or nested generated block markers")
    for name in sorted(names.keys() | new.keys()):
        if name not in new:
            problems.append(f"{path}: unknown block '{name}'")
        elif names[name] != 1:
            problems.append(f"{path}: expected one block '{name}', found {names[name]}")
    outside = _BLOCK.sub(lambda m: "\n" * m[0].count("\n"), text)
    for i, line in enumerate(outside.splitlines(), 1):
        if re.search(r"\d", _IDENTIFIERS.sub("", line)):
            problems.append(f"{path}:{i}: number outside generated blocks")
    return problems


def update(path: Path, new: dict[str, str]) -> None:
    text = path.read_text(encoding="utf-8")
    problems = _template_problems(path, text, new)
    if problems:
        raise ValueError("\n".join(problems))
    path.write_text(_render(text, new), encoding="utf-8")


def check(path: Path, new: dict[str, str]) -> list[str]:
    text = path.read_text(encoding="utf-8")
    problems = _template_problems(path, text, new)
    for m in _BLOCK.finditer(text):
        name = m["name"]
        if name in new and m["body"] != new[name]:
            problems.append(f"{path}: block '{name}' differs from a fresh run")
    return problems


def _unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate key: {key}")
        obj[key] = value
    return obj


def same_results(committed: str, fresh: str) -> bool:
    """results.json equality, ignoring versions that vary by machine (Node.js)."""
    try:
        a, b = (json.loads(text, object_pairs_hook=_unique_fields) for text in (committed, fresh))
    except ValueError:
        return False
    for data in (a, b):
        if not isinstance(data, dict) or not isinstance(data.get("versions"), dict):
            return False
        for key in VOLATILE_VERSIONS:
            data["versions"].pop(key, None)
    # Python considers True == 1 and False == 0. Machine-readable count types matter.
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
