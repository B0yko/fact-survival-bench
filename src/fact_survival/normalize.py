"""Text and number normalisation used on both sides of every comparison.

The same function is applied to a declared value and to an extractor's output, so a
rule never favours one side. Every rule is listed here and tested in
`tests/test_normalize.py`:

- Unicode NFKC, then case folding except for data and power symbols after a number.
- Markdown escapes (`\\_`, `\\*`, ...) are undone; the emphasis and code markers
  `*`, `_` and backtick are deleted (from both sides, so `max_conn` and `maxconn` are
  treated alike).
- Curly quotes become straight; no-break, thin and other spaces become a plain space;
  runs of whitespace collapse to one space; a space just inside a bracket is dropped
  (`[ Ar ]` reads as `[Ar]`).
- Numbers: a unicode minus, en dash or figure dash before a digit is a minus sign (the
  space after it is dropped: U+2212 then a space then 29 is -29) unless it joins two numbers
  or words (a range written with an en dash, with or without spaces); comma, apostrophe,
  no-break, narrow no-break and thin space between a digit and exactly three digits are
  thousands separators and are removed. The period is the
  decimal point. A number is compared as a whole token: sign and exponent included
  (`-29` and `29e3` are not 29). A unit written right after a declared number (after a
  space, a hyphen or nothing; compound `kb/s` and `km2` included) must follow it in the
  output too (`16 KB` does not match `16 MB`, `14-month` does not match `14-second`); a
  currency sign right before a declared number must precede it too (`$29` is not `€29`); a
  magnitude word the declaration lacks rules a token out (`29k`, `29 million`).
- Words: a phrase is matched on word boundaries, and a hyphenated word counts as one word.
  A digit right after a letter in a declared value (`km2`, `3d2`) also matches with a space or `^`
  between them, the ways extractors write a superscript.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from urllib.parse import urljoin, urlsplit, urlunsplit

_MD_ESCAPE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|<>~=])")
_THOUSANDS = re.compile(r"(?<=\d)[,'\u00a0\u202f\u2009](?=\d{3}(?!\d))")
_DASHES = "\u2212\u2013\u2012\ufe63\uff0d"
_MINUS = re.compile(rf"[{_DASHES}](\s?)(?=\d)")
# A minus before a currency symbol belongs to the amount. Leave a list marker ("- $29")
# and a range ("$19-$29") alone.
_SIGN_BEFORE_CURRENCY = re.compile(rf"(?<!\w)(?:-|[{_DASHES}]\s?)([^\w\s])\s?(?=\d)")
_SPACES = re.compile(r"[\s\u00a0\u2000-\u200b\u202f\u205f\u3000]+")
_QUOTES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"'})
_MARKERS = str.maketrans("", "", "*_`")
_BRACKET_SPACE = re.compile(r"([(\[]) | ([)\]])")
# Preserve byte/bit and power symbols after a digit, including rates such as GB/s.
# Folding the rest of the text still permits a case change in the label.
_CASED_SYMBOL = re.compile(
    r"(?<=\d)([ -]?(?:(?:[KMGTPEZY]i|[kKmMGTPEZY])?[bB](?:ps)?|[mMkKG]?W))(?!\w)"
)

# A number token in normalised text: optional sign, digits, optional decimals, optional
# exponent ("29e3" is 29000, never 29). It must not be glued to a preceding letter, digit or
# period ("v2", "1.2.3"), nor followed by more digits; a unit may follow ("5gb", "14-month").
# After thousands separators have been stripped, never take just one side of 29,99.
NUMBER = re.compile(r"(?<![\w.])(?<!\d[,'])-?\d+(?:\.\d+)?(?:e[+-]?\d+)?(?!\d|[.,']\d)")
# The unit written right after a number: a space, a hyphen or nothing, then "%" or a word,
# optionally compound ("kb/s") and with a superscript digit ("km2", "km^2").
_UNIT = re.compile(r"[ -]?(%|[^\W\d_]+(?:/[^\W\d_]+)*(?:\^?\d(?!\d))?)")
# Words that change a number's magnitude rather than name what it counts.
_MAGNITUDES = frozenset({"k", "bn", "mn", "thousand", "million", "billion", "trillion"})
_GLUED_MAGNITUDES = frozenset({"m", "b"})  # "29m" is 29 million; "29 m" may be metres


def _sign_or_dash(m: re.Match[str]) -> str:
    """A unicode minus or dash before a digit: a minus sign, unless it joins two numbers
    or words (a range "10-20" or "10 - 20" written with an en dash, a compound word)."""
    text, at = m.string, m.start()
    before = text[at - 1] if at else ""
    previous = text[:at].rstrip()[-1:]
    if before.isalnum() or before in (")", "%", "]") or previous.isdigit():
        return "-" + m.group(1)
    return "-"


def normalize(text: str) -> str:
    """`text` in the comparison space shared by facts and extractor output."""
    text = _MD_ESCAPE.sub(r"\1", text)
    text = _THOUSANDS.sub("", text)
    text = _SIGN_BEFORE_CURRENCY.sub(
        lambda m: m[1] + "-" if unicodedata.category(m[1]) == "Sc" else m[0], text
    )
    text = _MINUS.sub(_sign_or_dash, text)
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(_QUOTES).translate(_MARKERS)
    text = _SPACES.sub(" ", text)
    text = _BRACKET_SPACE.sub(lambda m: m.group(1) or m.group(2), text)
    parts = _CASED_SYMBOL.split(text.strip())
    return "".join(part if i % 2 else part.casefold() for i, part in enumerate(parts))


def normalize_url(url: str, base: str, keep_fragment: bool = True) -> str | None:
    """`url` resolved against `base` (trailing slash dropped), or None when it is not a
    valid URL (a malformed destination never stops the scoring of other links)."""
    try:
        parts = urlsplit(urljoin(base, url.strip()))
    except ValueError:
        return None
    path = parts.path.rstrip("/") or "/"
    fragment = parts.fragment if keep_fragment else ""
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, parts.query, fragment))


@dataclass(frozen=True)
class NumberSpec:
    """A declared number: its value, the unit written after it and the currency before it."""

    value: Decimal
    unit: str = ""
    currency: str = ""


def _unit_at(text: str, end: int) -> tuple[str, bool]:
    """The unit right after a number token ending at `end`, and whether it is glued."""
    found = _UNIT.match(text, end)
    if found is None:
        return "", False
    return found.group(1).replace("^", ""), found.start(1) == end


def _currency_at(text: str, start: int) -> str:
    """The currency sign right before a number token (one space allowed), or ""."""
    head = text[:start]
    if head.endswith(" "):
        head = head[:-1]
    sign = head[-1:]
    return sign if sign and unicodedata.category(sign) == "Sc" else ""


def spec_at(text: str, token: re.Match[str]) -> NumberSpec | None:
    """The value, unit and currency of a number token found in normalised `text`."""
    try:
        number = Decimal(token.group())
    except InvalidOperation:  # pragma: no cover - the regex admits only valid decimals
        return None
    unit, _ = _unit_at(text, token.end())
    return NumberSpec(number, unit, _currency_at(text, token.start()))


def number_spec(value: str | int | float) -> NumberSpec | None:
    """The number a declared value stands for ("$1,299.00" -> 1299, currency "$"), or None
    unless the value holds exactly one number."""
    text = normalize(str(value))
    found = list(NUMBER.finditer(text))
    if len(found) != 1:
        return None
    token = found[0]
    try:
        number = Decimal(token.group())
    except InvalidOperation:  # pragma: no cover - the regex admits only valid decimals
        return None
    unit, _ = _unit_at(text, token.end())
    return NumberSpec(number, unit, _currency_at(text, token.start()))


def parse_number(value: str | int | float) -> Decimal | None:
    """The number a declared value stands for ("$1,299.00" -> 1299), or None."""
    spec = number_spec(value)
    return spec.value if spec else None


def number_unit(value: str | int | float) -> str:
    """The unit written right after the number in a declared value ("16 KB" -> "KB"), or ""."""
    spec = number_spec(value)
    return spec.unit if spec else ""


def number_spans(text: str, number: Decimal | NumberSpec, unit: str = "") -> list[tuple[int, int]]:
    """Spans of whole number tokens in normalised `text` that state the declared number:
    the same value (sign and exponent included), the declared unit right after it ("16 kb"
    and "16kb" match unit "kb"; "16 mb" and "14-second" do not), the declared currency
    right before it, and no magnitude word the declaration lacks ("29k", "29 million")."""
    spec = number if isinstance(number, NumberSpec) else NumberSpec(number, unit)
    spans = []
    for match in NUMBER.finditer(text):
        try:
            if Decimal(match.group()) != spec.value:
                continue
        except InvalidOperation:  # pragma: no cover
            continue
        found, glued = _unit_at(text, match.end())
        if spec.unit:
            if found != spec.unit:
                continue
        elif found in _MAGNITUDES or (glued and found.casefold() in _GLUED_MAGNITUDES):
            continue
        if spec.currency and _currency_at(text, match.start()) != spec.currency:
            continue
        spans.append(match.span())
    return spans


def phrase_spans(text: str, phrase: str) -> list[tuple[int, int]]:
    """Spans of normalised `phrase` in normalised `text` on word boundaries."""
    if not phrase:
        return []
    # A hyphenated word is one word: "no" is not found in "no-cache". A phrase that starts
    # or ends with a digit is a whole number there: "99.7% up" is not in "-99.7% up" or
    # "199.7% up", "2.35" is not in "2.351".
    left = r"(?<!\w)(?<!\w-)" if phrase[0].isalnum() else ""
    if phrase[0].isdigit():
        left += r"(?<![-.])"
    right = r"(?!\w)(?!-\w)" if phrase[-1].isalnum() else ""
    if phrase[-1].isdigit():
        right += r"(?![.,]\d)"
    # A digit right after a letter (km2, 3d2) is how a superscript reads as plain text;
    # extractors also write it with a space ("km <sup>2</sup>" -> "km 2") or a caret (km^2).
    parts = re.split(r"(?<=[^\W\d_])(?=\d)", phrase)
    body = r"[ ^]?".join(re.escape(p) for p in parts)
    pattern = re.compile(left + body + right)
    return [m.span() for m in pattern.finditer(text)]
