"""The facts file: what a page owner declares must reach the model, and its anchor.

    page: pricing-table            # short id
    url: https://notes.example/pricing   # base for relative links
    title: Pricing | Northwind Notes
    facts:
      - id: team-price
        kind: number               # number | label_value | title_link | table_cell
        value: "$29"
        label: Team                # number, label_value: the label it must stay bound to
      - id: team-signup
        kind: title_link
        value: Start with Team     # the title text
        link: /signup?plan=team    # the URL it must stay linked to
      - id: team-seats
        kind: table_cell
        value: "15"
        row: Seats                 # the row's key cell
        column: Team               # the column header
        row_column: Feature        # optional: header of the key column (default: the first)
      - id: plain-fact
        kind: label_value
        label: Annual billing
        value: saves two months
        control: positive          # positive | negative (only in a hidden element)

Optional page keys: `source` (authored | third-party | example), `licence`, `retrieved`,
`attribution`, `notes`. Optional fact key: `note` (why the fact matters, shown in reports).
"""

from __future__ import annotations

import math
from collections.abc import Hashable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from yaml.nodes import MappingNode

from .normalize import normalize, normalize_url, parse_number

KINDS = ("number", "label_value", "title_link", "table_cell")
CONTROLS = ("positive", "negative")


class FactsError(ValueError):
    """A facts file that cannot be used, with the reason."""


@dataclass(frozen=True)
class Fact:
    id: str
    kind: str
    value: str
    label: str | None = None
    link: str | None = None
    row: str | None = None
    column: str | None = None
    row_column: str | None = None  # table_cell: header of the column holding row keys
    control: str | None = None
    note: str | None = None

    @property
    def anchor(self) -> str:
        """The anchor in words, for tables and reports."""
        if self.kind in ("number", "label_value"):
            return f"label {self.label!r}"
        if self.kind == "title_link":
            return f"link {self.link}"
        return f"row {self.row!r}, column {self.column!r}"


@dataclass(frozen=True)
class FactSet:
    page: str
    url: str
    facts: tuple[Fact, ...]
    title: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def labels(self) -> tuple[str, ...]:
        """Every declared label, normalised: the vocabulary a value can be bound to."""
        return tuple(self.label_names)

    @property
    def label_names(self) -> dict[str, str]:
        """Normalised label -> the label as first declared, for reports."""
        seen: dict[str, str] = {}
        for fact in self.facts:
            if fact.label:
                seen.setdefault(normalize(fact.label), fact.label)
        return seen


class _FactsLoader(yaml.SafeLoader):
    """Reject ambiguous declarations instead of silently taking the last value."""

    def construct_mapping(self, node: MappingNode, deep: bool = False) -> dict[Hashable, Any]:
        self.flatten_mapping(node)
        seen = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node)
            if not isinstance(key, str):
                raise yaml.YAMLError(f"line {key_node.start_mark.line + 1}: expected a text key")
            if key in seen:
                raise yaml.YAMLError(f"line {key_node.start_mark.line + 1}: duplicate key {key!r}")
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


def _require(entry: dict[str, Any], key: str, where: str) -> str:
    value = entry.get(key)
    if value is None or str(value).strip() == "":
        raise FactsError(f"{where}: '{key}' is required")
    if isinstance(value, (bool, list, dict, set, bytes)) or (
        isinstance(value, float) and not math.isfinite(value)
    ):
        raise FactsError(f"{where}: '{key}' must be text or a finite number; quote literal text")
    return str(value)


def parse_facts(data: Any, origin: str = "<facts>") -> FactSet:
    if not isinstance(data, dict):
        raise FactsError(f"{origin}: expected a mapping with 'page', 'url' and 'facts'")
    page = _require(data, "page", origin)
    url = _require(data, "url", origin)
    raw_facts = data.get("facts")
    if not isinstance(raw_facts, list) or not raw_facts:
        raise FactsError(f"{origin}: 'facts' must be a non-empty list")
    facts: list[Fact] = []
    ids: set[str] = set()
    for n, entry in enumerate(raw_facts, 1):
        where = f"{origin}: fact {n}"
        if not isinstance(entry, dict):
            raise FactsError(f"{where}: expected a mapping")
        fid = _require(entry, "id", where)
        where = f"{origin}: fact {fid!r}"
        if fid in ids:
            raise FactsError(f"{where}: duplicate id")
        ids.add(fid)
        for key in entry:
            if key not in Fact.__dataclass_fields__:
                raise FactsError(f"{where}: unknown fact field {key!r}")
        for key in ("label", "link", "row", "column", "row_column", "note"):
            if entry.get(key) is not None:
                _require(entry, key, where)
        kind = _require(entry, "kind", where)
        if kind not in KINDS:
            raise FactsError(f"{where}: kind must be one of {', '.join(KINDS)}")
        value = _require(entry, "value", where)
        control = entry.get("control")
        if control is not None and control not in CONTROLS:
            raise FactsError(f"{where}: control must be 'positive' or 'negative'")
        fact = Fact(
            id=fid,
            kind=kind,
            value=value,
            label=str(entry["label"]) if entry.get("label") is not None else None,
            link=str(entry["link"]) if entry.get("link") is not None else None,
            row=str(entry["row"]) if entry.get("row") is not None else None,
            column=str(entry["column"]) if entry.get("column") is not None else None,
            row_column=str(entry["row_column"]) if entry.get("row_column") is not None else None,
            control=control,
            note=str(entry["note"]) if entry.get("note") is not None else None,
        )
        if kind in ("number", "label_value"):
            _require(entry, "label", where)
        if kind == "number" and parse_number(value) is None:
            raise FactsError(f"{where}: value {value!r} is not one number")
        if kind == "title_link":
            link = _require(entry, "link", where)
            if normalize_url(link, url) is None:
                raise FactsError(f"{where}: 'link' cannot be resolved against the page URL")
        if kind == "table_cell":
            _require(entry, "row", where)
            _require(entry, "column", where)
        facts.append(fact)
    meta = {k: v for k, v in data.items() if k not in ("page", "url", "title", "facts")}
    return FactSet(page, url, tuple(facts), str(data.get("title") or ""), meta)


def load_facts(path: Path) -> FactSet:
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=_FactsLoader)
    except OSError as e:
        raise FactsError(f"{path}: {e.strerror}") from e
    except yaml.YAMLError as e:
        raise FactsError(f"{path}: not valid YAML ({e})") from e
    return parse_facts(data, str(path))
