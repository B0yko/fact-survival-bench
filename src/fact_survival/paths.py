"""The extraction paths: each turns one page into the Markdown a model would read.

Every path calls the real library at a pinned version; nothing here re-implements an
extractor. The versions are recorded with every result (`versions()`).
"""

from __future__ import annotations

import contextlib
import importlib
import io
import warnings
from collections.abc import Callable
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from typing import Any, cast

from . import nodejs

# Paths in the order every table shows them.
PATH_NAMES: tuple[str, ...] = (
    "mcp-fetch",
    "mcp-fetch-first-5000",
    "readability-js",
    "readabilipy",
    "trafilatura",
    "markdown-route",
    "raw-markdownify",
)

PATH_DESCRIPTIONS: dict[str, str] = {
    "mcp-fetch": (
        "what the pinned MCP fetch server returns for the page: the site's own Markdown when "
        "the site serves it on Accept: text/markdown, else extract_content_from_html of the "
        "HTML (Readability.js under Node.js)"
    ),
    "mcp-fetch-first-5000": (
        "the first 5,000 characters of mcp-fetch: the fetch tool's first response with its "
        "default max_length (an agent can request more with start_index or a larger "
        "max_length)"
    ),
    "readability-js": (
        "HTML only: mcp-server-fetch extract_content_from_html with Readability.js under Node.js"
    ),
    "readabilipy": (
        "HTML only: mcp-server-fetch extract_content_from_html(use_readability_js=False), the "
        "server's pure-Python fallback"
    ),
    "trafilatura": "trafilatura.extract(output_format='markdown', include_links=True)",
    "markdown-route": "the page's own Markdown version (stands in for Accept: text/markdown)",
    "raw-markdownify": "markdownify on the whole page (control: keeps everything, chrome included)",
}


# The pinned tool slices page content by Python characters, not tokens or bytes.
# Exclude the response envelope and continuation hint. tests/test_paths.py checks
# the default window, starting index and slice against the installed server.
FETCH_DEFAULT_MAX_LENGTH = 5000

ENGINE_JS = "Readability.js"
ENGINE_FALLBACK = "readabilipy (fallback)"
ENGINE_PY = "readabilipy"
ENGINE_SITE_MARKDOWN = "site Markdown (negotiated)"


@dataclass(frozen=True)
class PathOutput:
    """What one path produced for one page."""

    path: str
    markdown: str | None  # None: the path does not apply to this page (no Markdown version)
    engine: str  # what actually ran on this page, e.g. "Readability.js" or ENGINE_FALLBACK
    note: str = ""
    error: str = ""  # the path failed on this page: its facts are errors, not losses


def quiet_import(name: str) -> Any:
    """Import a module without the warning urllib3 gives on import when PySocks is absent
    (trafilatura and the MCP SDK import it): noise for an offline run."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return importlib.import_module(name)


def _mcp_fetch_module() -> Any:
    return quiet_import("mcp_server_fetch.server")


def _failed(markdown: str) -> bool:
    """The server's sentinel for a page it could not simplify (simplify.FAILED)."""
    simplify = quiet_import("mcp_server_fetch.simplify")
    return bool(markdown == simplify.FAILED)


def _convert(html: str, use_js: bool) -> tuple[str, bool | None, str]:
    """The server's own conversion of `html`, whether Readability.js returned an article on
    the page's first pass (None: it was not asked), and what the server logged."""
    server = _mcp_fetch_module()
    original = server.extract_article
    first_pass: list[bool] = []

    def observed(page: str, *args: Any, **kwargs: Any) -> str | None:
        # Keep the server's own time budget and cancellation signal intact.
        article = original(page, *args, **kwargs)
        first_pass.append(article is not None)
        return cast("str | None", article)

    log = io.StringIO()
    server.extract_article = observed
    try:
        with contextlib.redirect_stderr(log):
            markdown = server.extract_content_from_html(html, use_readability_js=use_js)
    finally:
        server.extract_article = original
    ran = first_pass[0] if first_pass else None
    return str(markdown), ran, " ".join(log.getvalue().split())


def run_readability_js(html: str) -> PathOutput:
    """The server's HTML conversion with Readability.js, observed per page.

    The package installs Readability.js's npm dependencies on first use, which needs the
    network. To keep runs offline and pinned, the dependencies come from
    `fact-survival setup-node` (a lockfile shipped in this package). When Readability.js is
    not set up, or returns nothing on this page and the server falls back to its
    pure-Python extractor, this column has no Readability.js output for the page: an error,
    with the reason, never a page of lost facts.
    """
    js_dir = nodejs.ready_dir()
    if js_dir is None:
        reason = nodejs.not_ready_reason()
        return PathOutput("readability-js", None, "not run", error=reason)
    nodejs.point_mcp_fetch_at(js_dir)
    markdown, ran, log = _convert(html, use_js=True)
    if _failed(markdown):
        return PathOutput("readability-js", None, "error", error=f"simplification failed: {log}")
    if not ran:
        why = log or "Readability.js returned no article"
        return PathOutput("readability-js", markdown, ENGINE_FALLBACK, error=f"fell back: {why}")
    return PathOutput("readability-js", markdown, ENGINE_JS)


def run_readabilipy(html: str) -> PathOutput:
    markdown, _, log = _convert(html, use_js=False)
    if _failed(markdown):
        return PathOutput("readabilipy", None, "error", error=f"simplification failed: {log}")
    return PathOutput("readabilipy", markdown, ENGINE_PY)


def run_mcp_fetch(
    html: str, markdown_served: str | None, js: PathOutput | None = None
) -> PathOutput:
    """What the pinned server returns for the page: its
    fetch asks for `text/markdown` first and returns a Markdown response unchanged; else it
    converts the HTML, with Readability.js when it runs and its own pure-Python fallback
    when it does not (a fallback is the server's real behaviour here, recorded as the
    engine, not an error)."""
    if markdown_served is not None:
        return PathOutput("mcp-fetch", markdown_served, ENGINE_SITE_MARKDOWN)
    js = js or run_readability_js(html)
    if js.engine == ENGINE_JS:
        return PathOutput("mcp-fetch", js.markdown, ENGINE_JS)
    if js.markdown is not None and js.engine == ENGINE_FALLBACK:
        return PathOutput("mcp-fetch", js.markdown, ENGINE_FALLBACK, note=js.error)
    if js.engine == "not run":
        py = run_readabilipy(html)
        if py.error:
            return PathOutput("mcp-fetch", None, "error", error=py.error)
        return PathOutput("mcp-fetch", py.markdown, ENGINE_FALLBACK, note=js.error)
    return PathOutput("mcp-fetch", None, "error", error=js.error)


def first_window(full: PathOutput, max_length: int = FETCH_DEFAULT_MAX_LENGTH) -> PathOutput:
    """The fetch tool's first response with default arguments: `content[0:max_length]`,
    cut exactly as server.py line 1099 cuts it (start_index 0)."""
    name = "mcp-fetch-first-5000"
    if full.error or full.markdown is None:
        return PathOutput(name, None, full.engine, error=full.error or "no output")
    window = full.markdown[0 : 0 + max_length]
    note = f"first {len(window):,} of {len(full.markdown):,} characters"
    if full.note:
        note = f"{note}; {full.note}"
    return PathOutput(name, window, full.engine, note=note)


def run_trafilatura(html: str, url: str | None = None) -> PathOutput:
    trafilatura = quiet_import("trafilatura")
    markdown = trafilatura.extract(
        html,
        url=url,
        output_format="markdown",
        include_links=True,
        include_tables=True,
        deduplicate=False,
    )
    return PathOutput("trafilatura", markdown or "", "trafilatura")


def run_raw_markdownify(html: str) -> PathOutput:
    import markdownify

    markdown = markdownify.markdownify(html, heading_style=markdownify.ATX)
    return PathOutput("raw-markdownify", markdown, "markdownify")


def run_markdown_route(markdown: str | None) -> PathOutput:
    if markdown is None:
        return PathOutput("markdown-route", None, "none", note="no Markdown version")
    return PathOutput("markdown-route", markdown, "page Markdown")


def run_all(
    html: str,
    markdown_version: str | None,
    url: str | None = None,
    only: tuple[str, ...] = PATH_NAMES,
    markdown_served: bool | None = None,
) -> dict[str, PathOutput]:
    """Every path in `only`, in the standard order. `markdown_served`: whether the site
    answers Accept: text/markdown with `markdown_version` (default: whenever there is one)."""
    served = markdown_version is not None if markdown_served is None else markdown_served
    cache: dict[str, PathOutput] = {}

    def once(name: str, make: Callable[[], PathOutput]) -> PathOutput:
        if name not in cache:
            cache[name] = make()
        return cache[name]

    def js() -> PathOutput:
        return once("readability-js", lambda: run_readability_js(html))

    def mcp() -> PathOutput:
        md = markdown_version if served else None
        return once("mcp-fetch", lambda: run_mcp_fetch(html, md, None if served else js()))

    runners: dict[str, Callable[[], PathOutput]] = {
        "mcp-fetch": mcp,
        "mcp-fetch-first-5000": lambda: first_window(mcp()),
        "readability-js": js,
        "readabilipy": lambda: run_readabilipy(html),
        "trafilatura": lambda: run_trafilatura(html, url),
        "markdown-route": lambda: run_markdown_route(markdown_version),
        "raw-markdownify": lambda: run_raw_markdownify(html),
    }
    return {name: runners[name]() for name in PATH_NAMES if name in only}


def versions() -> dict[str, str]:
    """The versions every result depends on."""
    out = {
        name: version(name)
        for name in (
            "fact-survival",
            "mcp-server-fetch",
            "readabilipy",
            "trafilatura",
            "markdownify",
            "beautifulsoup4",
        )
    }
    out.update(nodejs.versions())
    return out


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")
