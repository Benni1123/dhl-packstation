"""Persist one package request and compact station history."""

import asyncio
import logging
from collections.abc import Callable
from datetime import datetime, time, timedelta
from urllib.parse import quote

import probatio
from homeassistant.components import websocket_api
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .api import TIME_OF_DAY, PackstationData, valid_primary_key
from .const import COMPARTMENTS, CONF_PRIMARY_KEY, DOMAIN
from .history import record_sample, weekday_totals
from .trip import STATION_TIMEZONE, allocate, compartment_summary, scheduled_access

SIGNAL_ALARM_UPDATED = f"{DOMAIN}_alarm_updated"
_LOGGER = logging.getLogger(__name__)


def _count(value: int) -> int:
    if type(value) is not int or not 0 <= value <= 99:
        raise probatio.Invalid("Enter a whole number from 0 to 99")
    return value


def _station_id(value: str) -> str:
    if not valid_primary_key(value):
        raise probatio.Invalid("Invalid station identifier")
    return value


def _expiry_choice(value: str) -> str:
    """Validate a relative duration, end of day, or German local time."""
    if not isinstance(value, str) or (
        value not in ("", "1h", "4h", "today") and not TIME_OF_DAY.fullmatch(value)
    ):
        raise probatio.Invalid("Use 1h, 4h, today, or HH:MM")
    return value


def _deadline(choice: str, now: datetime) -> datetime | None:
    if not choice:
        return None
    if choice in ("1h", "4h"):
        return now + timedelta(hours=int(choice[0]))
    local_day = now.astimezone(STATION_TIMEZONE).date()
    if choice == "today":
        return dt_util.as_utc(
            datetime.combine(local_day + timedelta(days=1), time(), STATION_TIMEZONE)
        )
    local_end = datetime.combine(
        local_day, time.fromisoformat(choice), STATION_TIMEZONE
    )
    for fold in (0, 1):
        end = dt_util.as_utc(local_end.replace(fold=fold))
        if end > now and end.astimezone(STATION_TIMEZONE) == local_end:
            return end
    raise HomeAssistantError("Choose a remaining time today in Germany")


ALARM_FIELDS = {
    probatio.Required("stations"): [_station_id],
    probatio.Optional("notifier", default="none"): str,
    probatio.Optional("allow_larger", default=False): bool,
    probatio.Optional("require_access", default=False): bool,
    probatio.Optional("expires", default=""): _expiry_choice,
    **{probatio.Optional(size, default=0): _count for size in COMPARTMENTS},
}
NAVIGATION_APPS = ("apple", "google", "osm")


def _template_name(value: str) -> str:
    if not isinstance(value, str):
        raise probatio.Invalid("Enter a template name")
    name = value.strip()
    if not name or len(name) > 48 or not name.isprintable():
        raise probatio.Invalid("Enter a template name with 1 to 48 characters")
    return name


@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{DOMAIN}/alarm_templates",
        probatio.Optional("save"): probatio.Schema(
            {probatio.Required("name"): _template_name, **ALARM_FIELDS}
        ),
        probatio.Optional("delete"): _template_name,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def async_alarm_templates(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Read or edit the authenticated administrator's alarm templates."""
    activity: PackstationActivity = hass.data[DOMAIN]
    templates = await activity.async_edit_templates(
        connection.user.id, msg.get("save"), msg.get("delete")
    )
    connection.send_result(msg["id"], templates)


class PackstationActivity:
    """Track observations and notify when all requested sizes fit one station."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.store = Store(hass, 1, f"{DOMAIN}.activity", private=True)
        self.history: dict[str, dict[str, dict[str, int]]] = {}
        self.alarm: dict = {}
        self.templates: dict[str, dict[str, dict]] = {}
        self._lock = asyncio.Lock()
        self._cancel_deadline: Callable[[], None] | None = None

    async def async_setup(self) -> None:
        """Restore state and expose card and automation actions."""
        data = await self.store.async_load() or {}
        self.history = data.get("history", {})
        self.alarm = data.get("alarm", {})
        self.templates = data.get("templates", {})
        self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self._cancel_expiry)
        if not await self._async_expire_if_due():
            self._schedule_deadline()
        async_register_admin_service(
            self.hass,
            DOMAIN,
            "start_alarm",
            self._async_start,
            schema=probatio.Schema(
                {
                    **ALARM_FIELDS,
                    probatio.Optional("navigation"): [probatio.In(NAVIGATION_APPS)],
                }
            ),
        )
        async_register_admin_service(self.hass, DOMAIN, "stop_alarm", self._async_stop)
        if websocket_api.DOMAIN in self.hass.config.components:
            websocket_api.async_register_command(self.hass, async_alarm_templates)

    @callback
    def _snapshot(self) -> dict:
        return {
            "history": self.history,
            "alarm": self.alarm,
            "templates": self.templates,
        }

    @property
    def alarm_state(self) -> dict:
        """Expose the current search to dashboard cards."""
        return {key: value for key, value in self.alarm.items() if key != "notifier"}

    def week(self, station: str) -> list[dict]:
        """Return the seven typical totals for one station."""
        today = dt_util.utcnow().astimezone(STATION_TIMEZONE).date()
        return weekday_totals(self.history.get(station, {}), today)

    async def async_remove_station(self, station: str) -> None:
        """Drop history when the integration entry is removed."""
        async with self._lock:
            self.history.pop(station, None)
            if (
                self.alarm.get("status") == "waiting"
                and station in self.alarm["stations"]
            ):
                self.alarm["stations"] = [
                    item for item in self.alarm["stations"] if item != station
                ]
                if not self.alarm["stations"]:
                    self.alarm = {}
            await self._async_save_alarm()

    def _request_data(self, data: dict) -> tuple[dict, list]:
        sizes = {size: data[size] for size in COMPARTMENTS}
        stations = list(dict.fromkeys(data["stations"]))
        configured = self.hass.config_entries.async_entries(DOMAIN)
        if not any(sizes.values()) or not stations:
            raise HomeAssistantError("Select at least one station and one package")
        if not set(stations) <= {entry.data[CONF_PRIMARY_KEY] for entry in configured}:
            raise HomeAssistantError("Select configured stations")
        notifier = data["notifier"].strip() or "none"
        if notifier != "none" and (
            not notifier.startswith("mobile_app_")
            or not self.hass.services.has_service("notify", notifier)
        ):
            raise HomeAssistantError("Select a Home Assistant mobile app")
        return {
            "sizes": sizes,
            "stations": stations,
            "notifier": notifier,
            "allow_larger": data["allow_larger"],
            "require_access": data["require_access"],
        }, configured

    async def async_edit_templates(
        self, user_id: str, save: dict | None, delete: str | None
    ) -> list[dict]:
        """Persist a single edit without overwriting concurrent edits."""
        async with self._lock:
            user = dict(self.templates.get(user_id, {}))
            if save is not None and delete is not None:
                raise HomeAssistantError("Choose one template operation")
            if save is not None:
                request, _ = self._request_data(save)
                name = save["name"]
                user[name] = {**request, "name": name, "expires": save["expires"]}
            elif delete is not None:
                user.pop(delete, None)
            else:
                return list(user.values())
            updated = {**self.templates, user_id: user}
            if not user:
                del updated[user_id]
            await self.store.async_save({**self._snapshot(), "templates": updated})
            self.templates = updated
            return list(user.values())

    async def _async_start(self, call: ServiceCall) -> None:
        async with self._lock:
            request, configured = self._request_data(call.data)
            await self._async_expire_if_due()
            if self.alarm.get("status") == "waiting":
                raise HomeAssistantError("Stop the current package alarm first")
            deadline = _deadline(call.data["expires"], dt_util.utcnow())
            self.alarm = {"status": "waiting", **request}
            if "navigation" in call.data:
                self.alarm["navigation"] = list(dict.fromkeys(call.data["navigation"]))
            if deadline:
                self.alarm["expires_at"] = deadline.isoformat()
            await self._async_save_alarm()
            entries = {entry.data[CONF_PRIMARY_KEY]: entry for entry in configured}
            for station_id in request["stations"]:
                coordinator = getattr(entries[station_id], "runtime_data", None)
                if (
                    coordinator is not None
                    and coordinator.last_update_success
                    and coordinator.data is not None
                ):
                    if await self._async_match(coordinator.data, coordinator.max_age):
                        break

    async def _async_stop(self, _call: ServiceCall) -> None:
        async with self._lock:
            self.alarm = {}
            await self._async_save_alarm()

    @property
    def _active_deadline(self) -> datetime | None:
        stamp = self.alarm.get("expires_at")
        if self.alarm.get("status") == "waiting" and isinstance(stamp, str):
            deadline = dt_util.parse_datetime(stamp)
            if deadline is not None and deadline.tzinfo is not None:
                return deadline
        return None

    @callback
    def _cancel_expiry(self, _event: Event | None = None) -> None:
        if self._cancel_deadline is not None:
            self._cancel_deadline()
            self._cancel_deadline = None

    @callback
    def _schedule_deadline(self) -> None:
        self._cancel_expiry()
        if deadline := self._active_deadline:
            self._cancel_deadline = async_track_point_in_utc_time(
                self.hass, self._async_deadline_reached, deadline
            )

    async def _async_deadline_reached(self, _now: datetime) -> None:
        async with self._lock:
            if not await self._async_expire_if_due():
                self._schedule_deadline()

    async def _async_expire_if_due(self) -> bool:
        deadline = self._active_deadline
        if deadline is None or deadline > dt_util.utcnow():
            return False
        self.alarm = {"status": "expired"}
        await self._async_save_alarm()
        return True

    async def _async_save_alarm(self) -> None:
        self._schedule_deadline()
        await self.store.async_save(self._snapshot())
        async_dispatcher_send(self.hass, SIGNAL_ALARM_UPDATED)

    async def async_observe(self, data: PackstationData, max_age: timedelta) -> None:
        """Record a valid complete sample, then check the pending request."""
        now = dt_util.utcnow()
        if not data.is_fresh(now, max_age):
            return
        async with self._lock:
            if data.total is not None:
                local = data.source_timestamp.astimezone(STATION_TIMEZONE)
                record_sample(
                    self.history.setdefault(data.primary_key, {}),
                    local,
                    data.total,
                    now.astimezone(STATION_TIMEZONE).date(),
                )
                self.store.async_delay_save(self._snapshot, 30)
            await self._async_match(data, max_age)

    async def _async_match(self, data: PackstationData, max_age: timedelta) -> bool:
        if await self._async_expire_if_due():
            return False
        now = dt_util.utcnow()
        if (
            self.alarm.get("status") != "waiting"
            or data.primary_key not in self.alarm["stations"]
            or not data.is_fresh(now, max_age)
        ):
            return False
        request = self.alarm
        assignments, missing = allocate(
            request["sizes"], data.compartments, request.get("allow_larger", False)
        )
        access, offset, time = scheduled_access(data.station_hours, now)
        if (
            missing
            or request.get("require_access", False)
            and access not in ("open", "always")
        ):
            return False
        compartments = compartment_summary(assignments)
        self.alarm = {
            **request,
            "status": "matched",
            "match": data.primary_key,
            "compartments": compartments,
        }
        # Persist the claim before delivery so restart cannot dispatch the same alert twice.
        await self._async_save_alarm()
        stamp = data.source_timestamp.astimezone(STATION_TIMEZONE).strftime(
            "%d.%m. %H:%M"
        )
        station = data.title
        german = self.hass.config.language.startswith("de")
        title = "Passende Fächer frei" if german else "Matching compartments available"
        day = (
            now.astimezone(STATION_TIMEZONE).date() + timedelta(days=offset or 0)
        ).strftime("%d.%m.")
        if access == "always":
            access_text = (
                "Zugang laut Plan rund um die Uhr"
                if german
                else "Scheduled access 24/7"
            )
        elif access == "open":
            access_text = (
                f"Zugang laut Plan bis {day} {time}"
                if german
                else f"Scheduled access until {day} {time}"
            )
        elif access == "closed" and time:
            access_text = (
                f"Zugang laut Plan ab {day} {time}"
                if german
                else f"Scheduled access from {day} {time}"
            )
        elif access == "closed":
            access_text = (
                "Laut Wochenplan derzeit kein Zugang"
                if german
                else "Closed according to the weekly schedule"
            )
        else:
            access_text = "Zugangszeit unbekannt" if german else "Access hours unknown"
        message = (
            f"{station}\n{data.address}\n{compartments}\n{access_text}\nDHL: {stamp}"
        )
        payload: dict = {"title": title, "message": message}
        navigation = request.get("navigation", NAVIGATION_APPS)
        if navigation and data.coordinates is not None:
            lat, lon = data.coordinates
            destination = quote(f"{lat},{lon}", safe="")
            providers = {
                "apple": (
                    "Apple Karten" if german else "Apple Maps",
                    f"https://maps.apple.com/directions?destination={destination}",
                ),
                "google": (
                    "Google Maps",
                    f"https://www.google.com/maps/dir/?api=1&destination={destination}",
                ),
                "osm": (
                    "OpenStreetMap",
                    f"https://www.openstreetmap.org/directions?to={destination}#map=18/{lat}/{lon}",
                ),
            }
            routes = [providers[app] for app in navigation]
            if request["notifier"] == "none":
                links = " · ".join(f"[{label}]({url})" for label, url in routes)
                payload["message"] = f"{message}\n\n{links}"
            else:
                payload["data"] = {
                    "actions": [
                        {"action": "URI", "title": label, "uri": url}
                        for label, url in routes
                    ]
                }
        try:
            await self.hass.services.async_call(
                "persistent_notification"
                if request["notifier"] == "none"
                else "notify",
                "create" if request["notifier"] == "none" else request["notifier"],
                payload,
                blocking=True,
            )
        except HomeAssistantError:
            _LOGGER.warning("Could not deliver package alarm for %s", data.primary_key)
            self.alarm = request
            await self._async_save_alarm()
            return False
        return True
