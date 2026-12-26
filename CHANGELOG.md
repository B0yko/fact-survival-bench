# Changelog

## 0.1.2 · 2026-12-26

- Match complete row and column keys. A longer plan name can no longer supply another plan's missing quota.
- Preserve signs before currency symbols, reject partial comma-separated amounts and respect earlier prices
  followed by words such as "per". Distinguish byte and bit symbols and power prefixes. Escaped link openers
  are literals; malformed link declarations fail on load.
- Record negotiated Markdown in live JSON. Reject non-HTML comparisons, ambiguous facts overrides and invalid
  agent run limits.
- Generate the worked example from each snapshot's non-control declarations and distinguish full-only matches
  from text positions. Move setup ahead of the demo and check the README for unmarked numbers and stale blocks.

## 0.1.1 (tagged 2026-12-06, not yet released)

Documentation and packaging; no result changed.

- The generated first-screen claim names the fact survival rate up front and is split into short sentences; same
  numbers.
- The worked example states both denominators: project links (7 of 19) and all declared facts (9/21).
- README: `make test` and `make test-no-node` under Reproduce; the Results heading names the fact survival rate.
- `SECURITY.md` says `agent` runs its command as arguments without a shell (since 0.1.0).
- The source distribution now ships `scripts/`, `CITATION.cff` and `SECURITY.md`.
- The setup hint for a missing Readability.js reads `uv run fact-survival setup-node`.

## 0.1.0 (tagged 2026-12-06, not yet released)

- Seven columns, each the real library at a pinned version:
  - `mcp-fetch`: what the pinned MCP fetch server (mcp-server-fetch 2026.12.5) returns: the site's own Markdown when
    the site serves it on `Accept: text/markdown`, else its HTML conversion with Readability.js;
  - `mcp-fetch-first-5000`: the first 5,000 characters of that output, cut as the server cuts them (its default
    `max_length`);
  - `readability-js` and `readabilipy`: the server's HTML conversion with Readability.js and with its pure-Python
    fallback;
  - `trafilatura` (Markdown, links on), the page's own Markdown version, and markdownify over the whole page as a
    control.
- The engine that ran is recorded per page; a page where a path fails is an error, excluded from totals, never a page
  of lost facts. `results` writes nothing if any page fails.
- Facts files with four kinds (`number`, `label_value`, `title_link`, `table_cell`, with an optional `row_column`),
  positive and negative controls.
- Matcher with survived, misbound, linearised and missing outcomes. Binding never depends on other declared facts and
  stops at other records; numbers are whole tokens (sign, exponent, unit, currency); link fragments, reference-style
  links and code literals are handled; tables with and without outer pipes.
- Tests: the independent review's cases, a mutation test over real outputs (sign, magnitude, unit), a no-Node job.
- Corpus: 16 open-licensed third-party pages (main table), 11 authored layouts that each isolate one failure, and the
  boiko.ai `/work/` before-and-after example.
- Commands: `demo`, `run`, `check` (a live URL with the server's own Accept header and size limit, stores nothing),
  `agent` (black-box, argv without a shell, failed runs are errors), `results` (regenerates `results/` and the README
  numbers; `--check` in CI), `setup-node` (pinned Readability.js).
