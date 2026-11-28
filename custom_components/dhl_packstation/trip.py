"""Package allocation and access according to the station's regular schedule."""

from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo

from .api import WEEKDAYS, StationHours
from .const import COMPARTMENTS

STATION_TIMEZONE = ZoneInfo("Europe/Berlin")
DAY_MINUTES = 1440


def allocate(
    sizes: dict[str, int], compartments: dict[str, int | None], allow_larger: bool
) -> tuple[dict[tuple[str, str], int], dict[str, int]]:
    """Assign the largest packages first, using only reported compartments."""
    remaining = {size: compartments.get(size) or 0 for size in COMPARTMENTS}
    assignments: dict[tuple[str, str], int] = {}
    missing: dict[str, int] = {}
    keys = tuple(COMPARTMENTS)
    for index in reversed(range(len(keys))):
        needed_size = keys[index]
        need = sizes.get(needed_size, 0)
        choices = keys[index:] if allow_larger else (needed_size,)
        for size in choices:
            count = min(need, remaining[size])
            if count:
                assignments[needed_size, size] = count
                need -= count
                remaining[size] -= count
        if need:
            missing[needed_size] = need
    return assignments, missing


def compartment_summary(assignments: dict[tuple[str, str], int]) -> str:
    """Format the compartment sizes needed at a matching station."""
    totals: Counter[str] = Counter()
    for (_requested, size), count in assignments.items():
        totals[size] += count
    return " · ".join(
        f"{totals[size]}× {size.upper()}" for size in COMPARTMENTS if totals[size]
    )


def _minutes(time: str) -> int:
    hour, minute = time.split(":")
    return int(hour) * 60 + int(minute)


def scheduled_access(
    hours: StationHours | None, now: datetime
) -> tuple[str, int | None, str | None]:
    """Return the access state and the local weekday/time of its next boundary."""
    if hours is None or hours.kind != "access":
        return "unknown", None, None
    local = now.astimezone(STATION_TIMEZONE)
    day = local.weekday()
    minute = local.hour * 60 + local.minute
    intervals = []
    for offset in range(-1, 8):
        for start, end in hours.weekdays.get(WEEKDAYS[(day + offset) % 7], ()):
            origin = offset * DAY_MINUTES
            first, last = _minutes(start), _minutes(end)
            intervals.append(
                (origin + first, origin + last + (DAY_MINUTES if last < first else 0))
            )
    merged: list[tuple[int, int]] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))

    def boundary(state: str, time: int) -> tuple[str, int, str]:
        offset, minutes = divmod(time, DAY_MINUTES)
        return state, offset, f"{minutes // 60:02d}:{minutes % 60:02d}"

    for start, end in merged:
        if start <= minute < end:
            if end - minute >= 7 * DAY_MINUTES:
                return "always", None, None
            return boundary("open", end)
        if start > minute:
            if WEEKDAYS[day] in hours.weekdays:
                if all(
                    WEEKDAYS[(day + offset) % 7] in hours.weekdays
                    for offset in range(1, start // DAY_MINUTES)
                ):
                    return boundary("closed", start)
                return "closed", None, None
            break
    return "unknown", None, None
