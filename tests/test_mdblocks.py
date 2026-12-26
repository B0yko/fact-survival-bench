from fact_survival.mdblocks import parse


def test_blocks_sections_and_kinds() -> None:
    blocks = parse("# Title\n\nIntro line\nsecond line\n\n## Part\n\n- one\n  more\n- two\n")
    assert [(b.kind, b.text) for b in blocks] == [
        ("heading", "title"),
        ("paragraph", "intro line second line"),
        ("heading", "part"),
        ("item", "- one more"),
        ("item", "- two"),
    ]
    assert blocks[1].section == 0
    assert blocks[3].section == 2


def test_table_rows_carry_their_header() -> None:
    blocks = parse("| Plan | Price |\n| --- | --- |\n| Pro | $29 |\n")
    header, row = blocks
    assert header.is_header_row
    assert row.cells == ["pro", "$29"]
    assert row.header == ["plan", "price"]


def test_link_spanning_blocks_is_one_link() -> None:
    md = (
        "* [### AI Reliability Layer\n\n  Monitoring agents.](/work/ai/)\n"
        "* [### Next](/work/next/)\n"
    )
    blocks = parse(md)
    first_links = {link.url for b in blocks[:2] for link in b.links}
    assert first_links == {"/work/ai/"}
    assert blocks[0].links[0].text == "### ai reliability layer monitoring agents."


def test_image_inside_link_shows_alt_text() -> None:
    (block,) = parse("[![Backups](/img/b.png)](/guides/backups/)")
    assert block.links[0].text == "backups"
    assert block.links[0].url == "/guides/backups/"


def test_link_text_is_kept_apart_from_digits() -> None:
    (block,) = parse("carries 112,000[1](#fn1) vehicles")
    assert "112000 1 vehicles" in block.text


def test_setext_heading() -> None:
    blocks = parse("Title\n=====\n\nBody\n")
    assert [b.kind for b in blocks] == ["heading", "paragraph"]


def test_autolinks_and_tags() -> None:
    (block,) = parse("See <docs/method.md> and <https://x.example/a><br/></div>")
    assert [(link.text, link.url) for link in block.links] == [
        ("docs/method.md", "docs/method.md"),
        ("https://x.example/a", "https://x.example/a"),
    ]
    assert block.text == "see docs/method.md and https://x.example/a"


def test_url_with_parentheses_and_title() -> None:
    md = '[Ceres](https://en.wikipedia.org/wiki/Ceres_(dwarf_planet) "Ceres (dwarf planet)")'
    (block,) = parse(md)
    assert block.links[0].url == "https://en.wikipedia.org/wiki/Ceres_(dwarf_planet)"
    assert block.text == "ceres"


def test_placeholders_are_text_not_tags() -> None:
    (block,) = parse("Set `<storage-class-name>.storageclass.storage.k8s.io/requests` <b>now</b>")
    assert block.text == "set <storage-class-name>.storageclass.storage.k8s.io/requests now"


def test_trafilatura_fences_and_a_stray_fence() -> None:
    md = (
        "  html```\n<a href=x>[Not a link](/code/)</a>\n```\n\n"
        "[Kept](/real/)\n\n```\nstray fence, never closed\n\n| [Cell](/cell/) | x |\n"
    )
    urls = [link.url for b in parse(md) for link in b.links]
    assert urls == ["/real/", "/cell/"]
