"""P10 Part B 1 (Oleh, 18 Dec 2026): no message goes out on a US or Canadian holiday.

Tim's chain had Email 2 on Thursday 24 December and Email 3 on Thursday 31 December. A send that lands on one of these days moves to
the next working day; the days count for email AND LinkedIn, for the scheduler AND the dates on the cards (writing.add_working_days).

The days, every year: 24, 25, 26 December; 31 December and 1 January; US Thanksgiving (the fourth Thursday of November) and the
Friday after it; 4 July; Memorial Day (the last Monday of May); Labor Day (the first Monday of September). Canadian leads also skip
Canada Day (1 July). The exact dates only: a holiday on a weekend adds no Friday or Monday off ("observed" days are not used).
Pure: no database, no clock.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

_FIXED = {(12, 24), (12, 25), (12, 26), (12, 31), (1, 1), (7, 4)}
CANADA_DAY = (7, 1)


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    d = date(year, month, 1)
    d += timedelta(days=(weekday - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def _last_weekday(year: int, month: int, weekday: int) -> date:
    d = date(year + (month == 12), month % 12 + 1, 1) - timedelta(days=1)
    return d - timedelta(days=(d.weekday() - weekday) % 7)


def holidays(year: int, canada: bool = False) -> dict[date, str]:
    """{date: name} for one year."""
    out = {date(year, 12, 24): "Christmas Eve", date(year, 12, 25): "Christmas", date(year, 12, 26): "the day after Christmas",
           date(year, 12, 31): "New Year's Eve", date(year, 1, 1): "New Year's Day", date(year, 7, 4): "Independence Day (US)"}
    tg = _nth_weekday(year, 11, 3, 4)
    out[tg] = "Thanksgiving (US)"
    out[tg + timedelta(days=1)] = "the day after Thanksgiving (US)"
    out[_last_weekday(year, 5, 0)] = "Memorial Day (US)"
    out[_nth_weekday(year, 9, 0, 1)] = "Labor Day (US)"
    if canada:
        out[date(year, *CANADA_DAY)] = "Canada Day"
    return out


def holiday(d: date, canada: bool = False) -> str | None:
    """The holiday's name if no message should go out on this day, else None."""
    return holidays(d.year, canada).get(d)


def off(d: date, canada: bool = False) -> bool:
    """A weekend or a holiday: no message goes out."""
    return d.weekday() >= 5 or holiday(d, canada) is not None


_PROVINCES = ("canada", "ontario", "quebec", "québec", "british columbia", "alberta", "manitoba", "saskatchewan", "nova scotia",
              "new brunswick", "newfoundland", "prince edward island", "yukon", "nunavut", "northwest territories",
              "toronto", "vancouver", "montreal", "montréal", "calgary", "ottawa", "edmonton", "winnipeg", "mississauga", "halifax")
_CANADA_RX = re.compile(r"\b(?:" + "|".join(re.escape(p) for p in _PROVINCES) + r")\b", re.I)


def canadian(*places: str | None) -> bool:
    """A lead is Canadian when its location or its company's country names Canada, a province or a big Canadian city."""
    return any(p and _CANADA_RX.search(p) for p in places)


def lead_is_canadian(lead, company=None) -> bool:
    return canadian(getattr(lead, "location", None), getattr(company, "country", None) if company is not None else None)
