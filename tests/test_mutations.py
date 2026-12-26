"""Mutation test over real outputs: change only the sign, the magnitude or the unit of a
declared number everywhere it occurs in a real path output; the fact must stop surviving.

Outputs: the whole-page control (raw-markdownify) of every third-party page and every
authored page's Markdown version, where every declared fact survives unmutated.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from decimal import Decimal
from functools import cache

import pytest

from fact_survival.corpus import Fixture, discover
from fact_survival.facts import Fact
from fact_survival.matcher import SURVIVED, match
from fact_survival.normalize import number_spec
from fact_survival.paths import run_raw_markdownify

_SEPARATOR = "[,'\u00a0\u202f\u2009]?"


def _raw_pattern(value: Decimal) -> re.Pattern[str]:
    """The number as it may be written in raw Markdown: digits with optional thousands
    separators, never inside a longer number."""
    whole, _, decimals = format(abs(value), "f").partition(".")
    groups = []
    while len(whole) > 3:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    groups.insert(0, whole)
    body = _SEPARATOR.join(re.escape(g) for g in groups)
    if decimals:
        body += r"\." + re.escape(decimals)
    return re.compile(rf"(?<![\d.,]){body}(?![\d]|[.,]\d)")


_UNIT_AFTER = r"([ \-\u00a0]?)({unit})(?![^\W\d_])"


def _sign(markdown: str, fact: Fact) -> str:
    spec = number_spec(fact.value)
    assert spec is not None
    return _raw_pattern(spec.value).sub(lambda m: "-" + m.group(), markdown)


def _magnitude(markdown: str, fact: Fact) -> str:
    spec = number_spec(fact.value)
    assert spec is not None
    bigger = format(abs(spec.value) * 10 + 1, "f")
    return _raw_pattern(spec.value).sub(bigger, markdown)


def _unit(markdown: str, fact: Fact) -> str:
    spec = number_spec(fact.value)
    assert spec is not None
    number = _raw_pattern(spec.value).pattern
    if spec.unit:
        unit = re.escape(spec.unit).replace(r"\^", r"\^?")
        pattern = re.compile(number + _UNIT_AFTER.format(unit=unit), re.I)
        # Same number, another unit: "16 KB" -> "16 parsecs".
        return pattern.sub(lambda m: m.group()[: -len(m.group(2))] + "parsecs", markdown)
    # No declared unit: add a magnitude, "29" -> "29k".
    return re.compile(number).sub(lambda m: m.group() + "k", markdown)


MUTATIONS: dict[str, Callable[[str, Fact], str]] = {
    "sign": _sign,
    "magnitude": _magnitude,
    "unit": _unit,
}


@cache
def _cases() -> list[tuple[Fixture, Fact, str]]:
    cases = []
    for fixture in discover():
        if fixture.group == "third_party":
            html = fixture.html.read_text(encoding="utf-8")
            output = run_raw_markdownify(html).markdown or ""
        elif fixture.group == "authored" and fixture.markdown is not None:
            output = fixture.markdown.read_text(encoding="utf-8")
        else:
            continue
        for fact in fixture.facts.facts:
            numeric = fact.kind == "number" or (
                fact.kind == "table_cell"
                and number_spec(fact.value) is not None
                and not any(ch.isalpha() for ch in fact.value)
            )
            if numeric and fact.control != "negative":
                cases.append((fixture, fact, output))
    return cases


def _status(fixture: Fixture, fact: Fact, markdown: str) -> str:
    outcomes = match(fixture.facts, markdown)
    return next(o.status for o in outcomes if o.fact_id == fact.id)


def test_there_are_enough_numeric_facts() -> None:
    assert len(_cases()) >= 40


@pytest.mark.parametrize("mutation", sorted(MUTATIONS))
def test_mutated_numbers_never_survive(mutation: str) -> None:
    survived_anyway = []
    for fixture, fact, output in _cases():
        spec = number_spec(fact.value)
        if mutation == "sign" and spec is not None and spec.value == 0:
            continue  # -0 is 0: no change of quantity to detect
        assert _status(fixture, fact, output) == SURVIVED, (fixture.name, fact.id)
        mutated = MUTATIONS[mutation](output, fact)
        assert mutated != output, (fixture.name, fact.id, mutation)
        if _status(fixture, fact, mutated) == SURVIVED:
            survived_anyway.append(f"{fixture.name}/{fact.id}")
    assert survived_anyway == []


def test_byte_to_bit_mutation_on_negotiated_markdown() -> None:
    """Changing MB to Mb must fail for prose numbers and text inside table cells."""
    byte = re.compile(r"(?<=\d)(\s*[KMGT]i?)B\b")
    tested = set()
    survived = []
    for fixture in discover():
        if fixture.group != "third_party" or not fixture.markdown_served:
            continue
        assert fixture.markdown is not None
        md = fixture.markdown.read_text(encoding="utf-8")
        changed = byte.sub(r"\1b", md)
        before = match(fixture.facts, md)
        after = match(fixture.facts, changed)
        for fact, original, mutated in zip(fixture.facts.facts, before, after, strict=True):
            if not byte.search(fact.value):
                continue
            assert original.status == SURVIVED
            tested.add(fact.kind)
            if mutated.status == SURVIVED:
                survived.append((fixture.name, fact.id))
    assert tested == {"number", "table_cell"}
    assert survived == []
