# Limitations

What fact-survival does not measure, and where its rules can be wrong. Each item names the rule involved so that a
disputed outcome can be traced.

## Scope

- **Matcher results, not comprehension.** Every rate is what a deterministic positional matcher decided about
  Markdown text. It is not what a model understood, and no second reader adjudicated the outcomes blind to the path.
- **Open extractors, not agents.** The paths are deterministic libraries. Hosted agents may fetch differently
  (their own headers, a headless browser, a model that summarises the page), truncate long pages, or retry. The
  `agent` command runs any agent CLI as a black box, three times, and labels the outcome model-dependent; v0.1 ships
  no recorded agent results.
- **One window, not the agent's paging.** The MCP fetch tool returns 5,000 characters per call by default
  (`max_length=5000` in the pinned mcp-server-fetch). `mcp-fetch` scores the whole output, as if the model read all of
  it; `mcp-fetch-first-5000` scores only the first window. An agent can request more with `start_index` or a larger
  `max_length`; no agent paged in this experiment. Concatenating later windows is not the same as reading them one by
  one: a label in one window and its value in the next bind only in the concatenation, so a paging agent may see less
  than the full-output column. Windows are cut in characters, as the server cuts them.
- **Negotiation is modelled from snapshots.** `mcp-fetch` takes the site's Markdown on the pages whose site answered
  `Accept: text/markdown` with Markdown on 2026-12-06 (recorded per fixture as `markdown_served`). Live, a site can
  change that at any time; `check` asks the live site with the server's own header. It requires an HTML response
  for comparison and rejects other formats that the pinned server would return as raw text.
- **A small, selected corpus.** 16 third-party pages, chosen by purposive sampling (qualifying tables, unique
  labels, a size cap, Markdown-serving sites on purpose), and the matcher was developed on them. Rates describe this
  set; they are not estimates for the web, and accuracy beyond it would need a frozen held-out corpus. The pages are
  documentation and encyclopedia pages, text-heavy and well structured; shops, landing pages and apps appear only as
  authored layouts. The 101 declarations are 38 table cells, 24 label/value pairs, 23 numbers and 16 links chosen by
  a rule, not 101 independent judgements by page owners; some anchors (e.g. "which defaults to") measure a textual
  occurrence more than an owner's priority.
- **Snapshots.** Pages were saved on 2026-12-06. A live page may have changed since; `check` measures the live page.
- **Versions.** Results belong to the pinned versions (mcp-server-fetch 2026.12.18, Readability.js 0.6.0, jsdom
  31.0.1, trafilatura 2.4.0, markdownify 1.2.4). mcp-server-fetch changes often; every result records its versions.
- **The Node.js major version.** Readability.js turns relative links into absolute ones with the global `URL` of
  the Node.js it runs on, against the document's base URL, which the fetch server leaves at `about:blank`. Node.js 24
  refuses to resolve a path against `about:blank`, so Readability.js keeps the link as written. Node.js 22 (checked
  on 22.23.5) resolves a path that carries a fragment to `about:/path#fragment`, so the model gets a broken link.
  In this corpus that turns one `title_link` fact (`cloudflare-workers-pricing`, `free-plan-limits`) from survived
  into misbound. Committed results and CI use Node.js 24; `results/results.json` records the major version, and
  `make check` compares it.

## Matching rules that can disagree with a reader

- **Label before value.** A `number` or `label_value` binds only to a label *before* it. A layout that states the
  value first ("$29 Team plan") is scored as misbound on every path, including the page's own Markdown. Facts files
  should declare labels in reading order.
- **Record boundaries are textual.** Another record is recognised by a `Name:` label after a boundary, a sibling list
  item, or (for numbers) another value of the same currency and unit. A record whose label has no colon ("Postage
  $29" right after "Team $49" in one sentence) is not detected as a boundary, but the same-unit rule still pairs the
  label with `$49` first. Welded text such as "Starter Team $9 $29" binds `Team` to `$9`: positional, by design.
- **Sections are walked back without a distance limit** as long as no other record intervenes. A label several
  paragraphs before the value still binds it.
- **Tables are strict.** A `table_cell` survives only in a Markdown pipe table, under its column, in the row whose key
  cell (first column, or `row_column`) matches. Keys must match in full after normalization and removal of
  recognized footnote marks. An extra qualifier can therefore cause a miss. A table an extractor linearises
  into "Seats 3 15 50" is reported as
  `linearised`, a separate outcome that is not counted as survival even when a reader could still pair the values.
  HTML tables an extractor leaves as raw `<table>` markup are not parsed.
- **Numbers.** A plain space is never a thousands separator and the period is always the decimal point (European
  "1.299,00" is not read as 1299). A declared unit must follow the number and a declared currency precede it; a
  declaration without a unit matches the number followed by any word that is not a magnitude, so `22` matches "22
  protons" as well as "22". "100K+" is the number 100 with unit "k", and matches only "100K".
  Case matters for common data and power symbols after a number, not every SI unit. The matcher does not
  convert equivalent quantities or infer whether a site's lowercase unit is a typo.
- **Links.** A link survives when its visible text *contains* the title; a link around a whole card (title,
  description and image) therefore counts. A URL is compared after resolving it against the page URL, ignoring a
  trailing slash, and ignoring the fragment only when the declaration has none. Query strings must match.
- **Hidden content.** Negative controls show whether a path keeps content the page hides. Tabs and collapsed panels
  are also hidden until clicked; in the `tabs-hidden-panels` layout their facts are counted, because the owner wants
  them read. Whether hidden content should reach a model is a policy question this tool reports but does not answer.

## Controls

Positive controls must survive every path that ran. If one does not, the matcher (or the facts file) is wrong for that
page, not the extractor; the test suite asserts this for the bundled controls. The whole-page control keeping 101 of
101 third-party facts is not independent evidence: facts were validated against that very control.
