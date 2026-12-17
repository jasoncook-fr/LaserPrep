#!/usr/bin/env python3
"""Read-only Nextcloud Calendar access for LaserPrep.

This module reads events from a calendar using CalDAV. It does not create,
update, or delete events or appointment configurations.

The availability helper is advisory: Nextcloud remains authoritative when
a student actually books a slot.
"""

from __future__ import annotations

import base64
import json
import ssl
import xml.etree.ElementTree as ET

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Optional
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


CONFIG_FILE = Path.home() / ".config" / "laserprep" / "email.env"
CERTIFICATE_FILE = (
    Path.home()
    / ".config"
    / "laserprep"
    / "certs"
    / "HARICA-GEANT-TLS-E1.pem"
)

DEFAULT_CALENDAR = "LaserPrep-TEST"
DEFAULT_TIMEZONE = "Europe/Paris"

DAV_NS = "DAV:"
CALDAV_NS = "urn:ietf:params:xml:ns:caldav"
NS = {"d": DAV_NS, "c": CALDAV_NS}


@dataclass(frozen=True)
class ICalProperty:
    """One parsed iCalendar property."""

    name: str
    params: dict[str, str]
    value: str


@dataclass(frozen=True)
class AppointmentConfiguration:
    """A Nextcloud appointment configuration available to LaserPrep.

    The booking token is retained for later link construction but excluded
    from the default representation to avoid accidental disclosure.
    """

    config_id: int
    name: str
    length_seconds: int
    increment_seconds: int
    target_calendar_uri: str
    visibility: str
    token: str = field(repr=False)

    @property
    def duration_minutes(self) -> float:
        return self.length_seconds / 60

    def get_booking_url(self, base_url: str) -> str:
        """Build the public booking-page URL for this configuration.

        Nextcloud Calendar 6.7.1 registers the public booking route as
        /apps/calendar/appointment/{token}. The token is URL-encoded and
        never included in the configuration's repr.
        """
        token = quote(self.token, safe="")
        return f"{base_url.rstrip('/')}/apps/calendar/appointment/{token}"


@dataclass
class ReservationEvent:
    """A VEVENT retrieved from the configured Nextcloud calendar."""

    uid: str
    summary: str
    start: datetime
    end: datetime
    status: str = "CONFIRMED"
    location: str = ""
    organizer: str = ""
    attendees: list[str] = field(default_factory=list)
    appointment_token: Optional[str] = None

    @property
    def is_appointment(self) -> bool:
        return self.appointment_token is not None

    @property
    def is_cancelled(self) -> bool:
        return self.status.upper() == "CANCELLED"

    @property
    def duration(self) -> timedelta:
        return self.end - self.start

    @property
    def duration_minutes(self) -> float:
        return self.duration.total_seconds() / 60

    def overlaps(self, start: datetime, end: datetime) -> bool:
        """Return whether this event intersects [start, end)."""
        values = (self.start, self.end, start, end)
        if any(value.tzinfo is None or value.utcoffset() is None for value in values):
            raise ValueError("Event and query datetimes must be timezone-aware")
        if end <= start:
            raise ValueError("Query end must be later than query start")
        return self.start < end and self.end > start


def _unfold_lines(ical_data: str) -> list[str]:
    """Unfold RFC 5545 continuation lines."""
    lines = ical_data.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    unfolded: list[str] = []
    for line in lines:
        if line.startswith((" ", "\t")) and unfolded:
            unfolded[-1] += line[1:]
        else:
            unfolded.append(line)
    return unfolded


def _split_property_line(line: str) -> tuple[str, str]:
    """Split at the first colon not enclosed in a quoted parameter."""
    quoted = False
    escaped = False
    for index, char in enumerate(line):
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if char == '"':
            quoted = not quoted
        elif char == ":" and not quoted:
            return line[:index], line[index + 1 :]
    raise ValueError(f"Invalid iCalendar property line: {line!r}")


def parse_ical_property(line: str) -> Optional[ICalProperty]:
    """Parse a property name, parameters, and value."""
    if not line or line.startswith((" ", "\t")):
        return None

    try:
        left, value = _split_property_line(line)
    except ValueError:
        return None

    parts = left.split(";")
    name = parts[0].upper()
    params: dict[str, str] = {}

    for part in parts[1:]:
        if "=" in part:
            key, parameter_value = part.split("=", 1)
            params[key.upper()] = parameter_value.strip('"')

    return ICalProperty(name=name, params=params, value=value)


def _unescape_text(value: str) -> str:
    """Decode RFC 5545 TEXT escapes."""
    return (
        value.replace("\\n", "\n")
        .replace("\\N", "\n")
        .replace("\\,", ",")
        .replace("\\;", ";")
        .replace("\\\\", "\\")
    )


def parse_ical_datetime(
    prop: ICalProperty,
    default_timezone: str = DEFAULT_TIMEZONE,
) -> datetime:
    """Parse DATE-TIME or DATE values into timezone-aware datetimes."""
    value = prop.value.strip()

    if prop.params.get("VALUE", "").upper() == "DATE":
        parsed = datetime.strptime(value, "%Y%m%d")
        return parsed.replace(tzinfo=ZoneInfo(default_timezone))

    if value.endswith("Z"):
        raw = value[:-1]
        for fmt in ("%Y%m%dT%H%M%S", "%Y%m%dT%H%M"):
            try:
                return datetime.strptime(raw, fmt).replace(tzinfo=timezone.utc)
            except ValueError:
                continue
        raise ValueError(f"Unsupported UTC DATE-TIME: {value}")

    tzid = prop.params.get("TZID", default_timezone)
    try:
        tz = ZoneInfo(tzid)
    except ZoneInfoNotFoundError as error:
        raise ValueError(f"Unknown timezone in calendar event: {tzid}") from error

    for fmt in ("%Y%m%dT%H%M%S", "%Y%m%dT%H%M"):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=tz)
        except ValueError:
            continue

    raise ValueError(f"Unsupported DATE-TIME value: {value}")


def _build_event(
    properties: dict[str, list[ICalProperty]],
    default_timezone: str,
) -> ReservationEvent:
    def first(name: str, default: str = "") -> str:
        values = properties.get(name, [])
        return values[0].value if values else default

    def event_datetime(name: str) -> datetime:
        values = properties.get(name, [])
        if not values:
            raise ValueError(f"VEVENT is missing {name}")
        return parse_ical_datetime(values[0], default_timezone)

    uid = first("UID")
    start = event_datetime("DTSTART")
    end = event_datetime("DTEND")

    if end <= start:
        raise ValueError(f"VEVENT {uid or '(no UID)'} has DTEND <= DTSTART")

    organizer_values = properties.get("ORGANIZER", [])
    attendee_values = properties.get("ATTENDEE", [])

    return ReservationEvent(
        uid=uid,
        summary=_unescape_text(first("SUMMARY")),
        start=start,
        end=end,
        status=first("STATUS", "CONFIRMED"),
        location=_unescape_text(first("LOCATION")),
        organizer=organizer_values[0].value if organizer_values else "",
        attendees=[prop.value for prop in attendee_values],
        appointment_token=first("X-NC-APPOINTMENT") or None,
    )


def parse_vevents(
    ical_data: str,
    default_timezone: str = DEFAULT_TIMEZONE,
) -> list[ReservationEvent]:
    """Extract VEVENT components from a VCALENDAR payload."""
    events: list[ReservationEvent] = []
    current: dict[str, list[ICalProperty]] | None = None

    for line in _unfold_lines(ical_data):
        if line.upper() == "BEGIN:VEVENT":
            current = {}
            continue
        if line.upper() == "END:VEVENT":
            if current is not None:
                events.append(_build_event(current, default_timezone))
            current = None
            continue
        if current is None:
            continue

        prop = parse_ical_property(line)
        if prop is not None:
            current.setdefault(prop.name, []).append(prop)

    return events


def load_config(path: Path = CONFIG_FILE) -> dict[str, str]:
    """Load the existing LaserPrep Nextcloud credentials file."""
    if not path.is_file():
        raise FileNotFoundError(f"Configuration file not found: {path}")

    config: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        config[key.strip()] = value.strip().strip('"').strip("'")

    required = ("NEXTCLOUD_URL", "NEXTCLOUD_USERNAME", "NEXTCLOUD_APP_PASSWORD")
    missing = [key for key in required if not config.get(key)]
    if missing:
        raise ValueError("Missing configuration values: " + ", ".join(missing))
    return config


class NextcloudReservations:
    """Read-only CalDAV client for one Nextcloud calendar."""

    def __init__(
        self,
        calendar_name: str = DEFAULT_CALENDAR,
        default_timezone: str = DEFAULT_TIMEZONE,
        config_file: Path = CONFIG_FILE,
        certificate_file: Path = CERTIFICATE_FILE,
        timeout: int = 30,
    ) -> None:
        self.calendar_name = calendar_name
        self.default_timezone = default_timezone
        self.timezone = ZoneInfo(default_timezone)
        self.timeout = timeout

        config = load_config(config_file)
        self.base_url = config["NEXTCLOUD_URL"].rstrip("/")
        self.username = config["NEXTCLOUD_USERNAME"]
        self.password = config["NEXTCLOUD_APP_PASSWORD"]

        self.ssl_context = ssl.create_default_context()
        if certificate_file.is_file():
            self.ssl_context.load_verify_locations(cafile=str(certificate_file))

        self._calendars: list[dict[str, str]] | None = None

    def _headers(
        self,
        content_type: str = "application/xml; charset=utf-8",
        depth: str = "1",
    ) -> dict[str, str]:
        credentials = base64.b64encode(
            f"{self.username}:{self.password}".encode("utf-8")
        ).decode("ascii")
        return {
            "Authorization": f"Basic {credentials}",
            "OCS-APIRequest": "true",
            "Accept": "application/xml",
            "Content-Type": content_type,
            "Depth": depth,
        }

    def _request(self, url: str, method: str, body: bytes) -> bytes:
        request = Request(
            url,
            data=body,
            headers=self._headers(),
            method=method,
        )
        try:
            with urlopen(
                request,
                context=self.ssl_context,
                timeout=self.timeout,
            ) as response:
                return response.read()
        except HTTPError as error:
            raise RuntimeError(f"Nextcloud {method} failed: HTTP {error.code}") from None
        except URLError as error:
            raise RuntimeError(f"Could not connect to Nextcloud: {error.reason}") from None

    def discover_calendars(self, refresh: bool = False) -> list[dict[str, str]]:
        """Return calendars exposed under the configured Nextcloud user."""
        if self._calendars is not None and not refresh:
            return list(self._calendars)

        url = (
            f"{self.base_url}/remote.php/dav/calendars/"
            f"{self.username}/"
        )
        body = f"""<?xml version="1.0" encoding="UTF-8"?>
<d:propfind xmlns:d="{DAV_NS}" xmlns:c="{CALDAV_NS}">
  <d:prop><d:displayname/><d:resourcetype/></d:prop>
</d:propfind>
""".encode("utf-8")

        root = ET.fromstring(self._request(url, "PROPFIND", body))
        calendars: list[dict[str, str]] = []

        for response in root.findall("d:response", NS):
            href = response.findtext("d:href", namespaces=NS)
            prop = response.find(".//d:propstat/d:prop", NS)
            if not href or prop is None:
                continue
            resource_type = prop.find("d:resourcetype", NS)
            if (
                resource_type is None
                or resource_type.find("c:calendar", NS) is None
            ):
                continue
            name = prop.findtext("d:displayname", default="", namespaces=NS)
            calendars.append({"name": name, "href": href})

        self._calendars = calendars
        return list(calendars)

    def get_calendar(self, name: str | None = None) -> dict[str, str]:
        """Resolve a calendar by its visible display name."""
        requested = name or self.calendar_name
        matches = [
            calendar for calendar in self.discover_calendars()
            if calendar["name"] == requested
        ]
        if not matches:
            raise LookupError(f"Nextcloud calendar {requested!r} was not found")
        if len(matches) > 1:
            raise RuntimeError(f"More than one calendar is named {requested!r}")
        return matches[0]

    def get_events(
        self,
        start: datetime | None = None,
        end: datetime | None = None,
        appointments_only: bool = False,
        include_cancelled: bool = False,
    ) -> list[ReservationEvent]:
        """Retrieve VEVENTs and optionally filter them by an interval.

        The server query currently retrieves the full calendar. Filtering is
        local, avoiding assumptions about Nextcloud's time-range semantics.
        Recurrence expansion is not yet implemented.
        """
        for label, value in (("start", start), ("end", end)):
            if value is not None and (value.tzinfo is None or value.utcoffset() is None):
                raise ValueError(f"{label} must be timezone-aware")
        if start is not None and end is not None and end <= start:
            raise ValueError("end must be later than start")

        calendar = self.get_calendar()
        url = self.base_url + calendar["href"]

        body = f"""<?xml version="1.0" encoding="UTF-8"?>
<c:calendar-query xmlns:d="{DAV_NS}" xmlns:c="{CALDAV_NS}">
  <d:prop><d:getetag/><c:calendar-data/></d:prop>
  <c:filter>
    <c:comp-filter name="VCALENDAR">
      <c:comp-filter name="VEVENT"/>
    </c:comp-filter>
  </c:filter>
</c:calendar-query>
""".encode("utf-8")

        root = ET.fromstring(self._request(url, "REPORT", body))
        events: list[ReservationEvent] = []

        for response in root.findall("d:response", NS):
            data = response.find(".//c:calendar-data", NS)
            if data is not None and data.text:
                events.extend(parse_vevents(data.text, self.default_timezone))

        if start is not None:
            events = [event for event in events if event.end > start]
        if end is not None:
            events = [event for event in events if event.start < end]
        if appointments_only:
            events = [event for event in events if event.is_appointment]
        if not include_cancelled:
            events = [event for event in events if not event.is_cancelled]

        return sorted(events, key=lambda event: event.start)

    def get_appointment_configurations(
        self,
    ) -> list[AppointmentConfiguration]:
        """Read appointment configurations from the Calendar app.

        This uses Calendar's version-specific JSON endpoint. It is read-only:
        it does not create, update, or delete configurations or bookings.
        Booking tokens are kept in memory for future booking-link generation
        and are excluded from object representations.
        """
        url = f"{self.base_url}/apps/calendar/v1/appointment_configs"
        request = Request(
            url,
            headers={
                **self._headers(content_type="application/json"),
                "Accept": "application/json",
            },
            method="GET",
        )
        try:
            with urlopen(
                request,
                context=self.ssl_context,
                timeout=self.timeout,
            ) as response:
                payload = response.read()
        except HTTPError as error:
            raise RuntimeError(
                f"Nextcloud appointment configuration lookup failed: HTTP {error.code}"
            ) from None
        except URLError as error:
            raise RuntimeError(
                f"Could not connect to Nextcloud: {error.reason}"
            ) from None

        try:
            result = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise RuntimeError(
                "Nextcloud returned an invalid appointment configuration response"
            ) from error

        if not isinstance(result, dict) or result.get("status") != "success":
            raise RuntimeError("Nextcloud did not return a successful configuration response")

        records = result.get("data")
        if not isinstance(records, list):
            raise RuntimeError("Nextcloud configuration response has no data list")

        configurations: list[AppointmentConfiguration] = []
        for record in records:
            if not isinstance(record, dict):
                raise RuntimeError("Nextcloud returned an invalid configuration entry")
            try:
                config = AppointmentConfiguration(
                    config_id=int(record["id"]),
                    name=str(record["name"]),
                    length_seconds=int(record["length"]),
                    increment_seconds=int(record["increment"]),
                    target_calendar_uri=str(record["targetCalendarUri"]),
                    visibility=str(record["visibility"]),
                    token=str(record["token"]),
                )
            except (KeyError, TypeError, ValueError) as error:
                raise RuntimeError(
                    "Nextcloud returned a configuration with missing or invalid fields"
                ) from error

            if (
                config.config_id <= 0
                or not config.name
                or config.length_seconds <= 0
                or config.increment_seconds <= 0
                or not config.target_calendar_uri
                or not config.token
            ):
                raise RuntimeError("Nextcloud returned an incomplete appointment configuration")
            configurations.append(config)

        return sorted(
            configurations,
            key=lambda item: (item.length_seconds, item.name.casefold()),
        )

    def find_available_slots(
        self,
        day: date,
        duration_minutes: int,
        opening_time: time = time(10, 0),
        closing_time: time = time(17, 0),
        increment_minutes: int = 30,
        appointments_only: bool = False,
    ) -> list[datetime]:
        """Return advisory start times that do not overlap existing events.

        All events in the target calendar block availability by default,
        not just appointment-generated events. This is intentional: a
        manually-created calendar event must also prevent a booking.
        """
        if duration_minutes <= 0 or increment_minutes <= 0:
            raise ValueError("Duration and increment must be positive")

        if closing_time <= opening_time:
            raise ValueError("closing_time must be later than opening_time")

        day_start = datetime.combine(day, opening_time, tzinfo=self.timezone)
        day_end = datetime.combine(day, closing_time, tzinfo=self.timezone)
        events = self.get_events(
            start=day_start,
            end=day_end,
            appointments_only=appointments_only,
        )

        duration = timedelta(minutes=duration_minutes)
        increment = timedelta(minutes=increment_minutes)
        available: list[datetime] = []
        candidate = day_start

        while candidate + duration <= day_end:
            candidate_end = candidate + duration
            conflict = any(
                event.overlaps(candidate, candidate_end)
                for event in events
            )
            if not conflict:
                available.append(candidate)
            candidate += increment

        return available
