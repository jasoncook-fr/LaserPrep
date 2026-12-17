import unittest
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from nextcloud_reservations import (
    ICalProperty,
    ReservationEvent,
    parse_ical_datetime,
    parse_ical_property,
    parse_vevents,
)


class ICalendarParsingTests(unittest.TestCase):
    def test_parse_nextcloud_appointment_event(self):
        payload = """BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:test-event
DTSTAMP:20261217T131957Z
DTSTART;TZID=Europe/Paris:20261218T100000
DTEND;TZID=Europe/Paris:20261218T103000
STATUS:CONFIRMED
X-NC-APPOINTMENT:test-token
SUMMARY:Atelier Maquette - 100w laser cutting
LOCATION:atelier numerique
ORGANIZER;CN=Atelier Maquette:mailto:ateliermaquette@example.org
ATTENDEE;CN=Student:mailto:student@example.org
END:VEVENT
END:VCALENDAR
"""
        events = parse_vevents(payload)
        self.assertEqual(len(events), 1)
        event = events[0]
        self.assertEqual(event.uid, "test-event")
        self.assertEqual(event.summary, "Atelier Maquette - 100w laser cutting")
        self.assertEqual(event.start.isoformat(), "2026-12-18T10:00:00+01:00")
        self.assertEqual(event.end.isoformat(), "2026-12-18T10:30:00+01:00")
        self.assertTrue(event.is_appointment)
        self.assertFalse(event.is_cancelled)
        self.assertEqual(event.attendees, ["mailto:student@example.org"])

    def test_unfolds_continuation_lines_and_unescapes_text(self):
        payload = """BEGIN:VCALENDAR
BEGIN:VEVENT
UID:folded
DTSTART:20261218T100000Z
DTEND:20261218T103000Z
SUMMARY:First line\\nsecond line\\, continued
 description
END:VEVENT
END:VCALENDAR
"""
        event = parse_vevents(payload)[0]
        self.assertEqual(
            event.summary,
            "First line\nsecond line, continueddescription",
        )

    def test_parses_quoted_parameter_containing_colon(self):
        prop = parse_ical_property('ATTENDEE;CN="Room: Laser":mailto:room@example.org')
        self.assertIsNotNone(prop)
        self.assertEqual(prop.name, "ATTENDEE")
        self.assertEqual(prop.params["CN"], "Room: Laser")
        self.assertEqual(prop.value, "mailto:room@example.org")

    def test_utc_datetime_is_aware(self):
        prop = ICalProperty("DTSTART", {}, "20261218T100000Z")
        parsed = parse_ical_datetime(prop)
        self.assertEqual(parsed.tzinfo, timezone.utc)

    def test_date_value_uses_configured_timezone(self):
        prop = ICalProperty("DTSTART", {"VALUE": "DATE"}, "20261218")
        parsed = parse_ical_datetime(prop)
        self.assertEqual(parsed.tzinfo, ZoneInfo("Europe/Paris"))
        self.assertEqual(parsed.hour, 0)

    def test_cancelled_event_is_preserved_for_caller_filtering(self):
        payload = """BEGIN:VCALENDAR
BEGIN:VEVENT
UID:cancelled
DTSTART:20261218T100000Z
DTEND:20261218T103000Z
STATUS:CANCELLED
END:VEVENT
END:VCALENDAR
"""
        event = parse_vevents(payload)[0]
        self.assertTrue(event.is_cancelled)


class EventOverlapTests(unittest.TestCase):
    def test_adjacent_events_do_not_overlap(self):
        tz = ZoneInfo("Europe/Paris")
        event = ReservationEvent(
            uid="one",
            summary="",
            start=datetime(2026, 12, 18, 10, 0, tzinfo=tz),
            end=datetime(2026, 12, 18, 10, 30, tzinfo=tz),
        )
        self.assertFalse(
            event.overlaps(
                datetime(2026, 12, 18, 10, 30, tzinfo=tz),
                datetime(2026, 12, 18, 11, 0, tzinfo=tz),
            )
        )

    def test_partial_overlap_is_detected(self):
        tz = ZoneInfo("Europe/Paris")
        event = ReservationEvent(
            uid="one",
            summary="",
            start=datetime(2026, 12, 18, 10, 0, tzinfo=tz),
            end=datetime(2026, 12, 18, 10, 30, tzinfo=tz),
        )
        self.assertTrue(
            event.overlaps(
                datetime(2026, 12, 18, 10, 29, tzinfo=tz),
                datetime(2026, 12, 18, 11, 0, tzinfo=tz),
            )
        )


if __name__ == "__main__":
    unittest.main()
