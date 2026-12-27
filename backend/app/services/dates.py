"""Complete calendar dates only. No clock, locale or two-digit-year defaults."""
import re
from datetime import date, time

import pandas as pd

_MONTHS = {
    key: i for i, name in enumerate(
        "january february march april may june july august september october november december".split(), 1
    ) for key in (name, name[:3])
}
_YEAR_FIRST = re.compile(r"(\d{4})([-/.])(\d{1,2})\2(\d{1,2})")
_YEAR_LAST = re.compile(r"(\d{1,2})([-/.])(\d{1,2})\2(\d{4})")
_CLOCK = re.compile(r"(.+?)[T ](\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:?[0-5]\d)?)")
_NAMED = re.compile(r"(?:(\d{1,2})[ -]([a-z]+)|([a-z]+)[ -](\d{1,2})),?[ -](\d{4})", re.I)


class AmbiguousDateError(ValueError):
    pass


def parse_date(value: object) -> str | None:
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return None
    raw = str(value).strip()
    try:
        if stamp := _CLOCK.fullmatch(raw):
            raw, clock = stamp.groups()
            time.fromisoformat(clock.replace("Z", "+00:00"))
        if parts := _YEAR_FIRST.fullmatch(raw):
            return date(int(parts[1]), int(parts[3]), int(parts[4])).isoformat()
        if parts := _YEAR_LAST.fullmatch(raw):
            first, second = int(parts[1]), int(parts[3])
            if 1 <= first <= 12 and 1 <= second <= 12:
                raise AmbiguousDateError("AMBIGUOUS_DATE")
            month, day = (second, first) if first > 12 else (first, second)
            return date(int(parts[4]), month, day).isoformat()
        if parts := _NAMED.fullmatch(raw):
            month = _MONTHS.get((parts[2] or parts[3]).lower())
            if month:
                return date(int(parts[5]), month, int(parts[1] or parts[4])).isoformat()
        if re.fullmatch(r"\d{8}", raw):
            return date(int(raw[:4]), int(raw[4:6]), int(raw[6:])).isoformat()
    except AmbiguousDateError:
        raise
    except ValueError:
        return None
    return None
