# How the third-party facts were chosen

Written on 2026-12-06 before any facts file, and before any extractor ran on these pages. Facts are
picked from the raw HTML source by the fixed rules below, never by looking at what an extractor
keeps. The only check run while declaring them is the control path `raw-markdownify` (markdownify
over the whole page, which keeps everything): a fact that fails there is mis-declared, and each fix
is listed under "Corrections during validation" at the end.

## Choosing pages

- A page is chosen for its structure (an infobox and a data table on Wikipedia; a table, a
  definition list or a "What's next" section on a docs page), by reading the page itself, before
  any extraction. Topics are varied on purpose.
- A page whose HTML is over 1.5 MB is skipped and another page is taken.
- The HTML is stored exactly as served (`curl --compressed`, body only, UTF-8, unmodified). The
  Markdown version is stored only when the site answers `Accept: text/markdown` with a
  `text/markdown` Content-Type.

## Common definitions

- **Visible text**: the text a reader sees, whitespace collapsed, a `<br>` read as a space,
  without footnote markers (`sup.reference`, e.g. `[3]`), edit links, sort keys and elements
  hidden with `display:none` or a screen-reader-only class. A cell that holds only an image, or
  only text without a letter or digit (a dash standing for n/a), counts as empty.
- **Unique label**: the label of a `number` or `label_value` fact must occur exactly once, as a
  whole phrase (case-insensitive, whitespace collapsed), in the main content's visible text. A
  candidate whose label occurs more often (e.g. a one-word infobox label such as `Group` that
  the prose repeats) is skipped for the next candidate of the same rule. This keeps a lost
  value from passing as kept because the same words sit before it somewhere else.
- **Main content**: Wikipedia `div.mw-parser-output` (the article body); Kubernetes
  `div.td-content`; MDN the `<main>` element's article (`.main-page-content` / `<article>`);
  Cloudflare and GitHub Docs the `<main>` element. Navigation, sidebars, headers and footers are
  never used.
- **Kind of a single-cell value**: `number` when the facts loader accepts the value as exactly one
  number (`parse_number`, e.g. `22`, `8,804,190`, `128 MB`); otherwise `label_value`.
- **A quantity**: a numeral that counts or measures something. Not a year, a date, an ordinal, a
  version, a port in a URL, a footnote, or part of a name or identifier (`Apollo 11`, `HTTP/2`,
  `IPv4`, `x86`).
- **A number value** is the numeral as displayed with a unit or currency symbol written next to it
  (`$5`, `10%`, `128 MB`, `1,000 km`).
- **The 3-word label**: for a number stated in prose, the label is the three words (tokens
  with a letter or digit) immediately before the number in the same sentence, copied verbatim
  as the span from the first to the last of them (link text included, footnote markers
  excluded, so a dash between them stays); fewer when the sentence starts closer to the
  number. Brackets and symbols before the first or after the last word are not part of it.
- A **cell value** is the cell's whole visible text when it is 80 characters or shorter, otherwise
  its first sentence (up to and including the first period followed by a space or the end).
- A **title_link** value is the link's visible text; `link` is its `href` as written in the HTML.

## Wikipedia (English, 7 facts per article)

1. **W1-W3, infobox rows**: the first 3 rows of the first `table.infobox` in document order that
   have a label cell (`th.infobox-label`) and a data cell (`td.infobox-data`) holding a single
   value. Single value: the data cell has no `<br>`, list, nested table, coordinates, image, or
   more than one line of visible text, it is not empty and its visible text is at most 80
   characters. Label = the label cell's visible text with a leading bullet (`•`) and spaces
   stripped; it must be a unique label (see above). Kind by the common definition (number or
   label_value).
2. **W4-W5, data table cells**: the first `table.wikitable` in the main content that has exactly
   one header row (no `colspan` or `rowspan` in the header) and at least 2 body rows; tables that
   fail this are skipped in favour of the next one. In its first body row: the first two
   non-empty cells after the first cell (W4, W5) as `table_cell`, row key = the row's first
   cell, column = that cell's column header text. If the row has only one such cell, W5 is the
   first non-empty cell after the first cell of the second body row.
3. **W6, lead link**: the first link in the first non-empty paragraph of the lead (the `<p>`
   elements before the first `h2`), skipping footnote, pronunciation (`Help:IPA`), audio and
   `File:` links: `title_link` with its visible text and `href`.
4. **W7, lead number**: the first quantity stated in a paragraph of the lead section, as `number`
   with the 3-word label (which must be unique; otherwise the next quantity). If the lead states
   no quantity, W7 is dropped.

## Docs pages (Kubernetes, MDN, Cloudflare, GitHub Docs; 6 to 8 facts per page)

1. **D1-D3, table cells**: the first `<table>` in the main content. Column 2 of its first 3
   usable body rows as `table_cell` (row key = the row's first cell, column = column 2's
   header). A usable row has a column 2 cell that is not empty and holds no list, code block or
   more than one paragraph. If the table has fewer than 3 usable rows, the remaining cells are
   taken from column 3 of the same rows, in row order.
   *Key-value table* (amendment, see below): when that table has no header row (each row is a
   row-header cell and a value cell, as in MDN's summary tables), there is no column to
   declare, so D1-D3 are the first 3 usable rows as `label_value`/`number` facts: label = the
   row header, value = the value cell (kind by the common definition); a row whose label is
   not unique is skipped for the next.
2. **D4, row value**: the first usable body row of the second `<table>` in the main content (if
   there is none, the 4th usable body row of the first table): label = its first cell, value =
   its column 2 cell; kind by the common definition. The label must be unique; if it is not, the
   next usable body row of the same table is taken. If none qualifies, D4 is dropped.
3. **D5, definition**: the first `<dt>`/`<dd>` pair in the main content: label = the term's visible
   text, value = the definition's cell value (as defined for cells), `label_value`. Without a
   `<dl>`, the first list item that starts with a bold or code term followed by `:` or ` - `:
   label = the term, value = the text after the separator, cut like a cell value. The term must
   be a unique label; if it is not, the next pair is taken. If neither exists, D5 is dropped.
4. **D6, next link**: the first link (not an in-page `#` anchor) after the first heading of the
   main content, in page order, whose text is one of "What's next", "See also", "Related
   resources", "Related", "Next steps" or "Specifications"; without such a heading, the first
   link to another page in the first paragraph of the main content. `title_link`.
5. **D7, prose number**: the first quantity stated in a `<p>` of the main content (not in a table,
   list, code block or heading), as `number` with the 3-word label (unique, otherwise the next
   quantity). If none exists, D7 is dropped.

A page keeps 6 to 9 facts; a docs page with fewer than 6 facts after these rules is replaced by
another page of the same site (recorded below). A page whose first table repeats the values of
its first column (so the row key does not identify a row) is also replaced.

**Amendment (2026-12-06, before the first docs facts file, after the Wikipedia ones):** the
key-value table variant of D1-D3, "usable row" in D4, the token definition of the 3-word label
and the page-order wording of D6 were added after reading the structure of the MDN pages (no
extractor had run). None of them changes a Wikipedia fact already declared.

These rules were final before the first facts file was written. While choosing pages (by
structure only), two Wikipedia candidates were dropped because they have no qualifying data
table (`Lua (programming language)`: no wikitable; `Reykjavík`: every wikitable has a spanned
header), and `New Horizons`, `Ljubljana` were dropped for being over 1.5 MB. Kubernetes `Ports and
Protocols` was replaced (every row of its first table starts with `TCP`, so the row key
identifies nothing; no definition, no next section) and so was `Command line tool (kubectl)`
(5 facts: no definition list or term item, its only prose number is a version).

Further candidates dropped while choosing docs pages (structure only, no extractor run):

- Kubernetes `Persistent Volumes`: column 2 of its first table is mostly checkmarks (empty by
  the definition), one usable row.
- MDN: none dropped.
- Cloudflare `R2 pricing` (4 facts: no unique row label in the second table, no term item, no
  link in the first paragraph), `KV limits` (5 facts), `Queues limits` (5 facts: its first
  paragraph is a footnote without a link).
- GitHub Docs `About large files on GitHub` (no table), `Actions limits` and `GitHub-hosted
  runners reference` (first column repeats), `Variables reference` (4 facts), `Actions runner
  pricing` (4), `GitHub Pages limits` and `Repository limits` (no table), `Rate limits for the
  REST API` (5). `Git Large File Storage billing` qualified as well; `GitHub Actions billing`
  was taken instead for topic variety.

## Pages

Fact ids carry the rule in their `note` (W1-W7, D1-D7); drops are in each file's `notes`.

| fixture | facts | kinds | Markdown version |
|---|---|---|---|
| wikipedia-tallinn | 7 | number 4, table_cell 2, title_link 1 | no |
| wikipedia-titanium | 7 | number 2, label_value 2, table_cell 2, title_link 1 | no |
| wikipedia-dawn | 7 | label_value 2, number 2, table_cell 2, title_link 1 | no |
| wikipedia-fortran | 6 (W7 dropped: no quantity in the lead) | label_value 3, table_cell 2, title_link 1 | no |
| k8s-pod-lifecycle | 7 | table_cell 3, label_value 2, title_link 1, number 1 | no |
| k8s-node-pressure-eviction | 7 | table_cell 3, label_value 2, title_link 1, number 1 | no |
| k8s-resource-quotas | 6 (D5 dropped) | table_cell 3, label_value 1, title_link 1, number 1 | no |
| mdn-cache-control | 6 (D4 dropped) | label_value 4, title_link 1, number 1 | no |
| mdn-img | 6 (D4 dropped) | label_value 4, title_link 1, number 1 | no |
| mdn-font-weight | 6 (D5 dropped) | table_cell 3, label_value 1, title_link 1, number 1 | no |
| cloudflare-workers-limits | 6 (D5 dropped) | table_cell 3, number 2, title_link 1 | yes |
| cloudflare-workers-pricing | 6 (D4 dropped) | table_cell 3, label_value 1, title_link 1, number 1 | yes |
| cloudflare-d1-limits | 6 (D5 dropped) | table_cell 3, label_value 1, title_link 1, number 1 | yes |
| cloudflare-durable-objects-limits | 6 (D5 dropped) | table_cell 3, number 2, title_link 1 | yes |
| github-lfs | 6 (D5 dropped) | table_cell 3, number 2, title_link 1 | yes |
| github-actions-billing | 6 (D5 dropped) | table_cell 3, label_value 1, title_link 1, number 1 | yes |

Every Kubernetes and MDN page was asked for `Accept: text/markdown` and answered `text/html`, so
they have no `.md`.

Judgment calls the rules leave (made once, from the page text): a sentence does not end at
`e.g.` (k8s-resource-quotas D7); `1x` (an image density) counts as a quantity, `413` (a status
code) and `1.27` (a version) do not; a unit word next to a number (`30 seconds`, `14-month`) is
part of the value; on Cloudflare a `<sup>` that links to a footnote (`data-footnote-ref`) is a
footnote marker and is left out, a bare `<sup>1, 2, 3, 4</sup>` without a link is page text
and stays (cloudflare-workers-pricing column `Requests1, 2, 3, 4`).

## Corrections during validation

Control run: `uv run fact-survival run fixtures/third_party --path raw-markdownify` (no other
path was run or looked at).

1. **cloudflare-d1-limits, D3 `max-storage-per-account`** (row `Maximum storage per account`,
   value `1 TB (Workers Paid) / 5 GB (Free)`): lost. The cell holds a footnote link between the
   two halves (`1 TB (Workers Paid) [1](#user-content-fn-1) / 5 GB (Free)`), so the value,
   declared without the marker as the rule says, never occurs as one string. Dropped; D3 is
   the next usable row (`Time Travel duration (point-in-time recovery)`, `30 days (Workers
   Paid) / 7 days (Free)`), and D4 moved to the row after it (`Maximum Time Travel restore
   operations`, `10 restores per 10 minutes (per database)`) so that D3 and D4 stay distinct.
2. **wikipedia-dawn, W1 `mission-type`** (`Mission type` / `Vesta/Ceres orbiter`): lost, kept
   as declared. The declaration is right; the matcher misreads the Markdown link
   `[Ceres](https://en.wikipedia.org/wiki/Ceres_(dwarf_planet) "Ceres (dwarf planet)")`: the
   link pattern in `mdblocks.py` stops the URL at the first `)`, so the link title and a `)`
   leak into the visible text (`vesta/ceres "ceres (dwarf planet)") orbiter`). Reported to the
   Lead as a matcher bug.
3. **k8s-resource-quotas, D4 `storageclass-requests`** (label
   `<storage-class-name>.storageclass.storage.k8s.io/requests.storage`): lost, kept as
   declared. The text is literal on the page (`&lt;storage-class-name&gt;` inside `<code>`);
   the matcher's HTML-tag stripping in `mdblocks.py` removes `<storage-class-name>` even
   inside a code span, so label and value both lose it. Reported to the Lead as a matcher bug.

Markdown versions: every declared value occurs verbatim in each `.md`, except two values of
cloudflare-workers-pricing that are there but split by markup (`10 million included per month
<br> +$0.30 per additional million`; `[SQLite storage backend](...) is recommended ...`). No
Markdown version looked stale.

### Corrections by the Lead after the first full run (2026-12-06)

- `cloudflare-workers-pricing` `free-requests` and `standard-requests`: the column key was declared as
  `Requests1, 2, 3, 4`, the header text with its bare `<sup>` footnote markers glued on. The visible label is
  `Requests` (the rule excludes footnote markers), so the key is now `Requests`; the matcher ignores a footnote marker
  glued to a key's last word. No value changed.
