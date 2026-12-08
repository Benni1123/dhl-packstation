"""Read the public DHL website's location service."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from time import monotonic
from typing import Any

from aiohttp import ClientError, ClientSession, ClientTimeout

from .const import API_BASE, COMPARTMENTS


class PackstationError(Exception):
    """DHL could not provide a usable response."""


class StationNotFound(PackstationError):
    """The requested Packstation was not found."""


class InvalidResponse(PackstationError):
    """DHL returned unexpected data."""


class RateLimited(PackstationError):
    """DHL requested a pause."""

    def __init__(self, retry_after: int) -> None:
        """Keep the requested pause, with a conservative minimum."""
        super().__init__("DHL rate limit")
        self.retry_after = max(900, retry_after)


def normalize_location(postal_code: str, station_number: str) -> tuple[str, str]:
    """Validate identifiers before constructing a request."""
    postal_code, station_number = postal_code.strip(), station_number.strip()
    if not re.fullmatch(r"[0-9]{5}", postal_code) or not re.fullmatch(
        r"[0-9]{1,4}", station_number
    ):
        raise ValueError("Invalid postal code or Packstation number")
    if int(station_number) == 0:
        raise ValueError("Packstation number must be positive")
    return postal_code, str(int(station_number))


LOCATION_TYPES = ("PACKSTATION", "DEIN_FACH")
POSTSTATION = "POSTSTATION"
STATION_TYPES = (*LOCATION_TYPES, POSTSTATION)
NEARBY_LOCATION_TYPES = ",".join(STATION_TYPES)
COLLECTION_REQUEST_TIMEOUT = 3
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
UTILIZATION_FIELDS = {f"packstn_utilization_{day}": day for day in WEEKDAYS}
TIME_OF_DAY = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")


def valid_primary_key(value: object) -> bool:
    """Accept only DHL identifier format before constructing a URL."""
    return (
        isinstance(value, str)
        and re.fullmatch(r"[0-9]{1,2}-[0-9]{6,9}", value) is not None
    )


def _coordinates(position: object) -> tuple[float, float] | None:
    if not isinstance(position, dict):
        return None
    lat, lon = position.get("latitude"), position.get("longitude")
    if (
        type(lat) in (int, float)
        and type(lon) in (int, float)
        and -90 <= lat <= 90
        and -180 <= lon <= 180
    ):
        return lat, lon
    return None


def _weekday_utilization(other_info: object) -> dict[str, int]:
    """Read the three DHL utilization levels by weekday."""
    utilization = {}
    if not isinstance(other_info, list):
        return utilization
    for item in other_info:
        if not isinstance(item, dict):
            continue
        field, level = item.get("type"), item.get("content")
        if (
            isinstance(field, str)
            and field in UTILIZATION_FIELDS
            and level in ("1", "2", "3")
        ):
            utilization[UTILIZATION_FIELDS[field]] = int(level)
    return utilization


def _info_fields(other_info: object) -> dict[str, str]:
    if not isinstance(other_info, list):
        return {}
    return {
        field: value
        for item in other_info
        if isinstance(item, dict)
        and isinstance(field := item.get("type"), str)
        and isinstance(value := item.get("content"), str)
    }


def _station_controls(location_type: str, fields: dict[str, str]) -> str | None:
    """Identify operation modes using the DHL location finder's type codes."""
    if location_type == "DEIN_FACH":
        return "app_and_display"
    if location_type == POSTSTATION:
        return "display"
    station_type = fields.get("packstation_type")
    if station_type == "PS-FUSION":
        return "app_and_display"
    if station_type == "LPS" or "LPS" in fields.get("packstation_model", ""):
        return "app"
    if station_type in ("PS-DE", "PS-INHOUSE"):
        return "display"
    return None


@dataclass(frozen=True)
class StationHours:
    """Regular weekly hours in the station's local time."""

    kind: str
    weekdays: dict[str, list[tuple[str, str]]]


def _station_hours(time_info: object) -> StationHours | None:
    """Prefer access times over business hours and keep split time windows."""
    if not isinstance(time_info, list):
        return None
    rows = [item for item in time_info if isinstance(item, dict)]
    kind = (
        "ACCESS_TIME"
        if any(item.get("type") == "ACCESS_TIME" for item in rows)
        else "OPENINGHOUR"
    )
    weekdays: dict[str, set[tuple[str, str]]] = {}
    for item in rows:
        if item.get("type") != kind:
            continue
        day, start, end = item.get("weekday"), item.get("timeFrom"), item.get("timeTo")
        if (
            type(day) is int
            and 1 <= day <= len(WEEKDAYS)
            and isinstance(start, str)
            and TIME_OF_DAY.fullmatch(start)
            and isinstance(end, str)
            and (end == "24:00" or TIME_OF_DAY.fullmatch(end))
            and start != end
        ):
            weekdays.setdefault(WEEKDAYS[day - 1], set()).add((start, end))
    if not weekdays:
        return None
    return StationHours(
        "access" if kind == "ACCESS_TIME" else "opening",
        {day: sorted(windows) for day, windows in weekdays.items()},
    )


def _collection_times(time_info: object) -> dict[str, list[str]]:
    """Read collection deadlines, rather than the start of each DHL time window."""
    if not isinstance(time_info, list):
        return {}
    weekdays: dict[str, set[str]] = {}
    for row in time_info:
        if not isinstance(row, dict) or row.get("type") != "COLLECTION_TIME":
            continue
        day, end = row.get("weekday"), row.get("timeTo")
        if (
            type(day) is int
            and 1 <= day <= len(WEEKDAYS)
            and isinstance(end, str)
            and (end == "24:00" or TIME_OF_DAY.fullmatch(end))
        ):
            weekdays.setdefault(WEEKDAYS[day - 1], set()).add(end)
    return {day: sorted(times) for day, times in weekdays.items()}


@dataclass(frozen=True)
class NearbyStation:
    """Verified identifiers and label for a search result."""

    postal_code: str
    station_number: str
    label: str
    controls: str | None = None


@dataclass(frozen=True)
class PackstationData:
    """One station and its reported availability."""

    primary_key: str
    postal_code: str
    station_number: str
    location_type: str
    city: str
    address: str
    name: str
    compartments: dict[str, int | None]
    source_timestamp: datetime | None
    coordinates: tuple[float, float] | None = None
    weekday_utilization: dict[str, int] | None = None
    station_controls: str | None = None
    station_hours: StationHours | None = None
    collection_times: dict[str, list[str]] | None = None

    @property
    def station_name(self) -> str:
        """Return the numbered station name used in Home Assistant."""
        label = "Poststation" if self.location_type == POSTSTATION else "Packstation"
        return f"{label} {self.station_number}"

    @property
    def title(self) -> str:
        """Return the station name with its postal code and city."""
        return f"{self.station_name} · {self.postal_code} {self.city}"

    @property
    def total(self) -> int | None:
        """Only sum a complete observation without substituting zero."""
        values = [value for value in self.compartments.values() if value is not None]
        return sum(values) if len(values) == len(COMPARTMENTS) else None

    def is_fresh(self, now: datetime, max_age: timedelta) -> bool:
        """Reject missing, old, and implausibly future-dated observations."""
        return self.source_timestamp is not None and (
            -timedelta(minutes=5) <= now - self.source_timestamp < max_age
        )


class PackstationClient:
    """Use Home Assistant's existing HTTP session."""

    def __init__(self, session: ClientSession) -> None:
        """Initialize the client."""
        self._session = session
        self._collection_cache: dict[
            tuple[str, int], tuple[float, dict[str, list[str]]]
        ] = {}

    async def _get(
        self, path: str, *, request_timeout: int = 20, **params: str | int
    ) -> dict[str, Any]:
        """Fetch JSON without following redirects to another service."""
        try:
            async with self._session.get(
                f"{API_BASE}/{path}",
                params=params,
                timeout=ClientTimeout(total=request_timeout),
                allow_redirects=False,
            ) as response:
                if response.status in (204, 404):
                    raise StationNotFound("No location data")
                if response.status == 429:
                    retry_after = response.headers.get("Retry-After", "900")
                    try:
                        seconds = int(retry_after)
                    except ValueError:
                        try:
                            until = parsedate_to_datetime(retry_after)
                            seconds = int((until - datetime.now(UTC)).total_seconds())
                        except (ValueError, TypeError, OverflowError):
                            seconds = 900
                    raise RateLimited(seconds)
                if response.status != 200:
                    raise PackstationError(f"DHL returned HTTP {response.status}")
                try:
                    data = await response.json(content_type=None)
                except (ValueError, UnicodeError) as err:
                    raise InvalidResponse("DHL did not return JSON") from err
        except (ClientError, TimeoutError) as err:
            raise PackstationError("Could not connect to DHL") from err
        if not isinstance(data, dict):
            raise InvalidResponse("DHL did not return an object")
        return data

    async def _async_collection_times(
        self, primary_key: str, poststation_id: object
    ) -> dict[str, list[str]]:
        """Check the linked Poststation independently of locker availability."""
        if type(poststation_id) is not int or not 0 < poststation_id <= 999_999_999:
            return {}
        cache_key = (primary_key, poststation_id)
        expires, cached = self._collection_cache.get(cache_key, (0.0, {}))
        if monotonic() < expires:
            return cached
        key = f"12-{poststation_id}"
        try:
            details = await self._get(
                f"locationByPrimaryKeyPF/{key}",
                request_timeout=COLLECTION_REQUEST_TIMEOUT,
            )
        except RateLimited as err:
            self._collection_cache[cache_key] = (
                monotonic() + err.retry_after,
                {},
            )
            return {}
        except PackstationError:
            self._collection_cache[cache_key] = (monotonic() + 3600, {})
            return {}
        fields = _info_fields(details.get("pfOtherinfos"))
        times = {}
        if (
            details.get("primaryKeyPF") == key
            and details.get("locationType") == POSTSTATION
            and fields.get("packstationPrimaryKefPf") == primary_key
        ):
            times = _collection_times(details.get("pfTimeinfos"))
        self._collection_cache[cache_key] = (monotonic() + 86400, times)
        return times

    async def async_nearby(
        self, postal_code: str, station_type: str | None = None
    ) -> dict[str, NearbyStation]:
        """Find nearby lockers by postal code and optional station type."""
        postal_code, _ = normalize_location(postal_code, "1")
        if station_type is not None and station_type not in STATION_TYPES:
            raise ValueError("Invalid station type")
        result = await self._get(
            "nearbySearch",
            address=postal_code,
            maxResults=20,
            locationType=station_type or NEARBY_LOCATION_TYPES,
        )
        locations = result.get("pfLocations")
        if not isinstance(locations, list):
            raise InvalidResponse("Missing locations list")
        stations = {}
        for location in locations[:20]:
            if not isinstance(location, dict):
                continue
            location_type = location.get("locationType")
            fields = _info_fields(location.get("pfOtherinfos"))
            key = location.get("primaryKeyPF")
            postal = location.get("zipCode")
            number = location.get("primaryKeyZipRegion")
            if location_type == POSTSTATION:
                # The Poststation record has no number. Use the linked Packstation
                # identity so discovery and exact lookup configure the same entry.
                key = fields.get("packstationPrimaryKefPf")
                if not isinstance(postal, str) or not valid_primary_key(key):
                    continue
                prefix = f"1-{postal}"
                if not key.startswith(prefix):
                    continue
                number = key.removeprefix(prefix)
            elif location_type not in LOCATION_TYPES:
                continue
            if (
                not valid_primary_key(key)
                or not isinstance(postal, str)
                or not isinstance(number, str)
            ):
                continue
            try:
                if normalize_location(postal, number) != (postal, number):
                    continue
            except ValueError:
                continue
            if (
                location_type == "PACKSTATION"
                and fields.get("packstation_type") == POSTSTATION
            ):
                location_type = POSTSTATION
            if station_type is not None and location_type != station_type:
                continue
            name = {
                "PACKSTATION": "Packstation",
                "DEIN_FACH": "DeinFach",
                POSTSTATION: "Poststation",
            }[location_type]
            address = " ".join(
                value
                for field in ("street", "houseNo", "zipCode", "city")
                if isinstance(value := location.get(field), str) and value
            )
            position = location.get("geoPosition")
            distance = position.get("distance") if isinstance(position, dict) else None
            suffix = (
                f" · {distance / 1000:.1f} km"
                if type(distance) in (int, float) and 0 <= distance <= 1_000_000
                else ""
            )
            if location_type == POSTSTATION or key not in stations:
                stations[key] = NearbyStation(
                    postal,
                    number,
                    f"{name} {number} · {address}{suffix}",
                    _station_controls(location_type, fields),
                )
        return stations

    async def async_resolve(
        self, postal_code: str, station_number: str
    ) -> PackstationData:
        """Resolve the exact station and load its detailed response."""
        postal_code, station_number = normalize_location(postal_code, station_number)
        result = await self._get(
            "nearbySearch", address=f"{postal_code}:{station_number}", maxResults=1
        )
        locations = result.get("pfLocations")
        if not isinstance(locations, list):
            raise InvalidResponse("Missing locations list")
        if not locations:
            raise StationNotFound("No matching Packstation")
        location = locations[0]
        if not isinstance(location, dict):
            raise InvalidResponse("Invalid location")
        self._check_location(location, postal_code, station_number)
        primary_key = location.get("primaryKeyPF")
        if not valid_primary_key(primary_key):
            raise InvalidResponse("Invalid location identifier")
        return await self.async_get_station(primary_key, postal_code, station_number)

    @staticmethod
    def _check_location(
        data: dict[str, Any], postal_code: str, station_number: str
    ) -> str:
        """Never silently accept a nearby or different kind of location."""
        location_type = data.get("locationType")
        if (
            location_type not in LOCATION_TYPES
            or data.get("zipCode") != postal_code
            or data.get("primaryKeyZipRegion") != station_number
        ):
            raise StationNotFound(
                "The returned location is not the requested Packstation"
            )
        return location_type

    async def async_get_station(
        self, primary_key: str, postal_code: str, station_number: str
    ) -> PackstationData:
        """Read and validate one detail response."""
        if not valid_primary_key(primary_key):
            raise InvalidResponse("Invalid location identifier")
        data = await self._get(f"locationByPrimaryKeyPF/{primary_key}")
        location_type = self._check_location(data, postal_code, station_number)
        if data.get("primaryKeyPF") != primary_key:
            raise InvalidResponse("Location identifier changed")
        other_info = data.get("pfOtherinfos")
        fields = _info_fields(other_info)
        if (
            location_type == "PACKSTATION"
            and fields.get("packstation_type") == POSTSTATION
        ):
            location_type = POSTSTATION
        live = data.get("liveStatus")
        if live is None:
            live = {}
        if not isinstance(live, dict):
            raise InvalidResponse("Invalid live status")
        counts = {}
        for size, field in COMPARTMENTS.items():
            value = live.get(field)
            counts[size] = value if type(value) is int and value >= 0 else None
        timestamp = None
        raw_timestamp = live.get("sourceTimestamp")
        if isinstance(raw_timestamp, str):
            try:
                parsed = datetime.fromisoformat(raw_timestamp)
                timestamp = (
                    parsed.astimezone(UTC) if parsed.tzinfo is not None else None
                )
            except (ValueError, OverflowError):
                pass
        return PackstationData(
            primary_key=primary_key,
            postal_code=postal_code,
            station_number=station_number,
            location_type=location_type,
            city=data.get("city") if isinstance(data.get("city"), str) else "",
            address=" ".join(
                value
                for field in ("street", "houseNo")
                if isinstance(value := data.get(field), str) and value
            ),
            name=data.get("locationName")
            if isinstance(data.get("locationName"), str)
            else "",
            compartments=counts,
            source_timestamp=timestamp,
            coordinates=_coordinates(data.get("geoPosition")),
            weekday_utilization=_weekday_utilization(other_info),
            station_controls=_station_controls(location_type, fields),
            station_hours=_station_hours(data.get("pfTimeinfos")),
            collection_times=(
                await self._async_collection_times(
                    primary_key, data.get("poststationID")
                )
                if location_type == POSTSTATION
                else None
            ),
        )
