"""Check the package and weekly-access examples shared with the card."""

import json
from datetime import datetime
from pathlib import Path

import pytest

from custom_components.dhl_packstation.api import StationHours
from custom_components.dhl_packstation.trip import allocate, scheduled_access

CASES = json.loads((Path(__file__).parent / "fixtures/trip.json").read_text())


@pytest.mark.parametrize("case", CASES["allocation"])
def test_trips_allocate_compartments(case):
    assignments, missing = allocate(case["demand"], case["counts"], case["larger"])
    assert (not missing) == case["fits"]
    if case["fits"]:
        assert [
            {"count": count, "size": size, "candidate": candidate}
            for (size, candidate), count in assignments.items()
            if size != candidate
        ] == case["substitutions"]


@pytest.mark.parametrize("case", CASES["access"])
def test_station_access(case):
    assert scheduled_access(
        StationHours(**case["hours"]), datetime.fromisoformat(case["at"])
    ) == (case["state"], case.get("offset"), case.get("time"))
