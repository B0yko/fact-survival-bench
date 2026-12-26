"""Deciding, per declared fact, whether it survived an extraction path bound to its anchor.

Outcomes per fact (the full rules with examples are in docs/method.md):

- **survived**: the value is present and bound to its anchor;
- **misbound**: the value is present, but not bound to its anchor (the label is gone, it
  belongs to another record, or it sits in another row, column or link);
- **linearised** (`table_cell` only): the value is present outside any table, in a block
  with its row key: the table's structure is lost, which is not evidence of a wrong row (a
  bare value elsewhere, without the row key, is `missing`);
- **missing**: the value is not in the output at all;
- **error**: the path failed on this page (set by the caller; never counted as missing);
- **n/a**: the path has no output for this page.

Binding depends only on the fact, its own anchor and the output, never on which other
facts are declared, so adding a declaration never changes another fact's status:

- `number`, `label_value`: an occurrence of the value is bound to the label when the label
  comes before it in the same block, or in an earlier block of the same section (the walk
  back never enters a table, and a table row only looks inside itself), and nothing
  between them starts another record: no other label of the form `Name:` after a sentence
  or block boundary (unless it sits in a child of the label's block: content under a
  heading, a nested list item), no list item at the label item's level or above, and, for
  numbers, no other number of the same currency and unit that the label meets first.
- `table_cell`: the value is in a pipe-table cell under the column `column`, in a row
  whose key cell (the first column, or the column named `row_column`) matches `row`.
- `title_link`: a link whose visible text contains the title points at `link` (both
  resolved against the page URL; a trailing slash is ignored; a declared fragment must
  match). Code literals are not links; reference-style links count.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from .facts import Fact, FactSet
from .mdblocks import Block, Link, document_links, parse
from .normalize import (
    NUMBER,
    normalize,
    normalize_url,
    number_spans,
    number_spec,
    phrase_spans,
    spec_at,
)

SURVIVED = "survived"
MISBOUND = "misbound"
LINEARISED = "linearised"
MISSING = "missing"
ERROR = "error"
NOT_APPLICABLE = "n/a"
STATUSES = (SURVIVED, MISBOUND, LINEARISED, MISSING, ERROR, NOT_APPLICABLE)
LOST = (MISBOUND, LINEARISED, MISSING)

_EVIDENCE_CHARS = 240


@dataclass(frozen=True)
class Outcome:
    fact_id: str
    status: str
    bound_to: str = ""  # not survived: what the value is attached to instead
    evidence: str = ""  # an excerpt of the output, centred on the value


def _excerpt(text: str, center: int, width: int) -> str:
    start = max(0, min(center - width // 2, len(text) - width))
    piece = text[start : start + width]
    return ("…" if start > 0 else "") + piece + ("…" if start + width < len(text) else "")


def _evidence(block: Block, span: tuple[int, int] | None = None) -> str:
    """An excerpt of the block as the extractor wrote it, centred on the matched span."""
    shown = block.visible or " ".join(block.raw.split())
    if len(shown) <= _EVIDENCE_CHARS:
        return shown
    if span is None:
        return _excerpt(shown, 0, _EVIDENCE_CHARS)
    wanted = block.text[span[0] : span[1]]
    center = round((span[0] + span[1]) / 2 * len(shown) / max(1, len(block.text)))
    for width in (_EVIDENCE_CHARS, 2 * _EVIDENCE_CHARS):
        piece = _excerpt(shown, center, width)
        if wanted in normalize(piece):
            return piece
    # Normalisation moved the text too far for a proportional guess: quote the normalised text.
    return _excerpt(block.text, (span[0] + span[1]) // 2, _EVIDENCE_CHARS)


# --- number and label_value ------------------------------------------------------------

# A record boundary inside a gap of text: a sentence end, a clause, a table cell, a block.
_BOUNDARY = re.compile(r"[.;,|!?\n]")


def _value_spans(fact: Fact, text: str) -> list[tuple[int, int]]:
    if fact.kind == "number":
        spec = number_spec(fact.value)
        return number_spans(text, spec) if spec is not None else []
    return phrase_spans(text, normalize(fact.value))


def _markers(gap: str) -> list[tuple[int, str]]:
    """Labels of other records in `gap`: `Name:` after a boundary (a colon between digits,
    as in 14:20, or before //, as in https://, is not one)."""
    found = []
    for m in re.finditer(r":", gap):
        c = m.start()
        if gap[c + 1 : c + 3] == "//":
            continue
        if c and gap[c - 1].isdigit() and gap[c + 1 : c + 2].isdigit():
            continue
        head = gap[:c]
        cut = max((b.end() for b in _BOUNDARY.finditer(head)), default=-1)
        if cut < 0:
            continue  # no boundary since the label: the label's own colon ("Team plan:")
        name = head[cut:].strip()
        name = re.sub(r"\([^)]*\)", "", name).strip()
        if any(ch.isalpha() for ch in name):
            found.append((c, name[-40:]))
    return found


def _conflict(fact: Fact, gap: str, markers: list[tuple[int, str]]) -> str | None:
    """A number of the same currency and unit that the label meets before any other label:
    the label is already paired with it."""
    if fact.kind != "number":
        return None
    spec = number_spec(fact.value)
    if spec is None:
        return None
    first_marker = markers[0][0] if markers else len(gap)
    for m in NUMBER.finditer(gap):
        if m.start() >= first_marker:
            break
        other = spec_at(gap, m)
        if other is None or other.currency != spec.currency:
            continue
        # For a price without a declared unit the next word ("per", "for", ...) is
        # irrelevant to matching, so it must not hide an earlier price either.
        if other.unit == spec.unit or (spec.currency and not spec.unit):
            return f"{other.currency}{m.group()}" + (f" {spec.unit}" if spec.unit else "")
    return None


def _is_parent(label_block: Block, value_block: Block, between: list[Block]) -> bool:
    """Whether the value's block is content of the label's block: under its heading, or a
    nested list item below its item."""
    if label_block.kind == "heading":
        return True
    if label_block.kind == "item" and value_block.kind == "item":
        return value_block.depth > label_block.depth and all(
            b.kind == "item" and b.depth > label_block.depth for b in between
        )
    return False


@dataclass(frozen=True)
class _Binding:
    bound: bool
    reason: str = ""  # why not, when the label was found


def _bind(
    fact: Fact, blocks: list[Block], block: Block, span: tuple[int, int], label: str
) -> _Binding | None:
    """Whether the value at `span` in `block` is bound to `label`; None if the label is not
    before it in scope."""
    own = [e for s, e in phrase_spans(block.text, label) if e <= span[0]]
    if own:
        gap = block.text[own[-1] : span[0]]
        relation = "same"
        label_block, between = block, []
    else:
        if block.kind == "row":
            return None
        found = None
        for index in range(block.index - 1, -1, -1):
            prev = blocks[index]
            if prev.kind == "row" or prev.section != block.section:
                return None
            ends = [e for _, e in phrase_spans(prev.text, label)]
            if ends:
                found = (prev, ends[-1])
                break
            if prev.kind == "heading":
                return None
        if found is None:
            return None
        label_block, end = found
        between = blocks[label_block.index + 1 : block.index]
        gap = "\n".join([label_block.text[end:], *[b.text for b in between], block.text[: span[0]]])
        relation = "parent" if _is_parent(label_block, block, between) else "sequence"
        if label_block.kind == "item":
            later = [*between, block]
            if any(b.kind == "item" and b.depth <= label_block.depth for b in later):
                return _Binding(False, "a later list item of the same level")
    markers = [] if relation == "parent" else _markers(gap)
    conflict = _conflict(fact, gap, _markers(gap))
    if conflict:
        return _Binding(False, f"label {fact.label!r} is followed by {conflict!r} first")
    if markers:
        return _Binding(False, f"label {markers[-1][1]!r}")
    return _Binding(True)


def _nearest_declared(
    blocks: list[Block], block: Block, span: tuple[int, int], facts: FactSet, want: str
) -> str | None:
    """Diagnostic only: the nearest other declared label before the value, in scope."""
    names = facts.label_names
    others = [label for label in facts.labels if label != want]

    def last_in(text: str, limit: int) -> tuple[int, str] | None:
        hits = [(s, lab) for lab in others for s, e in phrase_spans(text, lab) if e <= limit]
        return max(hits) if hits else None

    hit = last_in(block.text, span[0])
    if hit:
        return names[hit[1]]
    if block.kind == "row":
        return None
    for index in range(block.index - 1, -1, -1):
        prev = blocks[index]
        if prev.kind == "row" or prev.section != block.section:
            return None
        hit = last_in(prev.text, len(prev.text))
        if hit:
            return names[hit[1]]
        if prev.kind == "heading":
            return None
    return None


def _match_label(fact: Fact, facts: FactSet, blocks: list[Block]) -> Outcome:
    assert fact.label is not None
    want = normalize(fact.label)
    misbound: Outcome | None = None
    for block in blocks:
        for span in _value_spans(fact, block.text):
            binding = _bind(fact, blocks, block, span, want)
            if binding is not None and binding.bound:
                return Outcome(fact.id, SURVIVED, evidence=_evidence(block, span))
            if binding is not None:
                where = binding.reason
            else:
                other = _nearest_declared(blocks, block, span, facts, want)
                marker = _markers("\n" + block.text[: span[0]])
                where = (
                    f"label {other!r}"
                    if other
                    else f"label {marker[-1][1]!r}"
                    if marker
                    else "no label"
                )
            if misbound is None or (misbound.bound_to == "no label" and where != "no label"):
                misbound = Outcome(fact.id, MISBOUND, where, _evidence(block, span))
    return misbound or Outcome(fact.id, MISSING)


# --- table_cell -------------------------------------------------------------------------


def _cell_has(fact: Fact, cell: str) -> bool:
    spec = number_spec(fact.value)
    if spec is not None and not any(ch.isalpha() for ch in fact.value):
        return bool(number_spans(cell, spec))
    return bool(phrase_spans(cell, normalize(fact.value)))


# Reference markers such as "China^[d]" or "Requests1, 2, 3, 4". A bare digit
# is ambiguous: Team2 can be a different plan from Team.
_KEY_NOTES = re.compile(r"(?:\s*\^?\[(?:\d+|[a-z])\])+$|(?<=[^\W\d_])\s*\d+(?:,\s*\d+)+$")


def _key_matches(key: str, cell: str) -> bool:
    """Whole keys only: 'GitHub Free for organizations' is not 'GitHub Free'."""
    return cell == key or _KEY_NOTES.sub("", cell) == key


def _key_column(fact: Fact, header: list[str]) -> int:
    """The column that holds row keys: the one named `row_column`, else the first."""
    if fact.row_column:
        name = normalize(fact.row_column)
        for j, cell in enumerate(header):
            if _key_matches(name, cell):
                return j
        return -1
    return 0


def _match_table_cell(fact: Fact, blocks: list[Block]) -> Outcome:
    assert fact.row is not None and fact.column is not None
    row_key, col_key = normalize(fact.row), normalize(fact.column)
    rows = [b for b in blocks if b.kind == "row"]
    elsewhere: Outcome | None = None
    for block in rows:
        if block.is_header_row:
            continue
        header = block.header or next((r.cells for r in rows if r.table == block.table), [])
        key_col = _key_column(fact, header)
        key = block.cells[key_col] if 0 <= key_col < len(block.cells) else ""
        for j, cell in enumerate(block.cells):
            if j == key_col or not _cell_has(fact, cell):
                continue
            column = header[j] if j < len(header) else ""
            if _key_matches(row_key, key) and _key_matches(col_key, column):
                return Outcome(fact.id, SURVIVED, evidence=_evidence(block))
            if elsewhere is None:
                elsewhere = Outcome(
                    fact.id, MISBOUND, f"row {key!r}, column {column!r}", _evidence(block)
                )
    if elsewhere:
        return elsewhere
    stray: Outcome | None = None
    for block in blocks:
        if block.kind == "row":
            continue
        spans = _value_spans(fact, block.text)
        if not spans:
            continue
        if phrase_spans(block.text, row_key):
            keys = "row and column keys" if phrase_spans(block.text, col_key) else "row key"
            where = f"outside any table, with its {keys}"
            return Outcome(fact.id, LINEARISED, where, _evidence(block, spans[0]))
        if stray is None:
            # The value without its row key is not evidence that the cell survived.
            stray = Outcome(
                fact.id,
                MISSING,
                "the value occurs only outside any table, without its row key",
                _evidence(block, spans[0]),
            )
    return stray or Outcome(fact.id, MISSING)


# --- title_link -------------------------------------------------------------------------


def _match_title_link(
    fact: Fact, facts: FactSet, blocks: list[Block], links: list[Link], base: str
) -> Outcome:
    assert fact.link is not None
    title = normalize(fact.value)
    target = normalize_url(fact.link, facts.url)
    if target is None:
        return Outcome(fact.id, ERROR, f"the declared link {fact.link!r} is not a valid URL")
    with_fragment = bool(urlsplit(target).fragment)
    linked_elsewhere: str | None = None
    invalid = 0
    for link in links:
        resolved = normalize_url(link.url, base, keep_fragment=with_fragment)
        if resolved is None:
            invalid += 1
            continue
        same_target = resolved == target
        if phrase_spans(link.text, title):
            if same_target:
                block = next((b for b in blocks if link in b.links), None)
                return Outcome(fact.id, SURVIVED, evidence=_evidence(block) if block else "")
            linked_elsewhere = linked_elsewhere or f"link to {link.url}"
        elif same_target and linked_elsewhere is None:
            linked_elsewhere = f"link on {link.text!r}" if link.text else "link on an image"
    title_block = next((b for b in blocks if phrase_spans(b.text, title)), None)
    if title_block is None:
        return Outcome(fact.id, MISSING)
    where = linked_elsewhere or "no link"
    if invalid:
        where += f" ({invalid} malformed link destination(s) skipped)"
    span = phrase_spans(title_block.text, title)[0]
    return Outcome(fact.id, MISBOUND, where, _evidence(title_block, span))


def match_fact(
    fact: Fact,
    facts: FactSet,
    blocks: list[Block],
    links: list[Link],
    base: str | None = None,
) -> Outcome:
    if fact.kind == "table_cell":
        return _match_table_cell(fact, blocks)
    if fact.kind == "title_link":
        return _match_title_link(fact, facts, blocks, links, base or facts.url)
    return _match_label(fact, facts, blocks)


def match(facts: FactSet, markdown: str | None, base: str | None = None) -> list[Outcome]:
    """One outcome per declared fact, in the facts file's order. `base` resolves the
    output's relative links (default: the page URL of the facts file; `check` passes the
    URL the page was finally served from)."""
    if markdown is None:
        return [Outcome(f.id, NOT_APPLICABLE) for f in facts.facts]
    blocks = parse(markdown)
    links = document_links(markdown)
    return [match_fact(fact, facts, blocks, links, base) for fact in facts.facts]
