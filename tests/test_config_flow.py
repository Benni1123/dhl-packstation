"""Test setup and options through Home Assistant's actual flow manager."""

from unittest.mock import patch

import pytest
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType

from custom_components.dhl_packstation.api import NEARBY_LOCATION_TYPES
from custom_components.dhl_packstation.const import API_BASE, DOMAIN

from .conftest import LOOKUP_URL

INPUT = {"postal_code": "67141", "station_number": "189"}


async def test_user_flow(hass, mock_dhl):
    with patch(
        "custom_components.dhl_packstation.async_setup_entry", return_value=True
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        assert result["type"] is FlowResultType.FORM
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], INPUT
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {**INPUT, "primary_key": "1-67141189"}
    assert result["result"].unique_id == "1-67141189"
    assert "Neuhofen" in result["title"]


async def test_duplicate(hass, entry, mock_dhl):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}, data=INPUT
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize(
    "status,error",
    [(204, "station_not_found"), (500, "cannot_connect"), (429, "cannot_connect")],
)
async def test_error_can_retry(hass, aioclient_mock, station, status, error):
    aioclient_mock.get(LOOKUP_URL, status=status)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}, data=INPUT
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}
    aioclient_mock.clear_requests()
    from .conftest import DETAIL_URL

    aioclient_mock.get(LOOKUP_URL, json={"pfLocations": [station]})
    aioclient_mock.get(DETAIL_URL, json=station)
    with patch(
        "custom_components.dhl_packstation.async_setup_entry", return_value=True
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], INPUT
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_invalid_response(hass, aioclient_mock):
    aioclient_mock.get(LOOKUP_URL, text="<html>no JSON</html>")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}, data=INPUT
    )
    assert result["errors"] == {"base": "invalid_response"}


async def test_bad_input(hass, aioclient_mock):
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={"postal_code": "abc", "station_number": "189"},
    )
    assert result["errors"] == {"base": "invalid_location"}
    assert aioclient_mock.call_count == 0


async def test_options(hass, entry):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"max_age_minutes": 120}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"max_age_minutes": 120}


async def test_nearby_setup(hass, aioclient_mock, station):
    """Choose a station outside the search postal code and verify its own address."""
    aioclient_mock.get(
        f"{API_BASE}/nearbySearch?address=67142&maxResults=20&locationType={NEARBY_LOCATION_TYPES}",
        json={
            "pfLocations": [
                {"locationType": "POSTFILIALE"},
                {"locationType": "DEIN_FACH", "primaryKeyPF": "../wrong"},
                {**station, "zipCode": 67141},
                {**station, "zipCode": "bogus"},
                {**station, "primaryKeyZipRegion": "0189"},
                {**station, "geoPosition": {"distance": 3500}},
            ]
        },
    )
    detail_url = f"{API_BASE}/locationByPrimaryKeyPF/1-67141189"
    aioclient_mock.get(detail_url, json=station)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={"postal_code": "67142", "station_number": ""},
    )
    assert result["step_id"] == "nearby"
    selector = next(iter(result["data_schema"].schema.values()))
    assert selector.config["options"] == [
        {
            "value": "1-67141189",
            "label": "Packstation 189 · Industriestr. 10 67141 Neuhofen · 3.5 km",
        }
    ]
    with patch(
        "custom_components.dhl_packstation.async_setup_entry", return_value=True
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"primary_key": "1-67141189"}
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {**INPUT, "primary_key": "1-67141189"}


@pytest.mark.parametrize("has_new_station", [True, False])
async def test_nearby_excludes_configured_stations(
    hass, entry, aioclient_mock, station, has_new_station
):
    results = [station]
    if has_new_station:
        results.append({**station, "zipCode": "67142", "primaryKeyPF": "1-67142189"})
    aioclient_mock.get(
        f"{API_BASE}/nearbySearch?address=67141&maxResults=20&locationType={NEARBY_LOCATION_TYPES}",
        json={"pfLocations": results},
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={"postal_code": "67141"},
    )
    assert aioclient_mock.call_count == 1
    if has_new_station:
        assert result["step_id"] == "nearby"
        selector = next(iter(result["data_schema"].schema.values()))
        assert [option["value"] for option in selector.config["options"]] == [
            "1-67142189"
        ]
    else:
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "all_nearby_configured"


@pytest.mark.parametrize("station_type", ["all", "POSTSTATION"])
async def test_poststation_discovery_and_exact_lookup_share_entry(
    hass, aioclient_mock, station, station_type
):
    detail = {
        **station,
        "zipCode": "12345",
        "city": "Musterstadt",
        "street": "Beispielstraße",
        "houseNo": "1",
        "primaryKeyZipRegion": "42",
        "primaryKeyPF": "1-1234542",
        "pfOtherinfos": [{"type": "packstation_type", "content": "POSTSTATION"}],
    }
    nearby = {
        **detail,
        "locationType": "POSTSTATION",
        "primaryKeyZipRegion": "",
        "primaryKeyPF": "12-123",
        "pfOtherinfos": [{"type": "packstationPrimaryKefPf", "content": "1-1234542"}],
    }
    search_type = NEARBY_LOCATION_TYPES if station_type == "all" else station_type
    aioclient_mock.get(
        f"{API_BASE}/nearbySearch?address=12345&maxResults=20&locationType={search_type}",
        json={
            "pfLocations": [
                {
                    **nearby,
                    "pfOtherinfos": [
                        {"type": "packstationPrimaryKefPf", "content": "1-5432142"}
                    ],
                },
                nearby,
                {**detail, "pfOtherinfos": []},
                *(
                    [
                        {
                            **detail,
                            "primaryKeyPF": "1-1234543",
                            "primaryKeyZipRegion": "43",
                            "pfOtherinfos": [],
                        }
                    ]
                    if station_type == "POSTSTATION"
                    else []
                ),
            ]
        },
    )
    aioclient_mock.get(
        f"{API_BASE}/nearbySearch?address=12345:42&maxResults=1",
        json={"pfLocations": [detail]},
    )
    aioclient_mock.get(f"{API_BASE}/locationByPrimaryKeyPF/1-1234542", json=detail)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={"postal_code": "12345", "station_type": station_type},
    )
    selector = next(iter(result["data_schema"].schema.values()))
    assert selector.config["options"] == [
        {
            "value": "1-1234542",
            "label": "Poststation 42 · Beispielstraße 1 12345 Musterstadt · With display",
        }
    ]
    with patch(
        "custom_components.dhl_packstation.async_setup_entry", return_value=True
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"primary_key": "1-1234542"}
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Poststation 42 · 12345 Musterstadt"
    assert result["data"] == {
        "postal_code": "12345",
        "station_number": "42",
        "primary_key": "1-1234542",
    }
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={"postal_code": "12345", "station_number": "42"},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize(
    ("payload", "error"),
    [({}, "invalid_response"), ({"pfLocations": []}, "no_nearby_results")],
)
async def test_nearby_errors(hass, aioclient_mock, payload, error):
    aioclient_mock.get(
        f"{API_BASE}/nearbySearch?address=67141&maxResults=20&locationType={NEARBY_LOCATION_TYPES}",
        json=payload,
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={"postal_code": "67141"},
    )
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": error}


@pytest.mark.parametrize(
    ("status", "response", "error"),
    [
        (204, {}, "station_not_found"),
        (200, [], "invalid_response"),
        (503, {}, "cannot_connect"),
    ],
)
async def test_nearby_detail_errors(
    hass, aioclient_mock, station, status, response, error
):
    aioclient_mock.get(
        f"{API_BASE}/nearbySearch?address=67141&maxResults=20&locationType={NEARBY_LOCATION_TYPES}",
        json={"pfLocations": [station]},
    )
    aioclient_mock.get(
        f"{API_BASE}/locationByPrimaryKeyPF/1-67141189", status=status, json=response
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={"postal_code": "67141"},
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"primary_key": "1-67141189"}
    )
    assert result["step_id"] == "nearby"
    assert result["errors"] == {"base": error}


async def test_display_filter_excludes_app_and_unknown(hass, aioclient_mock, station):
    """Offer display and hybrid devices and omit unknown capabilities."""
    hass.config.language = "de"
    candidates = [
        {
            **station,
            "primaryKeyPF": f"1-67141{number}",
            "primaryKeyZipRegion": number,
            "pfOtherinfos": [{"type": "packstation_type", "content": kind}],
        }
        for number, kind in [
            ("181", "LPS"),
            ("182", "PS-INHOUSE"),
            ("183", "PS-FUSION"),
            ("184", "unknown"),
        ]
    ]
    aioclient_mock.get(
        f"{API_BASE}/nearbySearch?address=67141&maxResults=20&locationType={NEARBY_LOCATION_TYPES}",
        json={"pfLocations": candidates},
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={"postal_code": "67141", "display_only": True},
    )
    assert result["step_id"] == "nearby"
    selector = next(iter(result["data_schema"].schema.values()))
    options = selector.config["options"]
    assert [option["value"] for option in options] == ["1-67141182", "1-67141183"]
    assert options[0]["label"].endswith("Mit Display")
    assert options[1]["label"].endswith("Mit Display und App")
