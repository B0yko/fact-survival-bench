# Method: the fact survival rate

**Fact survival rate**: for one extraction path, the share of a page's declared facts that the path's output still
states bound to their anchor, as decided by the deterministic matcher defined here. Controls are reported but never counted. This page defines every part of it so that a result
can be checked by hand from the files in this repository.

## 1. Declared facts

A page owner (or, for third-party pages, a fixed selection rule) declares the facts an agent should get, in a facts
file (`NAME.facts.yaml`, format in [src/fact_survival/facts.py](../src/fact_survival/facts.py)). Each fact has an
`id`, a `kind`, a `value` and an anchor:

| kind | value | anchor | example |
|---|---|---|---|
| `number` | one number, compared numerically | `label` | `$29`, label `Team` |
| `label_value` | text | `label` | `100 MB`, label `Maximum request size` |
| `title_link` | the visible title | `link` (URL) | `Backups that restore` -> `/guides/backups/` |
| `table_cell` | text, or a number when it has no letters | `row` (key cell), `column`, optional `row_column` | `15` at row `Seats`, column `Team` |

A fact may carry `control: positive` (stated in a plain paragraph; every path should keep it) or `control: negative`
(present only in an element the page hides with the `hidden` attribute or `display:none`). Controls are listed in
every report and excluded from every total.

## 2. Extraction paths

Each path uses a pinned library. See `results/results.json` for the versions. `tests/test_paths.py` checks the
installed `mcp_server_fetch/server.py` for changes in negotiation and slicing. The observer forwards the server's
timeout and cancellation arguments to Readability.js.

- **`mcp-fetch`**: what the pinned MCP fetch server returns for the page. Its non-raw fetch sends
  `Accept: text/markdown, text/html;q=0.9, */*;q=0.8` (`MARKDOWN_ACCEPT`) and returns a
  `text/markdown` response unchanged (`_is_markdown`). So on the 6 third-party pages
  whose sites answer that header with Markdown (and on the boiko.ai snapshot after its fix), this column is the site's
  own Markdown; everywhere else it is `extract_content_from_html` of the HTML, which runs
  readabilipy's `ExtractArticle.js` (Mozilla Readability.js on jsdom) under Node.js and converts the article with
  markdownify. Without a usable Node.js the server falls back to readabilipy's pure-Python extractor; that is its real
  behaviour, so the column then records the engine as `readabilipy (fallback)` with the reason. Whether a fixture's
  site serves its Markdown is the facts file's `markdown_served` key (authored layouts: `false`, their `.md` is the
  owner's reference version).
- **`mcp-fetch-first-5000`**: the first 5,000 characters of `mcp-fetch`, the fetch tool's first response with
  default arguments. `max_length` defaults to 5000 and `start_index` to 0; a call returns
  `content[start_index : start_index + max_length]`, Python characters of the Markdown, not bytes or
  tokens. When more is left the server appends a note to call again with a `start_index` and wraps
  the result in `Contents of URL:`; that envelope is not page content and is not scored. An agent can
  request more with `start_index` or a larger `max_length`; no agent paged in this experiment. This column sits next
  to the full output, never in its place. We compare sets of matched (snapshot, declaration ID) pairs, not
  text offsets. For example, a title in the first line can lose its link if the reference definition falls
  outside the window. A full-only match does not imply the title itself first appeared after the cutoff.
- **`readability-js`**: HTML only, whatever the site serves: `extract_content_from_html(html)` with Readability.js.
  The package installs Readability.js's npm dependencies on first use with open version ranges; fact-survival instead
  installs them once from a lockfile (`fact-survival setup-node`: `@mozilla/readability` 0.6.0, jsdom 31.0.1,
  minimist 1.2.8) and points the package at that directory, so runs are offline and pinned. The Node.js version must
  satisfy every `engines.node` range in that lockfile (jsdom 31: `^22.22.2 || ^24.15.0 || >=26.0.0`). Everything
  else, including the package's second pass that recovers content hidden during progressive rendering (its issue
  #3878), is the package's own code.
- **`readabilipy`**: the same function with `use_readability_js=False`, the server's pure-Python extractor.
- **`trafilatura`**: `trafilatura.extract(html, url=..., output_format="markdown", include_links=True,
  include_tables=True, deduplicate=False)`. Links are switched on because `title_link` facts need them; with
  trafilatura's default (`include_links=False`) every `title_link` fact would be misbound.
- **`markdown-route`**: the page's own Markdown file (`NAME.md`). For third-party pages it exists only where the site
  serves Markdown on `Accept: text/markdown`, saved as served. `n/a` elsewhere; totals count it only where it exists.
- **`raw-markdownify`**: `markdownify.markdownify(html, heading_style="ATX")` over the whole page. A control: it keeps
  navigation and footers too, so it shows what is in the HTML at all, before any main-content extraction.

### The engine that ran, and errors

The server picks its engine per page: Readability.js can return nothing for one page, and the server then uses its
pure-Python extractor for that page (lines 250-262), or the whole simplification can fail and return the sentinel
`<error>Page failed to be simplified from HTML</error>`. fact-survival observes this per page (it wraps the server's
own `extract_article` call and reads the sentinel) and records the engine that actually ran:

- `readability-js` on a page where Readability.js did not run or returned nothing has **no result** for that page:
  every fact is `error`, with the reason, and the page leaves that column's denominator.
- `mcp-fetch` on such a page records the fallback as its engine (it is what the server returns).
- A page where a path fails outright (the sentinel, a worker crash) is `error` on that path, never a page of missing
  facts.
- `fact-survival results` writes nothing if any path has an error on any page (fail closed); committed results
  therefore come from Readability.js on every HTML page. The README headline names the engines that ran.

## 3. Normalisation

The same function ([src/fact_survival/normalize.py](../src/fact_survival/normalize.py)) is applied to the declared
value and to the output, so no rule favours one side:

1. Markdown escapes are undone (`\_` -> `_`).
2. Comma, apostrophe, no-break space, narrow no-break space and thin space between a digit and exactly three digits
   are removed as thousands separators. A plain space is **not** a separator ("up to 3 500-word essays").
3. A unicode minus, en dash or figure dash before a digit is a minus sign, and a space after it is dropped (U+2212,
   space, 29 is -29), unless it joins two numbers or words (a range written with an en dash).
4. Unicode NFKC, curly quotes to straight, every kind of space to one plain space; a space just inside
   a bracket is dropped. Text is case-folded except for recognized data and power symbols after a number.
   This distinguishes `MB` from `Mb` and `mW` from `MW`, including in text-valued table cells.
5. The markers `*`, `_` and backtick are deleted (emphasis and code spans).

**Numbers are whole tokens.** A number token is an optional `-`, digits, optional decimals and an optional exponent,
not glued to a preceding letter, digit or period (`v2` holds no number 2) and not followed by more digits. The period
is the decimal point. A declared number matches a token only when all of these agree:

- the value, sign and exponent included: `-29` and `29e3` are not 29. A minus immediately before a currency
  symbol is part of the amount (`-$29` equals `$-29`); a list marker in `- $29` is not. A comma or apostrophe
  left between digits after removing thousands separators blocks a partial match: `$29,99` is not `$29`;
- the unit written right after the declared number (after a space, a hyphen or nothing; compound units such as
  `kb/s` and a superscript digit such as `km2` included): `16 KB` does not match `16 MB`, `14-month` does not match
  `14-second`;
- the currency sign right before the declared number: `$29` is not `€29`;
- no magnitude word the declaration lacks right after the token: a bare `29` is not `29k`, `29m` or `29 million`.

Text: a label or value is found as a phrase on word boundaries (`Pro` does not match inside `Product`); a hyphenated
word is one word (`no` is not in `no-cache`); a phrase that starts or ends with a digit is a whole number there
(`2.35` is not in `2.351`); a digit after a letter in a declared value also matches with a space or `^` before it,
the ways extractors write a superscript.

## 4. Blocks

The output is split into blocks ([src/fact_survival/mdblocks.py](../src/fact_survival/mdblocks.py)): a heading
line (which opens a section), a pipe-table row (carrying its table's header cells; tables with and without outer pipes
are read, and a table may carry several header rows, as trafilatura writes a caption row first), a list item with its
continuation lines and its indent, or a paragraph. Links are first found across the whole document, so a link whose
text spans several blocks (a card linked as a whole) stays one link; in block text they are replaced by their visible
text (image alt text inside a link counts as link text). Inline links, autolinks and reference-style links
(`[text][label]`, `[text][]`, `[label]` with a `[label]: url` definition) count; text inside code spans and fenced
code is never a link. An escaped opening bracket or angle bracket is literal text. A link's text is kept
apart from digits right next to it, as a reader sees it
(`112,000[1](#fn1)` is not the number 112,0001).

## 5. Binding and outcomes

Binding uses only the fact itself, its own anchor and the output. It never looks at the other declared facts, so
**adding a declaration never changes another fact's outcome** (`tests/test_review_cases.py` checks this invariance).
For each fact, every occurrence of its value in the output is examined:

- **`number`, `label_value`**: the occurrence is bound to the label when the label comes before it, in the same block
  or in an earlier block of the same section (up to and including the heading that opens it; a table row looks only
  inside itself, and the walk back never enters a table), and nothing between them starts another record:
  - no other label of the form `Name:` after a sentence, clause or block boundary, unless the value's block is content
    of the label's block (under its heading, or a deeper list item below its item);
  - no list item at the label item's level or above (`- Team: $49` then `- Personal: $29`: the `$29` belongs to
    Personal);
  - for numbers, no other number of the same currency and unit that the label meets first (`Team: $49 ... $29`: the
    label is already paired with `$49`). For a price without a declared unit, a following word such as "per"
    in `Team: $49 per month. Save $29` does not stop that first price from taking the label.
- **`table_cell`**: survived when the value is in a cell under the column `column`, in a row whose **key cell**
  matches `row`. The key cell is in the first column, or in the column whose header is the fact's optional
  `row_column`; no other cell can stand in for the key. Row and column keys match the **whole** normalized cell:
  `GitHub Free for organizations` cannot stand in for `GitHub Free`. Trailing bracketed reference markers
  (`[2]`, `^[d]`) or a list of footnote numbers (`Requests1, 2, 3, 4`) can be ignored; a lone digit in
  `Team2` stays part of the key. A value in another cell is misbound to that row and column. A
  value found outside any table, in a block that also holds the row key, is **linearised** (the table's structure is
  lost; the report says whether the column key is there too), which is not evidence of a wrong row. A value that
  occurs outside any table without its row key is **missing** (a coincidental occurrence is not the cell), with a
  note saying so.
- **`title_link`**: survived when a link whose visible text contains the title points at `link`. Both are resolved
  against the page URL (a trailing slash is ignored); a declared fragment must match (`#free` is not `#paid`), and
  without one the output's fragment is ignored. A declared link that cannot be resolved is a facts-file error.
  An unresolvable output link is skipped with a diagnostic and never stops the scoring of other links.
  A title present without that link is misbound, and the report says where
  the link went (`link on an image`, `link to /other/`, `no link`).

Outcomes: **survived**, some occurrence is bound to the anchor; **misbound**, the value occurs but no occurrence is
bound to the anchor (the report names what it is attached to instead); **linearised** (`table_cell` only); **missing**,
the value does not occur; **error**, the path failed on the page (section 2); **n/a**, the path has no output for the
page (only `markdown-route`). The fact survival rate is survived / (survived + misbound + linearised + missing), with
error pages and controls left out. Group rates pool the declarations across pages, so a page with more
eligible declarations contributes more weight. They are not averages of per-page percentages. The same
declaration on the same snapshot is paired across the full MCP content and its first window.

### How the matcher is tested

- `tests/test_review_cases.py`: the cases of the independent code review (wrong sibling record, unrelated
  declaration, `14-second`, `29e3`, `-29`, `16 MB`, wrong fragment, code literal, reference link, malformed
  neighbour, impersonated row key, table without outer pipes, linearised cell). On the matcher before the fix 15 of
  its 24 tests failed; the other 9 are controls that must hold before and after.
- `tests/test_mutations.py`: for every numeric fact (53, 31 of them on third-party pages) it changes only the sign,
  the magnitude or the unit of the number everywhere it appears in a real output (the whole-page control of each
  third-party page, the Markdown version of each authored page); no mutated fact may survive.
- Controls: positive controls must survive every path that ran; every third-party fact survives the whole-page
  control; every authored fact survives its Markdown version.

These tests check the rules, not semantic ground truth: no second reader adjudicated preserved and lost facts blind to
the path.

## 6. Corpus

- `fixtures/third_party/`: the main table. Open-licensed pages saved byte for byte as served, with source URL,
  retrieval date, licence and attribution in [fixtures/LICENSES.md](../fixtures/LICENSES.md). Facts were declared by
  the rule in [fixtures/third_party/SELECTION.md](../fixtures/third_party/SELECTION.md) and validated only against
  the `raw-markdownify` control (a test asserts every one survives it); the rule's amendments and one post-run key
  correction are listed there. This is purposive sampling: pages with qualifying tables and unique labels, a size
  cap, and Markdown-serving sites on purpose. No independent timestamp proves every choice preceded trial runs, and
  the matcher was developed on these pages, so the rates describe this set only.
- `fixtures/authored/`: fictional pages, each isolating one layout (tile grid, pricing cards, definition list, figure
  caption, tabs with hidden panels, streamed rendering, repeated labels, nested lists, footnoted numbers, a card with
  its link on the image only, controls). Each has the owner's Markdown version; a test asserts every declared fact
  survives it.
- `fixtures/example/`: the worked example, boiko.ai `/work/` before and after its 22 November 2026 markup fix, built
  from the site's repository at commits `7870db2` and `5c0e5fa`.

## 7. Reproducing

`make results` runs every path over every fixture and writes `results/results.json`, `results/report.md` and the
generated blocks of the README (between `<!-- fact-survival:begin NAME -->` markers). Each generated block
must occur once. Outside the blocks, digits are reserved for URLs, identifiers (licences, arXiv, the window
path) and ISO dates. `make check` regenerates the data in memory and fails on any difference; CI runs it on
every push. Both commands reject unmarked quantities, including in prose and examples. The demo uses the
same validated measurement as the tables. Outputs contain no timestamps, so a fresh run equals the
committed files byte for byte (the Node.js major version is compared, because it changes one result; the full version
is recorded only). Path outputs are not stored: `results/report.md` names, for each block of losses, the command that
prints that path's output (`uv run fact-survival run FIXTURE.html --path PATH --show-output PATH`), and quotes a short
excerpt centred on each misplaced value.
