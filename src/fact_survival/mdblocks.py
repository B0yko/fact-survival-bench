"""Splitting an extractor's Markdown into the blocks the matcher reasons about.

A block is what a reader takes in as one unit:

- a heading line (it also starts a new section);
- one row of a pipe table (with the table's header cells attached);
- one list item, with its indented continuation lines;
- a paragraph: consecutive other non-blank lines.

Links and images are reduced to their visible text (link text, image alt text) for
label and value search, and kept separately as (text, url) pairs for `title_link` facts.
Links are found in the whole document before it is split, so a link whose text spans
several blocks (a card linked as a whole: `[### Title\n\nOne line](/work/x/)`) is one
link, attached to every block it covers. Inline links, autolinks and reference-style links
(`[text][label]`, `[text][]`, `[label]` with a `[label]: url` definition) count; text inside
code spans and fenced code is never a link. Pipe tables are read with or without outer
pipes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .normalize import normalize

_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+\S")
_SETEXT = re.compile(r"^\s{0,3}(=+|-+)\s*$")
_LIST_ITEM = re.compile(r"^(\s*)([-*+]|\d{1,9}[.)])\s+")
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")
# A code fence line: ```, ```python, and trafilatura's form with the language glued before
# the fence (`html````).
_FENCE = re.compile(r"^\s*[\w+.-]*(`{3,}|~{3,})[\w+.-]*\s*$")
_CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`)((?:(?!\n[ \t]*\n).)+?)(?<!`)\1(?!`)", re.S)
# A link reference definition: [label]: url "title". Footnotes ([^1]: ...) are not links.
_REF_DEF = re.compile(
    r"^ {0,3}\[(?!\^)(?P<label>(?:[^\[\]\\]|\\.)+)\]:[ \t]*<?(?P<url>[^\s<>]+)>?"
    r"(?:[ \t]+(?:\"[^\"]*\"|'[^']*'|\([^)]*\)))?[ \t]*$"
)
# A link or image: [text](url "title"), with one level of nested brackets so that an
# image inside a link ([![alt](src)](href)) is one link whose text is the image.
_LINK = re.compile(
    r"(?P<bang>!?)\[(?P<text>(?:[^\[\]\\]|\\.|\[(?:[^\[\]\\]|\\.)*\])*)\]"
    # The URL may hold balanced parentheses (CommonMark): /wiki/Ceres_(dwarf_planet).
    r"\(\s*<?(?P<url>(?:[^()\s<>]|\([^()\s]*\))*)>?(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\)"
)
# An autolink: <https://x.example/a>, or <docs/method.md> as markdownify writes a link whose
# text equals its URL. An HTML tag (<br/>, </div>, <span class="x">) is not one.
_AUTOLINK = re.compile(
    r"<(?P<auto>[a-zA-Z][a-zA-Z0-9+.-]*:[^\s<>]+|[^\s<>/!][^\s<>]*[./][^\s<>]*)>"
)
# Reference-style links: full [text][label], collapsed [text][] and shortcut [label].
_REF = re.compile(
    r"(?P<rbang>!?)\[(?P<rtext>(?:[^\[\]\\]|\\.|\[(?:[^\[\]\\]|\\.)*\])*)\]"
    r"\[(?P<rlabel>(?:[^\[\]\\]|\\.)*)\]"
)
_SHORTCUT = re.compile(r"(?<![\\\]])(?P<sbang>!?)\[(?P<stext>(?:[^\[\]\\]|\\.)+)\](?![\[(:])")
_TAG_LIKE = re.compile(r"/?[a-zA-Z][a-zA-Z0-9-]*\s*/?")
# Inline HTML an extractor left in its Markdown. Only real element names: a literal
# placeholder such as `<storage-class-name>` in docs is text, not a tag.
_HTML_TAG = re.compile(
    r"</?(?:a|abbr|b|bdi|big|br|center|cite|code|data|del|dfn|div|em|font|i|img|ins|kbd|mark"
    r"|p|picture|q|s|samp|small|source|span|strong|sub|sup|svg|time|tt|u|var|wbr)\b[^>]*>",
    re.I,
)


@dataclass
class Link:
    text: str  # normalised visible text, image alt text included
    url: str  # as written in the Markdown


@dataclass
class Block:
    index: int
    kind: str  # heading | row | item | paragraph
    raw: str  # the Markdown as the extractor wrote it, links reduced to their text
    text: str  # normalised visible text
    section: int  # index of the heading block that opens its section (-1: none)
    links: list[Link] = field(default_factory=list)
    visible: str = ""  # visible text before normalisation, for evidence
    depth: int = -1  # list items: the indent of the item marker
    table: int = -1  # table number for rows
    cells: list[str] = field(default_factory=list)  # normalised cells for rows
    header: list[str] = field(default_factory=list)  # normalised header cells of its table
    is_header_row: bool = False


_ANY_LINK = re.compile("|".join(p.pattern for p in (_LINK, _REF, _SHORTCUT, _AUTOLINK)))


def _ref_key(label: str) -> str:
    return " ".join(label.split()).casefold()


def _code_ranges(markdown: str) -> list[tuple[int, int]]:
    """Character ranges of fenced code blocks and inline code spans."""
    ranges: list[tuple[int, int]] = []
    offset, fence = 0, ""
    start = 0
    for line in markdown.split("\n"):
        opened = _FENCE.match(line)
        if fence:
            if opened and opened.group(1)[0] == fence[0] and len(opened.group(1)) >= len(fence):
                ranges.append((start, offset + len(line)))
                fence = ""
        elif opened:
            fence, start = opened.group(1), offset
        offset += len(line) + 1
    # An unclosed fence is not code: extractor output often has one stray fence, and treating
    # it as code to the end of the document would hide every later link.
    for m in _CODE_SPAN.finditer(markdown):
        if not any(s <= m.start() < e for s, e in ranges):
            ranges.append(m.span())
    return ranges


def _definitions(markdown: str) -> tuple[str, dict[str, str]]:
    """`markdown` with link reference definitions blanked (they are not visible), and the
    definitions by normalised label (first one wins, as in CommonMark)."""
    defs: dict[str, str] = {}
    lines = markdown.split("\n")
    fence = ""
    for i, line in enumerate(lines):
        opened = _FENCE.match(line)
        if fence:
            if opened and opened.group(1)[0] == fence[0]:
                fence = ""
            continue
        if opened:
            fence = opened.group(1)
            continue
        found = _REF_DEF.match(line)
        if found:
            defs.setdefault(_ref_key(found.group("label")), found.group("url"))
            lines[i] = ""
    return "\n".join(lines), defs


def _image_alt(m: re.Match[str]) -> str:
    return m.group("text") if m.group("bang") else m.group(0)


def _strip_links(markdown: str) -> tuple[str, list[tuple[int, int, Link]]]:
    """`markdown` with links and images replaced by their visible text, and each link's
    span in the returned text."""
    markdown, defs = _definitions(markdown)
    code = _code_ranges(markdown)
    out: list[str] = []
    spans: list[tuple[int, int, Link]] = []
    length = 0
    last = 0
    for m in _ANY_LINK.finditer(markdown):
        if any(s <= m.start() < e for s, e in code):
            continue  # a code literal, not a link
        # An escaped opening bracket or angle bracket introduces literal text. Pairs
        # of backslashes escape each other.
        start = m.start()
        while start and markdown[start - 1] == "\\":
            start -= 1
        if (m.start() - start) % 2:
            continue
        auto = m.group("auto")
        if auto is not None and _TAG_LIKE.fullmatch(auto):
            continue
        url: str | None
        if auto is not None:
            visible, url = auto, auto
        elif m.group("text") is not None:
            visible = m.group("text") if m.group("bang") else _LINK.sub(_image_alt, m.group("text"))
            url = None if m.group("bang") else m.group("url")
        elif m.group("rtext") is not None:
            key = _ref_key(m.group("rlabel") or m.group("rtext"))
            if key not in defs:
                continue
            visible = (
                m.group("rtext") if m.group("rbang") else _LINK.sub(_image_alt, m.group("rtext"))
            )
            url = None if m.group("rbang") else defs[key]
        else:
            key = _ref_key(m.group("stext"))
            if key not in defs:
                continue
            visible = m.group("stext")
            url = None if m.group("sbang") else defs[key]
        before = markdown[last : m.start()]
        out.append(before)
        length += len(before)
        # Keep a link's text apart from digits right next to it, as a reader of the
        # Markdown sees it ("112,000[1](#fn1)" is not the number 112,0001).
        if visible[:1].isdigit() and before[-1:].isdigit():
            out.append(" ")
            length += 1
        if url is not None:
            spans.append((length, length + len(visible), Link(normalize(visible), url)))
        out.append(visible)
        length += len(visible)
        last = m.end()
        if visible[-1:].isdigit() and markdown[last : last + 1].isdigit():
            out.append(" ")
            length += 1
    out.append(markdown[last:])
    return "".join(out), spans


def document_links(markdown: str) -> list[Link]:
    """Every link in `markdown`, in order, images with empty alt text included."""
    return [link for _, _, link in _strip_links(markdown.replace("\r\n", "\n"))[1]]


def _shown(markdown: str) -> str:
    return " ".join(_HTML_TAG.sub(" ", markdown).split())


def _visible(markdown: str) -> str:
    return normalize(_HTML_TAG.sub(" ", markdown))


def _split_row(line: str) -> list[str]:
    body = line.strip()
    body = body.removeprefix("|")
    if body.endswith("|") and not body.endswith("\\|"):
        body = body[:-1]
    cells = re.split(r"(?<!\\)\|", body)
    return [c.strip() for c in cells]


def _has_pipe(line: str) -> bool:
    return bool(re.search(r"(?<!\\)\|", line))


def _table_start(lines: list[str], i: int) -> bool:
    """A pipe table starts here: a row with outer pipes, or a header row without them
    followed by a delimiter row (`a | b` then `--- | ---`)."""
    line = lines[i]
    if line.lstrip().startswith("|"):
        return True
    return (
        _has_pipe(line)
        and i + 1 < len(lines)
        and _has_pipe(lines[i + 1])
        and bool(_TABLE_SEP.match(lines[i + 1]))
    )


def parse(markdown: str) -> list[Block]:
    """The blocks of `markdown`, in reading order."""
    markdown = markdown.replace("\r\n", "\n").replace("\r", "\n")
    text_all, link_spans = _strip_links(markdown)
    lines = text_all.split("\n")
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line) + 1)
    blocks: list[Block] = []
    section = -1
    table_no = -1

    def add(kind: str, first: int, last: int, raw: str | None = None, **extra: object) -> None:
        """A block of lines first..last (inclusive), or `raw` text standing for them."""
        nonlocal section
        body = raw if raw is not None else "\n".join(lines[first : last + 1])
        start, end = offsets[first], offsets[last + 1] - 1
        links = [
            link
            for s0, e0, link in link_spans
            # A link with no visible text (an image with empty alt) has an empty span.
            if (s0 < end and e0 > start) or (s0 == e0 and start <= s0 <= end)
        ]
        shown = body
        if kind == "heading":
            shown = re.sub(r"^\s*#{1,6}\s+|\s+#+\s*$", "", body)
        text = _visible(shown)
        if not text and not links:
            return
        block = Block(len(blocks), kind, body, text, section, links, _shown(shown), **extra)  # type: ignore[arg-type]
        if kind == "heading":
            section = block.index
            block.section = section
        blocks.append(block)

    i = 0
    para_start = -1

    def flush_paragraph(upto: int) -> None:
        nonlocal para_start
        if para_start >= 0:
            add("paragraph", para_start, upto - 1)
            para_start = -1

    while i < len(lines):
        line = lines[i]
        if not line.strip():
            flush_paragraph(i)
            i += 1
            continue
        if _HEADING.match(line):
            flush_paragraph(i)
            add("heading", i, i)
            i += 1
            continue
        if para_start >= 0 and _SETEXT.match(line) and not _LIST_ITEM.match(line):
            title = " ".join(lines[para_start:i])
            first = para_start
            para_start = -1
            add("heading", first, i, raw="# " + title)
            i += 1
            continue
        if _table_start(lines, i):
            flush_paragraph(i)
            table_no += 1
            first = i
            outer = line.lstrip().startswith("|")
            i += 1
            while i < len(lines) and lines[i].strip():
                nxt = lines[i]
                if not (nxt.lstrip().startswith("|") if outer else _has_pipe(nxt)):
                    break
                i += 1
            # A row followed by a separator row is a header row; a table may hold several
            # (trafilatura writes a caption as the first header, then the real one).
            header: list[str] = []
            r = first
            while r < i:
                if _TABLE_SEP.match(lines[r]):
                    r += 1
                    continue
                cells = [_visible(c) for c in _split_row(lines[r])]
                if r + 1 < i and _TABLE_SEP.match(lines[r + 1]):
                    header = cells
                    add("row", r, r, table=table_no, cells=cells, header=cells, is_header_row=True)
                else:
                    add("row", r, r, table=table_no, cells=cells, header=header)
                r += 1
            continue
        item = _LIST_ITEM.match(line)
        if item:
            flush_paragraph(i)
            indent = len(item.group(1))
            first = i
            i += 1
            while i < len(lines):
                nxt = lines[i]
                if not nxt.strip() or _LIST_ITEM.match(nxt) or _HEADING.match(nxt):
                    break
                if len(nxt) - len(nxt.lstrip()) <= indent and nxt.lstrip().startswith("|"):
                    break
                i += 1
            add("item", first, i - 1, depth=indent)
            continue
        if para_start < 0:
            para_start = i
        i += 1
    flush_paragraph(len(lines))
    return blocks
