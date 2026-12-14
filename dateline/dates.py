"""Find the dates a question names, in the ways people write them.

    "on November 6, 2023"   "Nov 6"   "6th of November 2023"   "2023-11-06"
    "between Nov 15 and Nov 22"   "November 15-22, 2023"   "in November 2023"   "in December"

Each mention becomes the list of days it covers. A date written without a year takes the
year that puts it inside the archive.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

_MONTHS = "january february march april may june july august september october november december".split()
_MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
    r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
)
_TH = r"(?:st|nd|rd|th)?"
_ATOM = re.compile(
    rf"\b(?:(?P<m1>{_MONTH})\.?\s+(?P<d1>\d{{1,2}}){_TH}(?!\d)"
    rf"(?:\s*(?:-|–|—|to|through)\s*(?P<e1>\d{{1,2}}){_TH}(?!\d))?(?:,?\s+(?P<y1>\d{{4}}))?"
    rf"|(?P<d2>\d{{1,2}}){_TH}\s+(?:of\s+)?(?P<m2>{_MONTH})\b\.?(?:,?\s+(?P<y2>\d{{4}}))?"
    rf"|(?P<y3>\d{{4}})-(?P<m3>\d{{2}})-(?P<d3>\d{{2}})"
    rf"|(?P<m4>{_MONTH})\.?,?\s+(?P<y4>\d{{4}}))\b",
    re.I,
)
_BARE_MONTH = re.compile(rf"\b(?:in|during|throughout|since)\s+(?:early\s+|late\s+|mid-?\s*)?(?P<m>{_MONTH})\b(?!\.?\s*\d)", re.I)
_JOIN = re.compile(r"^\s*(?:and|to|through|until|till|-|–|—)\s*$", re.I)
_OPEN = re.compile(r"\b(?:between|from)\s*$", re.I)
MAX_DAYS = 92


@dataclass(frozen=True)
class DateMention:
    start: int  # character offsets in the question
    end: int
    days: tuple[str, ...]  # ISO days, in order

    @property
    def label(self) -> str:
        return self.days[0] if len(self.days) == 1 else f"{self.days[0]} to {self.days[-1]}"


def _month(text: str) -> int:
    return next(i + 1 for i, name in enumerate(_MONTHS) if name.startswith(text.lower()[:3]))


def _year(month: int, day: int, low: date, high: date) -> int:
    """The year that puts a month and day inside the archive, or the one nearest to it."""

    def distance(year: int) -> int:
        try:
            when = date(year, month, day)
        except ValueError:
            return 10**6
        return 0 if low <= when <= high else min(abs((when - low).days), abs((when - high).days))

    return min(range(low.year - 1, high.year + 2), key=lambda y: (distance(y), -y))


def _span(first: date, last: date) -> tuple[str, ...]:
    if last < first:
        first, last = last, first
    count = min((last - first).days + 1, MAX_DAYS)
    return tuple((first + timedelta(days=k)).isoformat() for k in range(count))


def _safe(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def find_dates(text: str, low: date, high: date) -> list[DateMention]:
    """Every date, range of dates or month the text names, left to right.

    @param text: the question.
    @param low, high: the first and last day of the archive, used when a date has no year.
    """
    found: list[DateMention] = []
    for match in _ATOM.finditer(text):
        g = match.groupdict()
        if g["m1"]:
            month, day = _month(g["m1"]), int(g["d1"])
            year = int(g["y1"]) if g["y1"] else _year(month, day, low, high)
            first = _safe(year, month, day)
            last = _safe(year, month, int(g["e1"])) if g["e1"] else first
        elif g["m2"]:
            month, day = _month(g["m2"]), int(g["d2"])
            first = last = _safe(int(g["y2"]) if g["y2"] else _year(month, day, low, high), month, day)
        elif g["y3"]:
            first = last = _safe(int(g["y3"]), int(g["m3"]), int(g["d3"]))
        else:
            month, year = _month(g["m4"]), int(g["y4"])
            first = _safe(year, month, 1)
            last = (_safe(year + (month == 12), month % 12 + 1, 1) or date.max) - timedelta(days=1) if first else None
        if first and last:
            found.append(DateMention(match.start(), match.end(), _span(first, last)))
    taken = [(m.start, m.end) for m in found]
    for match in _BARE_MONTH.finditer(text):
        if any(a < match.end() and match.start("m") < b for a, b in taken):
            continue
        month = _month(match.group("m"))
        year = _year(month, 15, low, high)
        first = date(year, month, 1)
        last = date(year + (month == 12), month % 12 + 1, 1) - timedelta(days=1)
        found.append(DateMention(match.start("m"), match.end(), _span(first, last)))
    found.sort(key=lambda m: m.start)

    # "between A and B", "from A to B", "A to B": one range, not two dates.
    merged: list[DateMention] = []
    i = 0
    while i < len(found):
        current = found[i]
        if i + 1 < len(found):
            following = found[i + 1]
            joiner = text[current.end : following.start]
            opened = _OPEN.search(text[: current.start]) is not None
            if _JOIN.match(joiner) and (opened or not re.match(r"^\s*and\s*$", joiner, re.I)):
                first, last = date.fromisoformat(current.days[0]), date.fromisoformat(following.days[-1])
                merged.append(DateMention(current.start, following.end, _span(first, last)))
                i += 2
                continue
        merged.append(current)
        i += 1
    return merged
