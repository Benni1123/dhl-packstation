"""Test setup, entities, expiry, polling, errors, and unloading together."""

import json
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from aiohttp import ClientSession
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util import dt as dt_util

from custom_components.dhl_packstation.const import API_BASE, DOMAIN

from .conftest import DETAIL_URL, MockConfigEntry, async_fire_time_changed


def entity_id(hass, key, station="1-67141189", domain="sensor"):
    return er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{station}_{key}")


async def setup(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED


async def test_setup_entities(hass, entry, mock_dhl):
    await setup(hass, entry)
    assert len(er.async_get(hass).entities) == 7
    assert mock_dhl.call_count == 1
    total = hass.states.get(entity_id(hass, "free_total"))
    assert total.state == "28"
    assert total.attributes["state_class"] == "measurement"
    assert len(total.attributes["week"]) == 7
    for size, count in {"s": 9, "m": 10, "l": 8, "xl": 1}.items():
        assert hass.states.get(entity_id(hass, f"free_{size}")).state == str(count)
    assert (
        hass.states.get(entity_id(hass, "stale_data", domain="binary_sensor")).state
        == "off"
    )
    assert (
        hass.states.get(entity_id(hass, "source_timestamp")).state
        == "2026-11-12T23:58:00+00:00"
    )
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, "1-67141189"), entry.entry_id
    )
    assert device is not None
    assert device.manufacturer == "DHL"


@pytest.mark.parametrize(
    ("title", "expected_title"),
    [
        ("Packstation 189 · 67141 Neuhofen", "Poststation 189 · 67141 Neuhofen"),
        ("Meine Station", "Meine Station"),
    ],
)
async def test_existing_poststation_keeps_identity_and_custom_title(
    hass, entry, aioclient_mock, station, title, expected_title
):
    hass.config_entries.async_update_entry(entry, title=title)
    station["pfOtherinfos"] = [{"type": "packstation_type", "content": "POSTSTATION"}]
    aioclient_mock.get(DETAIL_URL, json=station)
    await setup(hass, entry)
    assert entry.title == expected_title
    assert entry.unique_id == "1-67141189"
    total = hass.states.get(entity_id(hass, "free_total"))
    assert total.attributes["location_type"] == "POSTSTATION"
    timestamp = hass.states.get(entity_id(hass, "source_timestamp"))
    assert timestamp.attributes["station_controls"] == "display"
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, "1-67141189"), entry.entry_id
    )
    assert device.model == "Poststation"
    assert device.name == "Poststation 189 · 67141"


async def test_deinfach_setup_and_refresh(hass, aioclient_mock):
    """Resolve the reported station and poll the returned DHL identifier."""
    station = json.loads((Path(__file__).parent / "fixtures/deinfach.json").read_text())
    station_id = station["primaryKeyPF"]
    url = f"{API_BASE}/locationByPrimaryKeyPF/{station_id}"
    aioclient_mock.get(
        f"{API_BASE}/nearbySearch?address=27777:606&maxResults=1",
        json={"pfLocations": [station]},
    )
    aioclient_mock.get(url, json=station)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_USER},
        data={"postal_code": "27777", "station_number": "606"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    entry = result["result"]
    assert entry.state is ConfigEntryState.LOADED
    assert entry.unique_id == station_id
    assert entry.data["primary_key"] == station_id
    assert aioclient_mock.call_count == 3
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, station_id), entry.entry_id
    )
    assert device is not None
    assert device.manufacturer == "DeinFach"
    assert device.configuration_url.endswith("?address=27777%3A606")
    assert (
        hass.states.get(entity_id(hass, "source_timestamp", station_id)).attributes[
            "station_controls"
        ]
        == "app_and_display"
    )
    for size, count in {"s": "3", "m": "0", "l": "0", "xl": "0"}.items():
        assert (
            hass.states.get(entity_id(hass, f"free_{size}", station_id)).state == count
        )

    aioclient_mock.clear_requests()
    aioclient_mock.get(url, json={**station, "liveStatus": None})
    await entry.runtime_data.async_refresh()
    assert aioclient_mock.call_count == 1
    assert hass.states.get(entity_id(hass, "free_s", station_id)).state == "unavailable"
    assert (
        hass.states.get(
            entity_id(hass, "stale_data", station_id, "binary_sensor")
        ).state
        == "on"
    )


async def test_weekday_utilization_survives_missing_live_counts(
    hass, entry, mock_dhl, station
):
    await setup(hass, entry)
    total = entity_id(hass, "free_total")
    timestamp = entity_id(hass, "source_timestamp")
    assert "dhl_weekday_utilization" not in hass.states.get(timestamp).attributes

    mock_dhl.clear_requests()
    mock_dhl.get(
        DETAIL_URL,
        json={
            **station,
            "liveStatus": None,
            "pfOtherinfos": [
                {"type": "packstn_utilization_sun", "content": "2"},
                {"type": "packstation_type", "content": "PS-DE"},
            ],
            "pfTimeinfos": [
                {
                    "type": "OPENINGHOUR",
                    "weekday": 2,
                    "timeFrom": "07:00",
                    "timeTo": "21:00",
                }
            ],
        },
    )
    await entry.runtime_data.async_refresh()
    assert mock_dhl.call_count == 1
    assert hass.states.get(total).state == "unavailable"
    assert hass.states.get(timestamp).state == "unknown"
    assert hass.states.get(timestamp).attributes["dhl_weekday_utilization"] == {
        "sun": 2
    }
    assert hass.states.get(timestamp).attributes["station_controls"] == "display"
    assert hass.states.get(timestamp).attributes["station_hours"] == {
        "kind": "opening",
        "weekdays": {"tue": [("07:00", "21:00")]},
    }

    mock_dhl.clear_requests()
    mock_dhl.get(DETAIL_URL, status=503)
    await entry.runtime_data.async_refresh()
    assert "dhl_weekday_utilization" not in hass.states.get(timestamp).attributes


@pytest.mark.parametrize("linked_status", [200, 503])
async def test_poststation_collection_is_optional_and_cached(
    hass, entry, aioclient_mock, station, linked_status
):
    station["poststationID"] = 123
    station["pfOtherinfos"] = [{"type": "packstation_type", "content": "POSTSTATION"}]
    aioclient_mock.get(DETAIL_URL, json=station)
    collection = {"type": "COLLECTION_TIME", "weekday": 1, "timeTo": "09:30"}
    aioclient_mock.get(
        f"{API_BASE}/locationByPrimaryKeyPF/12-123",
        status=linked_status,
        json={
            "primaryKeyPF": "12-123",
            "locationType": "POSTSTATION",
            "pfOtherinfos": [
                {"type": "packstationPrimaryKefPf", "content": station["primaryKeyPF"]}
            ],
            "pfTimeinfos": [
                collection,
                collection,
                {**collection, "timeTo": "18:00"},
                {**collection, "weekday": 2, "timeTo": "invalid"},
                {**collection, "type": "ACCESS_TIME", "timeTo": "24:00"},
            ],
        },
    )
    await setup(hass, entry)
    timestamp = entity_id(hass, "source_timestamp")
    assert hass.states.get(entity_id(hass, "free_total")).state == "28"
    expected = {"mon": ["09:30", "18:00"]} if linked_status == 200 else None
    assert hass.states.get(timestamp).attributes.get("collection_times") == expected

    aioclient_mock.clear_requests()
    aioclient_mock.get(DETAIL_URL, json=station)
    await entry.runtime_data.async_refresh()
    assert aioclient_mock.call_count == 1
    assert hass.states.get(timestamp).attributes.get("collection_times") == expected


async def test_poststation_collection_timeout_keeps_locker_data(
    hass, entry, aioclient_mock, station
):
    """Treat a slow collection endpoint as optional, with a shorter deadline."""
    station["poststationID"] = 148
    station["pfOtherinfos"] = [
        {"type": "packstation_type", "content": "POSTSTATION"},
        {"type": "packstation_model", "content": "PPL01_D"},
    ]
    linked_url = f"{API_BASE}/locationByPrimaryKeyPF/12-148"
    aioclient_mock.get(DETAIL_URL, json=station)
    aioclient_mock.get(linked_url, exc=TimeoutError())

    with patch.object(
        ClientSession, "get", autospec=True, side_effect=ClientSession.get
    ) as get:
        await setup(hass, entry)

    deadlines = {
        call.args[1]: call.kwargs["timeout"].total
        for call in get.call_args_list
        if call.args[1] in (DETAIL_URL, linked_url)
    }
    assert deadlines == {DETAIL_URL: 20, linked_url: 3}
    assert hass.states.get(entity_id(hass, "free_total")).state == "28"
    assert (
        "collection_times"
        not in hass.states.get(entity_id(hass, "source_timestamp")).attributes
    )

    aioclient_mock.clear_requests()
    aioclient_mock.get(DETAIL_URL, json=station)
    await entry.runtime_data.async_refresh()
    assert aioclient_mock.call_count == 1
    assert hass.states.get(entity_id(hass, "free_total")).state == "28"


async def test_german_names_and_unit_translation(hass, entry, mock_dhl):
    hass.config.language = "de"
    await setup(hass, entry)
    state = hass.states.get(entity_id(hass, "free_s"))
    assert state.attributes["unit_of_measurement"] == "compartments"
    assert "Freie Fächer S" in state.name
    translations = await async_get_translations(hass, "de", "entity", {DOMAIN})
    assert (
        translations[
            "component.dhl_packstation.entity.sensor.free_s.unit_of_measurement"
        ]
        == "Fächer"
    )


async def test_expiry_without_http_and_recovery(
    hass, entry, mock_dhl, station, freezer
):
    await setup(hass, entry)
    coordinator = entry.runtime_data
    coordinator._unschedule_refresh()
    now = dt_util.utcnow() + timedelta(minutes=58)
    freezer.move_to(now)
    async_fire_time_changed(hass, now)
    await hass.async_block_till_done()
    assert mock_dhl.call_count == 1
    for size in ("s", "m", "l", "xl"):
        assert hass.states.get(entity_id(hass, f"free_{size}")).state == "unavailable"
    assert (
        hass.states.get(entity_id(hass, "stale_data", domain="binary_sensor")).state
        == "on"
    )
    assert hass.states.get(entity_id(hass, "source_timestamp")).state != "unavailable"
    mock_dhl.clear_requests()
    station["liveStatus"]["sourceTimestamp"] = now.isoformat()
    station["liveStatus"]["freeCompartmentsS"] = 0
    mock_dhl.get(DETAIL_URL, json=station)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(entity_id(hass, "free_s")).state == "0"
    assert (
        hass.states.get(entity_id(hass, "stale_data", domain="binary_sensor")).state
        == "off"
    )


async def test_poll_once_for_all_entities(hass, entry, mock_dhl, freezer):
    await setup(hass, entry)
    now = dt_util.utcnow() + timedelta(minutes=16)
    freezer.move_to(now)
    async_fire_time_changed(hass, now)
    await hass.async_block_till_done()
    assert mock_dhl.call_count == 2


async def test_update_failure_then_recovery(hass, entry, mock_dhl, station):
    await setup(hass, entry)
    mock_dhl.clear_requests()
    mock_dhl.get(DETAIL_URL, status=503)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    for state in hass.states.async_all():
        if state.entity_id.startswith(("sensor.", "binary_sensor.")):
            assert state.state == "unavailable"
    mock_dhl.clear_requests()
    mock_dhl.get(DETAIL_URL, json=station)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(entity_id(hass, "free_s")).state == "9"


@pytest.mark.parametrize(
    "live",
    [None, {}, {"sourceTimestamp": "2026-11-12T20:00:00Z", "freeCompartmentsS": 4}],
)
async def test_no_current_data_is_not_zero(hass, entry, aioclient_mock, station, live):
    station["liveStatus"] = live
    aioclient_mock.get(DETAIL_URL, json=station)
    await setup(hass, entry)
    assert hass.states.get(entity_id(hass, "free_s")).state == "unavailable"
    assert (
        hass.states.get(entity_id(hass, "stale_data", domain="binary_sensor")).state
        == "on"
    )


async def test_one_invalid_size_leaves_other_sizes(
    hass, entry, aioclient_mock, station
):
    station["liveStatus"]["freeCompartmentsS"] = -1
    aioclient_mock.get(DETAIL_URL, json=station)
    await setup(hass, entry)
    assert hass.states.get(entity_id(hass, "free_s")).state == "unavailable"
    assert hass.states.get(entity_id(hass, "free_m")).state == "10"
    assert hass.states.get(entity_id(hass, "free_total")).state == "unavailable"


async def test_setup_failure_retries(hass, entry, aioclient_mock):
    aioclient_mock.get(DETAIL_URL, status=503)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_rate_limit_backoff(hass, entry, mock_dhl):
    await setup(hass, entry)
    mock_dhl.clear_requests()
    mock_dhl.get(DETAIL_URL, status=429, headers={"Retry-After": "3600"})
    await entry.runtime_data.async_refresh()
    assert entry.runtime_data.last_exception.retry_after == 3600
    assert not entry.runtime_data.last_update_success


async def test_unload_cancels_poll_and_expiry(hass, entry, mock_dhl, freezer):
    await setup(hass, entry)
    coordinator = entry.runtime_data
    assert coordinator._cancel_expiry is not None
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert coordinator._cancel_expiry is None
    now = dt_util.utcnow() + timedelta(hours=2)
    freezer.move_to(now)
    async_fire_time_changed(hass, now)
    await hass.async_block_till_done()
    assert mock_dhl.call_count == 1


async def test_options_reload(hass, entry, mock_dhl):
    await setup(hass, entry)
    old = entry.runtime_data
    hass.config_entries.async_update_entry(entry, options={"max_age_minutes": 120})
    await hass.async_block_till_done()
    assert entry.runtime_data is not old
    assert entry.runtime_data.max_age == timedelta(minutes=120)
    assert old._cancel_expiry is None


async def test_multiple_stations_are_independent(hass, entry, mock_dhl, station):
    await setup(hass, entry)
    other = deepcopy(station)
    other.update(primaryKeyPF="1-33104182", zipCode="33104", primaryKeyZipRegion="182")
    other["liveStatus"]["freeCompartmentsS"] = 0
    mock_dhl.get(f"{API_BASE}/locationByPrimaryKeyPF/1-33104182", json=other)
    other_entry = MockConfigEntry(
        domain=DOMAIN,
        title="Other",
        unique_id="1-33104182",
        data={
            "postal_code": "33104",
            "station_number": "182",
            "primary_key": "1-33104182",
        },
    )
    other_entry.add_to_hass(hass)
    await setup(hass, other_entry)
    assert len(er.async_get(hass).entities) == 14
    assert hass.states.get(entity_id(hass, "free_s")).state == "9"
    assert hass.states.get(entity_id(hass, "free_s", station="1-33104182")).state == "0"
