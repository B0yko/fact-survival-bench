"""Turning outcomes into the terminal matrix, results.json and the Markdown report.

Everything here is deterministic: no timestamps, no machine names, fixtures and facts in
a fixed order, so a regenerated file equals the committed one byte for byte.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from .corpus import FixtureResult
from .facts import Fact
from .matcher import (
    ERROR,
    LINEARISED,
    LOST,
    MISBOUND,
    MISSING,
    NOT_APPLICABLE,
    SURVIVED,
)
from .paths import (
    ENGINE_FALLBACK,
    ENGINE_JS,
    ENGINE_SITE_MARKDOWN,
    FETCH_DEFAULT_MAX_LENGTH,
    PATH_DESCRIPTIONS,
    PATH_NAMES,
)

CELL = {
    SURVIVED: "kept",
    MISBOUND: "MISBOUND",
    LINEARISED: "LINEAR",
    MISSING: "LOST",
    ERROR: "ERROR",
    NOT_APPLICABLE: "n/a",
}
# Versions that differ between machines without changing any result.
VOLATILE_VERSIONS = ("node",)


@dataclass
class Counts:
    survived: int = 0
    misbound: int = 0
    linearised: int = 0
    missing: int = 0
    pages: int = 0
    error_pages: int = 0  # pages where the path failed: excluded from every denominator

    @property
    def applicable(self) -> int:
        return self.survived + self.misbound + self.linearised + self.missing

    def as_dict(self) -> dict[str, int]:
        return {
            "survived": self.survived,
            "misbound": self.misbound,
            "linearised": self.linearised,
            "missing": self.missing,
            "applicable": self.applicable,
            "pages": self.pages,
            "error_pages": self.error_pages,
        }


def counted(fact: Fact) -> bool:
    """Controls are reported, never counted in totals."""
    return fact.control is None


def totals(results: list[FixtureResult], group: str | None = None) -> dict[str, Counts]:
    out = {name: Counts() for name in PATH_NAMES}
    for result in results:
        if group is not None and result.fixture.group != group:
            continue
        facts = {f.id: f for f in result.fixture.facts.facts}
        for name, path_result in result.paths.items():
            c = out[name]
            counted_outcomes = [o for o in path_result.outcomes if counted(facts[o.fact_id])]
            if any(o.status == ERROR for o in counted_outcomes):
                c.error_pages += 1
                continue
            applied = False
            for outcome in counted_outcomes:
                if outcome.status == NOT_APPLICABLE:
                    continue
                applied = True
                if outcome.status == SURVIVED:
                    c.survived += 1
                elif outcome.status == MISBOUND:
                    c.misbound += 1
                elif outcome.status == LINEARISED:
                    c.linearised += 1
                else:
                    c.missing += 1
            if applied:
                c.pages += 1
    return out


def survived_ids(results: list[FixtureResult], path: str) -> set[tuple[str, str]]:
    """(fixture, fact) pairs a path kept, controls excluded."""
    kept = set()
    for r in results:
        if path not in r.paths:
            continue
        for fact, o in zip(r.fixture.facts.facts, r.paths[path].outcomes, strict=True):
            if counted(fact) and o.status == SURVIVED:
                kept.add((r.fixture.name, fact.id))
    return kept


def engines(results: list[FixtureResult], path: str) -> dict[str, int]:
    """How many pages each engine actually ran on, for one path (errors as "error")."""
    out: dict[str, int] = {}
    for r in results:
        pr = r.paths.get(path)
        if pr is None or (pr.output.markdown is None and not pr.output.error):
            continue
        engine = "error" if pr.output.error else pr.output.engine
        out[engine] = out.get(engine, 0) + 1
    return out


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    widths = [max(len(r[i]) for r in [header, *rows]) for i in range(len(header))]

    def fmt(r: list[str]) -> str:
        return "  ".join(c.ljust(w) for c, w in zip(r, widths, strict=True)).rstrip()

    return [fmt(header), *[fmt(r) for r in rows]]


def matrix(result: FixtureResult) -> str:
    """The fact-by-path matrix for one fixture, as plain text."""
    names = [n for n in PATH_NAMES if n in result.paths]
    header = ["fact", "kind", *names]
    rows = []
    for i, fact in enumerate(result.fixture.facts.facts):
        label = fact.id + (f" ({fact.control} control)" if fact.control else "")
        rows.append([label, fact.kind, *[CELL[result.paths[n].outcomes[i].status] for n in names]])
    kept = []
    for n in names:
        c = totals([result])[n]
        kept.append(f"{c.survived}/{c.applicable}" if c.applicable else "n/a")
    rows.append(["kept, controls excluded", "", *kept])
    return "\n".join(_table(header, rows))


def describe_loss(fact: Fact, status: str, bound_to: str) -> str:
    value = f"{fact.value!r} ({fact.anchor})"
    if status == MISSING:
        return f"{fact.id}: {value} is not in the output"
    if status == LINEARISED:
        return f"{fact.id}: {value} is present, {bound_to} (table structure lost)"
    return f"{fact.id}: {value} is present but bound to {bound_to}"


def losses(result: FixtureResult, path: str) -> list[str]:
    facts = result.fixture.facts.facts
    return [
        describe_loss(f, o.status, o.bound_to)
        for f, o in zip(facts, result.paths[path].outcomes, strict=True)
        if o.status in LOST and counted(f)
    ]


def engine_line(result: FixtureResult, versions: dict[str, str]) -> str:
    """What actually ran for the MCP columns on this page."""
    parts = []
    mcp = result.paths.get("mcp-fetch")
    if mcp is not None:
        if mcp.output.engine == ENGINE_SITE_MARKDOWN:
            parts.append("mcp-fetch returned the site's own Markdown (the server's negotiation).")
        elif mcp.output.engine == ENGINE_FALLBACK:
            parts.append(
                f"mcp-fetch fell back to readabilipy's pure-Python extractor: {mcp.output.note}. "
                "This is the server's own behaviour without Readability.js."
            )
        elif mcp.output.engine == ENGINE_JS:
            parts.append("mcp-fetch converted the HTML with Readability.js (no Markdown served).")
    js = result.paths.get("readability-js")
    if js is not None:
        if js.output.engine == ENGINE_JS:
            parts.append(
                f"Readability.js {versions['@mozilla/readability']} on jsdom {versions['jsdom']} "
                f"(Node.js {versions['node-major']}), mcp-server-fetch "
                f"{versions['mcp-server-fetch']}."
            )
        else:
            parts.append(f"readability-js: error ({js.output.error}).")
    return " ".join(parts)


def _of(c: Counts) -> str:
    return f"{c.survived}/{c.applicable}" if c.applicable else "n/a"


def claim_line(results: list[FixtureResult], versions: dict[str, str]) -> str:
    """The first-screen claim, computed from the main table (third-party pages), with the
    engines that actually ran."""
    main = [r for r in results if r.fixture.group == "third_party"]
    t = totals(main)
    mcp, first, js = t["mcp-fetch"], t["mcp-fetch-first-5000"], t["readability-js"]
    traf, route = t["trafilatura"], t["markdown-route"]
    ran = engines(main, "mcp-fetch")
    how = []
    if ran.get(ENGINE_SITE_MARKDOWN):
        how.append(
            f"the site's own Markdown on the {ran[ENGINE_SITE_MARKDOWN]} pages that serve it"
        )
    if ran.get(ENGINE_JS):
        how.append(
            f"Readability.js HTML conversion under Node.js {versions.get('node-major', '?')} "
            f"on the other {ran[ENGINE_JS]}"
            if ran.get(ENGINE_SITE_MARKDOWN)
            else f"Readability.js HTML conversion under Node.js {versions.get('node-major', '?')} "
            f"on all {ran[ENGINE_JS]}"
        )
    if ran.get(ENGINE_FALLBACK):
        how.append(f"its pure-Python fallback on {ran[ENGINE_FALLBACK]}")
    if ran.get("error"):
        how.append(f"an error on {ran['error']} (excluded)")
    js_part = (
        f"The Readability.js HTML conversion alone scored {_of(js)}"
        if js.applicable
        else "The Readability.js HTML conversion alone did not run"
    )
    engines_ran = (
        f"The snapshots use {', '.join(how[:-1]) + ' and ' + how[-1] if len(how) > 1 else how[0]}."
        if how
        else ""
    )
    line = (
        f"Fact survival rate on {len(main)} selected documentation and encyclopedia "
        f"snapshots, as scored by a positional matcher: {_of(mcp)} declared facts in the full "
        f"page content for the pinned MCP fetch server, and {_of(first)} in its first "
        f"{FETCH_DEFAULT_MAX_LENGTH:,} characters.\n\n"
        "These are matcher results, not facts an agent necessarily received or understood. "
        "Each declaration counts once, not each page."
    )
    full_ids = survived_ids(main, "mcp-fetch")
    first_ids = survived_ids(main, "mcp-fetch-first-5000")
    only_full, only_first = len(full_ids - first_ids), len(first_ids - full_ids)
    if only_full:
        line += f" {only_full} matched only in the full content, not in the default window."
    if only_first:
        line += (
            f" {only_first} facts match in the first window but not in the full output "
            "(context past the window changes their binding)."
        )
    line += (
        " An agent can request more with `start_index` or a larger `max_length`; "
        "no agent paged in this experiment.\n\n"
        f"{engines_ran} {js_part}, trafilatura Markdown with links enabled {_of(traf)}, "
        f"and the {route.pages} site-provided Markdown files {_of(route)}."
    )
    return line


def outcome_dict(fact: Fact, status: str, bound_to: str, evidence: str) -> dict[str, Any]:
    out: dict[str, Any] = {"id": fact.id, "status": status}
    if bound_to:
        out["bound_to"] = bound_to
    if evidence:
        out["evidence"] = evidence
    return out


def to_json(results: list[FixtureResult], versions: dict[str, str]) -> dict[str, Any]:
    fixtures = []
    for r in results:
        fs = r.fixture.facts
        fixtures.append(
            {
                "name": r.fixture.name,
                "group": r.fixture.group,
                "url": fs.url,
                "markdown_served": r.fixture.markdown_served,
                "facts": [
                    {
                        k: v
                        for k, v in {
                            "id": f.id,
                            "kind": f.kind,
                            "value": f.value,
                            "anchor": f.anchor,
                            "control": f.control,
                        }.items()
                        if v is not None
                    }
                    for f in fs.facts
                ],
                "paths": {
                    name: {
                        "engine": pr.output.engine,
                        **({"note": pr.output.note} if pr.output.note else {}),
                        **({"error": pr.output.error} if pr.output.error else {}),
                        "outcomes": [
                            outcome_dict(f, o.status, o.bound_to, o.evidence)
                            for f, o in zip(fs.facts, pr.outcomes, strict=True)
                        ],
                    }
                    for name, pr in r.paths.items()
                },
            }
        )
    groups = sorted({r.fixture.group for r in results})
    return {
        "schema": "fact-survival/results-v2",
        "versions": versions,
        "paths": {n: PATH_DESCRIPTIONS[n] for n in PATH_NAMES},
        "totals": {g: {n: c.as_dict() for n, c in totals(results, g).items()} for g in groups},
        "fixtures": fixtures,
    }


def dumps(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=1, ensure_ascii=False, sort_keys=False) + "\n"


def _md_escape(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def totals_table(results: list[FixtureResult], group: str) -> list[str]:
    t = totals(results, group)
    lines = [
        "| path | kept | misbound | linearised | lost | facts | pages | errors "
        "| fact survival rate |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name in PATH_NAMES:
        c = t[name]
        if not c.applicable:
            lines.append(f"| {name} | - | - | - | - | 0 | 0 | {c.error_pages} | n/a |")
            continue
        rate = f"{100 * c.survived / c.applicable:.0f}%"
        lines.append(
            f"| {name} | {c.survived} | {c.misbound} | {c.linearised} | {c.missing} "
            f"| {c.applicable} | {c.pages} | {c.error_pages} | {rate} |"
        )
    return lines


def reproduce_command(result: FixtureResult, path: str) -> str:
    """A command that prints the path's output for this fixture (outputs are regenerated,
    not stored)."""
    target = f"fixtures/{result.fixture.group}/{result.fixture.name}.html"
    return f"uv run fact-survival run {target} --path {path} --show-output {path}"


GROUP_TITLES = {
    "third_party": "Main table: open-licensed third-party pages",
    "authored": "Authored layouts (one failure each)",
    "example": "Worked example: boiko.ai /work/ before and after its 22 November 2026 markup fix",
}


def markdown_report(results: list[FixtureResult], versions: dict[str, str]) -> str:
    """The full report: totals per group, then every lost or misbound fact with evidence."""
    out = [
        "# fact-survival results",
        "",
        "Generated by `make results` (`fact-survival results`). Do not edit by hand. Stored here:"
        " statuses, the anchor each value was bound to instead, and a short excerpt of the"
        " output centred on the value. Path outputs are not stored; each block of losses names"
        " the command that regenerates its output.",
        "",
        "Versions: "
        + ", ".join(f"{k} {v}" for k, v in versions.items() if k not in VOLATILE_VERSIONS)
        + ".",
        "",
        "Paths:",
        "",
        *[f"- `{n}`: {PATH_DESCRIPTIONS[n]}" for n in PATH_NAMES],
        "",
    ]
    groups = [g for g in GROUP_TITLES if any(r.fixture.group == g for r in results)]
    for group in groups:
        members = [r for r in results if r.fixture.group == group]
        out += [f"## {GROUP_TITLES[group]}", "", *totals_table(results, group), ""]
        for r in members:
            fs = r.fixture.facts
            out += [f"### {r.fixture.name}", "", f"Source: <{fs.url}>", ""]
            if fs.meta.get("isolates"):
                out += [f"Isolates: {' '.join(str(fs.meta['isolates']).split())}", ""]
            out += ["```text", matrix(r), "```", ""]
            ran = [
                f"{n}: {pr.output.engine}"
                + (f" (error: {pr.output.error})" if pr.output.error else "")
                for n, pr in r.paths.items()
                if n in ("mcp-fetch", "readability-js")
            ]
            out += [f"Engines that ran: {_md_escape('; '.join(ran))}.", ""]
            for name in PATH_NAMES:
                pr = r.paths.get(name)
                if pr is None:
                    continue
                lost = [
                    (f, o) for f, o in zip(fs.facts, pr.outcomes, strict=True) if o.status in LOST
                ]
                if not lost:
                    continue
                out += [f"`{name}` (its output: `{reproduce_command(r, name)}`):", ""]
                for f, o in lost:
                    tag = f" ({f.control} control)" if f.control else ""
                    head = f"- `{f.id}`{tag}: {_md_escape(repr(f.value))} ({_md_escape(f.anchor)})"
                    if o.status == MISSING:
                        out.append(f"{head} is not in the output.")
                        continue
                    verb = "is present" if o.status == LINEARISED else "is bound to"
                    where = o.bound_to if o.status == MISBOUND else f"{o.bound_to}"
                    out.append(
                        f"{head} {verb} {_md_escape(where)}. "
                        f"Output: `{_md_escape(o.evidence).replace('`', '')}`"
                    )
                out.append("")
    return "\n".join(out).rstrip() + "\n"
