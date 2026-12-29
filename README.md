# fact-survival

[![CI](https://github.com/B0yko/fact-survival-bench/actions/workflows/ci.yml/badge.svg)](https://github.com/B0yko/fact-survival-bench/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

Did the price stay with the right plan? Does the title still link to the right page?

fact-survival checks the facts you declare against Markdown from open web extractors. It measures the
**fact survival rate**: the share of a page's declared facts that a fetch path's output still states bound to their label.
[docs/method.md](docs/method.md) defines the matching rules. The [results](#results-fact-survival-rate-by-path)
show which facts went missing or ended up under the wrong label.

<!-- fact-survival:begin claim -->
Fact survival rate on 16 selected documentation and encyclopedia snapshots, as scored by a positional matcher: 98/101 declared facts in the full page content for the pinned MCP fetch server, and 51/101 in its first 5,000 characters.

These are matcher results, not facts an agent necessarily received or understood. Each declaration counts once, not each page. 47 matched only in the full content, not in the default window. An agent can request more with `start_index` or a larger `max_length`; no agent paged in this experiment.

The snapshots use the site's own Markdown on the 6 pages that serve it and Readability.js HTML conversion under Node.js 24 on the other 10. The Readability.js HTML conversion alone scored 97/101, trafilatura Markdown with links enabled 95/101, and the 6 site-provided Markdown files 36/36.
<!-- fact-survival:end claim -->

## Install

From source with [uv](https://docs.astral.sh/uv/):

<!-- fact-survival:begin setup -->
Use Node.js 24 with npm to reproduce these results ([why the major version matters](docs/limitations.md)). The pinned jsdom requires `^22.22.2 || ^24.15.0 || >=26.0.0`.
<!-- fact-survival:end setup -->

```sh
git clone https://github.com/B0yko/fact-survival-bench.git fact-survival
cd fact-survival
uv sync --locked
uv run fact-survival setup-node
uv run fact-survival demo
```

The initial sync and `setup-node` can download dependencies. The demo and corpus run offline after setup.
`setup-node` installs the [locked dependencies](src/fact_survival/node/) in `~/.cache/fact-survival/`.
Without them, `mcp-fetch` uses the server's Python fallback for HTML and `readability-js` reports an error.
`make results` requires Readability.js to work on every page.

### Can I reproduce the scores without fetching the pages?

Yes. After setup, `uv run --locked --offline fact-survival results --check` runs the bundled snapshots again
and compares the [machine-readable results](results/results.json), [report](results/report.md) and generated
README blocks. It does not update them or contact the original sites.

## Offline demo

A fictional pricing page with plan cards, a comparison table and a cancellation policy. The bottom row
excludes the positive control. To see the Markdown behind a loss, run
`uv run fact-survival run fixtures/authored/pricing-table.html --show-output mcp-fetch`.

<!-- fact-survival:begin demo -->
```text
$ uv run fact-survival demo
fact-survival demo: fixtures/authored/pricing-table.html (8 declared facts, 7 paths, offline)

fact                                 kind         mcp-fetch  mcp-fetch-first-5000  readability-js  readabilipy  trafilatura  markdown-route  raw-markdownify
starter-price                        number       LOST       LOST                  LOST            kept         LOST         kept            kept
team-price                           number       LOST       LOST                  LOST            kept         LOST         kept            kept
business-price                       number       LOST       LOST                  LOST            kept         LOST         kept            kept
team-signup                          title_link   LOST       LOST                  LOST            MISBOUND     LOST         kept            kept
team-seats                           table_cell   kept       kept                  kept            kept         kept         kept            kept
business-storage                     table_cell   kept       kept                  kept            kept         kept         kept            kept
team-history                         table_cell   kept       kept                  kept            kept         kept         kept            kept
cancel-retention (positive control)  label_value  kept       kept                  kept            kept         kept         kept            kept
kept, controls excluded                           3/7        3/7                   3/7             6/7          3/7          7/7             7/7

Not kept on mcp-fetch:
  starter-price: '$9' (label 'Starter') is not in the output
  team-price: '$29' (label 'Team') is not in the output
  business-price: '$79' (label 'Business') is not in the output
  team-signup: 'Start with Team' (link /signup?plan=team) is not in the output

mcp-fetch converted the HTML with Readability.js (no Markdown served). Readability.js 0.6.0 on jsdom 31.0.1 (Node.js 24), mcp-server-fetch 2026.12.18.
Whole corpus: fact-survival run. Your own page: fact-survival check URL --facts F.
```
<!-- fact-survival:end demo -->

`LOST`: the value is not in the output. `MISBOUND`: the value is there, but not attached to its label, row, column or
link. `LINEAR`: a table cell's value is there, but outside any table (structure lost, not a wrong row). `ERROR`: the
path failed on the page (not counted). Every fixture, facts file and outcome behind this is in the repo; path outputs are
not stored but regenerated by one command (`uv run fact-survival run FIXTURE.html --show-output PATH`), and
[docs/method.md](docs/method.md) defines each rule.

## Usage

```sh
uv run fact-survival demo                                  # the pricing-table fixture, every path
uv run fact-survival run                                   # the whole bundled corpus
uv run fact-survival run page.html                         # your saved page, with page.facts.yaml next to it
uv run fact-survival check https://your.site/page --facts facts.yaml   # a live page, stores nothing
uv run fact-survival run fixtures/authored/tile-grid.html --show-output readability-js
```

A facts file lists what should survive extraction. Each value has an anchor: a label, link or table position.
This excerpt comes from [the pricing demo](fixtures/authored/pricing-table.facts.yaml). Relative links use the
page URL. Use `run --facts FILE` to override the declarations for a single HTML file.

<!-- fact-survival:begin facts-example -->
```yaml
page: pricing-table
url: https://notes.example/pricing
facts:
- id: team-price
  kind: number
  value: $29
  label: Team
- id: team-signup
  kind: title_link
  value: Start with Team
  link: /signup?plan=team
- id: team-seats
  kind: table_cell
  value: '15'
  row: Seats
  column: Team
- id: cancel-retention
  kind: label_value
  value: ninety days
  label: if I cancel
  control: positive
  note: A plain paragraph; every path must keep it.
```
<!-- fact-survival:end facts-example -->

`check` uses the fetch server's `Accept` header, size limit and decoding rules. If the site serves Markdown,
`mcp-fetch` and `markdown-route` get that response. The HTML columns use a separate request. If the site doesn't
return HTML for comparison, `check` stops rather than scoring another format as HTML. Relative output links resolve
against the final URL after redirects. Add `--json` to `run` or `check` for machine-readable output.

For a CI check, add `--strict`. A failed extractor now returns a nonzero exit code while `--json` still reports
each outcome on stdout. A missing fact is a measurement, not an extractor failure. The MCP server's own
fallback is a valid result for that path. Select `--path readability-js` to require that engine.

Use one YAML key per field and quote text that looks like a boolean. Repeating a fixture, for example by
passing both a file and its directory, stops the run before extraction.

For a separate, model-dependent measurement, `agent` runs a CLI you supply. It splits the command into arguments
without a shell and replaces `{url}` inside each argument, or appends the URL. A failed run counts as an error,
not a loss, and the command exits nonzero. `--runs` takes a positive integer and `--timeout` takes a positive,
finite duration in seconds.

```sh
uv run fact-survival agent --cmd 'my-agent fetch {url}' --url https://your.site/page --facts facts.yaml
```

## How it works

| path | what runs |
|---|---|
| `mcp-fetch` | Full page content for [mcp-server-fetch](https://pypi.org/project/mcp-server-fetch/): the site's Markdown when served on `Accept: text/markdown`, otherwise its HTML conversion with Readability.js |
| `mcp-fetch-first-5000` | The default first window of `mcp-fetch`, excluding the URL wrapper and continuation hint |
| `readability-js` | HTML only: the server's `extract_content_from_html` with Readability.js, whether or not the site serves Markdown |
| `readabilipy` | HTML only: the same function with `use_readability_js=False`, the server's pure-Python fallback |
| `trafilatura` | [trafilatura](https://github.com/adbar/trafilatura), `extract(output_format="markdown", include_links=True)` |
| `markdown-route` | the page's own Markdown version, standing in for `Accept: text/markdown` |
| `raw-markdownify` | [markdownify](https://github.com/matthewwithanm/python-markdownify) over the whole page, including navigation and footers, as a control |

The [report](results/report.md) lists pinned versions and the engine for each page: Readability.js,
the server's fallback, the site's Markdown or an error. Pages with errors do not count as lost facts.
[docs/method.md](docs/method.md) cites the server's source lines for the negotiation and the window.

Each path's output is split into blocks (headings, paragraphs, list items, table rows), and each fact gets one
outcome: **survived** (value present and bound to its anchor), **misbound** (value present, anchor missing or
attached to another record), **linearised** (a table cell's value present outside any table), or **missing**. A
`number` or `label_value` is bound to its label when the label comes before it, in its block or back through its
section, with no other record in between (another `Name:` label, a sibling list item, or, for numbers, another value
of the same currency and unit); whether a fact survives never depends on which other facts are declared. A
`table_cell` must sit under its column in the row whose key cell matches; a `title_link` must stay a link to its URL,
fragment included when one is declared. Numbers are whole tokens on both sides: sign, exponent, unit and currency
included. The full rules, with what they deliberately ignore, are in [docs/method.md](docs/method.md); the review cases
and a mutation test that changes only a number's sign, magnitude or unit in real outputs are in `tests/`.

Two kinds of control keep the matcher honest: positive controls (facts in a plain paragraph; every path must keep
them) and negative controls (facts only in a `hidden` or `display:none` element; whether a path keeps them is
reported, never counted as success).

## Results: fact survival rate by path

Main table: open-licensed third-party snapshots (Wikipedia, Kubernetes, MDN, Cloudflare and GitHub Docs, with their
licences in [fixtures/LICENSES.md](fixtures/LICENSES.md)). Facts were declared by the fixed rule in
[fixtures/third_party/SELECTION.md](fixtures/third_party/SELECTION.md) and validated only against the whole-page
control; its amendments and one post-run key correction are listed there. This is purposive sampling (pages with
qualifying tables and unique labels, including Markdown-serving sites), not a random sample, and the matcher was
developed on these pages: the rates describe this set, not the web. Controls excluded.

<!-- fact-survival:begin main-table -->
| path | kept | misbound | linearised | lost | facts | pages | errors | fact survival rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| mcp-fetch | 98 | 1 | 0 | 2 | 101 | 16 | 0 | 97% |
| mcp-fetch-first-5000 | 51 | 6 | 0 | 44 | 101 | 16 | 0 | 50% |
| readability-js | 97 | 2 | 0 | 2 | 101 | 16 | 0 | 96% |
| readabilipy | 80 | 21 | 0 | 0 | 101 | 16 | 0 | 79% |
| trafilatura | 95 | 1 | 0 | 5 | 101 | 16 | 0 | 94% |
| markdown-route | 36 | 0 | 0 | 0 | 36 | 6 | 0 | 100% |
| raw-markdownify | 101 | 0 | 0 | 0 | 101 | 16 | 0 | 100% |

Examples of unmatched declarations:

- `mcp-fetch` on [mdn-cache-control](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Cache-Control): 'Request header, Response header' (label 'Header type'), not in the output.
- `readability-js` on [mdn-cache-control](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Cache-Control): 'Request header, Response header' (label 'Header type'), not in the output.
- `trafilatura` on [cloudflare-workers-limits](https://developers.cloudflare.com/workers/platform/limits/): 'KV limits' (link /kv/platform/limits/), not in the output.
- `markdown-route`: no losses on scored pages.
<!-- fact-survival:end main-table -->

Authored layouts, each built to isolate one way a fact gets lost (kept facts per path):

<!-- fact-survival:begin authored-table -->
| fixture | mcp-fetch | mcp-fetch-first-5000 | readability-js | readabilipy | trafilatura | markdown-route | raw-markdownify |
|---|---:|---:|---:|---:|---:|---:|---:|
| card-image-link | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 3/3 | 0/3 |
| definition-list | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| figure-caption | 3/3 | 3/3 | 3/3 | 3/3 | 0/3 | 3/3 | 3/3 |
| footnoted-numbers | 1/3 | 1/3 | 1/3 | 3/3 | 3/3 | 3/3 | 1/3 |
| nested-lists | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| pricing-table | 3/7 | 3/7 | 3/7 | 6/7 | 3/7 | 7/7 | 7/7 |
| repeated-labels | 2/5 | 2/5 | 2/5 | 2/5 | 2/5 | 5/5 | 2/5 |
| streamed-ssr | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| tabs-hidden-panels | 1/4 | 1/4 | 1/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| tile-grid | 6/6 | 6/6 | 6/6 | 2/6 | 2/6 | 6/6 | 6/6 |
| all | **28/43** | **28/43** | **28/43** | **32/43** | **26/43** | **43/43** | **35/43** |

Where facts get lost: 7 of 10 authored layouts, each built to isolate one way a fact goes missing, lose facts on at least one extractor (kept of declared):

- Cards linked only on their image (`card-image-link`): Readability.js 0/3, trafilatura 0/3, no-Node fallback 0/3, Markdown version 3/3.
- Metrics stated only in a figure caption (`figure-caption`): Readability.js 3/3, trafilatura 0/3, no-Node fallback 3/3, Markdown version 3/3.
- Numbers followed by a plain superscript footnote marker (`footnoted-numbers`): Readability.js 1/3, trafilatura 3/3, no-Node fallback 3/3, Markdown version 3/3.
- Pricing cards next to a comparison table (`pricing-table`): Readability.js 3/7, trafilatura 3/7, no-Node fallback 6/7, Markdown version 7/7.
- Cards whose price badge comes before the model name (`repeated-labels`): Readability.js 2/5, trafilatura 2/5, no-Node fallback 2/5, Markdown version 5/5.
- Tabs whose inactive panels are hidden (`tabs-hidden-panels`): Readability.js 1/4, trafilatura 4/4, no-Node fallback 4/4, Markdown version 4/4.
- Tiles that are one link around image, title and metric (`tile-grid`): Readability.js 6/6, trafilatura 2/6, no-Node fallback 2/6, Markdown version 6/6.
<!-- fact-survival:end authored-table -->

Worked example: on [boiko.ai/work/](https://boiko.ai/work/), each project link moved from the whole tile to
the project name. Both snapshots come from the site's repository (content by Andrii Boiko, included as test data).

<!-- fact-survival:begin example-table -->
Readability.js kept 7 of 19 project links before the fix and 19 of 19 after it. For trafilatura the counts were 0 of 19 and 19 of 19. The full `mcp-fetch` path kept 7 of 19 before and 19 of 19 after, when the site also served Markdown.

The table includes the numbers as well as the links. On Readability.js that gives 9/21 before and 21/21 after.

| fixture | mcp-fetch | mcp-fetch-first-5000 | readability-js | readabilipy | trafilatura | markdown-route | raw-markdownify |
|---|---:|---:|---:|---:|---:|---:|---:|
| boiko-work-after | 21/21 | 21/21 | 21/21 | 2/21 | 21/21 | 21/21 | 21/21 |
| boiko-work-before | 9/21 | 9/21 | 9/21 | 2/21 | 0/21 | 21/21 | 21/21 |
| all | **30/42** | **30/42** | **30/42** | **4/42** | **21/42** | **42/42** | **42/42** |
<!-- fact-survival:end example-table -->

Every fact on every path, with the anchor a lost value was bound to instead, a short excerpt of the output centred on
it, the engine that ran, and the command that prints each path's full output: [results/report.md](results/report.md)
and [results/results.json](results/results.json). Reproduce:

```sh
make check          # = uv run fact-survival results --check: compare with the committed run first
make results        # = uv run fact-survival results: rewrite results/ and the generated blocks
make test           # = uv run pytest -q: the test suite, offline (Readability.js tests need setup-node)
make test-no-node   # the same suite with every node hidden from PATH: the supported no-Node mode
```

## Limitations

- The measurements describe a small, selected corpus. They do not estimate how often a fetch path loses facts on the web.
- Open extractors only. What an agent finally shows a model can differ (its own model step, truncation, retries).
- The binding rule is positional: a label must come before its value. Layouts that state the value first are scored
  as misbound even when a human would pair them. See [docs/limitations.md](docs/limitations.md) for this and the other
  known blind spots.
- Snapshots are fixed in time; live pages change. `check` reads a live page and stores nothing.

## Related work

- [LexBench-Web-Fetch](https://arxiv.org/abs/2612.28703) scores registered facts on live fetch tasks.
  [OmniParseBench](https://arxiv.org/abs/2612.37952) checks claims in parsed documents. Here the page is fixed:
  compare the site's Markdown, the HTML conversion and the first window against the same declarations.

- [WebMainBench](https://github.com/opendatalab/WebMainBench) (with [arXiv:2511.23119](https://arxiv.org/abs/2511.23119))
  scores main-content extractors on text, code, formula and tables (edit distance, TEDS). Here the unit of
  evaluation is a declared fact and its anchor.
- [agent-reading-test](https://github.com/agent-ecosystem/agent-reading-test) plants canary tokens in test pages and
  scores what an agent pipeline delivered; [afdocs](https://github.com/agent-ecosystem/afdocs) (it powers Fern's
  Agent Score) and the [Agent-Friendly Documentation Spec](https://github.com/agent-ecosystem/agent-docs-spec) grade
  documentation sites. These are black-box and per agent; fact-survival is the deterministic extractor layer under
  them, explainable per fact.
- [unglue](https://github.com/kotophalk/unglue) documents label-value welding in trafilatura and readability and
  keeps block boundaries through extraction.

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

## Citation

See [CITATION.cff](CITATION.cff). Author: Andrii Boiko, [boiko.ai](https://boiko.ai).

## License

Apache-2.0 for the code and the authored fixtures. Third-party snapshots in `fixtures/third_party/` keep their own
licences (CC BY-SA 4.0, CC BY 4.0, CC BY-SA 2.5), listed per file in [fixtures/LICENSES.md](fixtures/LICENSES.md).
