import unittest
from unittest.mock import patch
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

from nextcloud_reservations import (
    AppointmentConfiguration,
    ICalProperty,
    ReservationEvent,
    parse_ical_datetime,
    parse_ical_property,
    parse_vevents,
    NextcloudReservations,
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


class AvailabilityTests(unittest.TestCase):
    """Exercise slot calculation with synthetic events; no network access."""

    def setUp(self):
        self.tz = ZoneInfo("Europe/Paris")
        self.day = datetime(2026, 12, 18).date()

    def make_event(self, uid, start_hour, start_minute, end_hour, end_minute):
        return ReservationEvent(
            uid=uid,
            summary=uid,
            start=datetime(
                2026, 12, 18, start_hour, start_minute, tzinfo=self.tz
            ),
            end=datetime(
                2026, 12, 18, end_hour, end_minute, tzinfo=self.tz
            ),
        )

    def make_client(self, events):
        # Bypass __init__: this test only exercises the pure slot calculation.
        client = NextcloudReservations.__new__(NextcloudReservations)
        client.timezone = self.tz

        def get_events(start=None, end=None, appointments_only=False,
                       include_cancelled=False):
            selected = events
            if start is not None:
                selected = [event for event in selected if event.end > start]
            if end is not None:
                selected = [event for event in selected if event.start < end]
            if appointments_only:
                selected = [event for event in selected if event.is_appointment]
            if not include_cancelled:
                selected = [event for event in selected if not event.is_cancelled]
            return sorted(selected, key=lambda event: event.start)

        client.get_events = get_events
        return client

    def times(self, slots):
        return [slot.strftime("%H:%M") for slot in slots]

    def test_existing_booking_blocks_overlapping_slots_but_allows_adjacent(self):
        client = self.make_client([
            self.make_event("booked", 10, 0, 11, 0),
        ])
        slots = client.find_available_slots(
            self.day, 30, opening_time=time(10, 0),
            closing_time=time(12, 0), increment_minutes=30,
        )
        self.assertEqual(self.times(slots), ["11:00", "11:30"])

    def test_event_ending_at_slot_start_does_not_block_it(self):
        client = self.make_client([
            self.make_event("booked", 10, 0, 10, 30),
        ])
        slots = client.find_available_slots(
            self.day, 30, opening_time=time(10, 30),
            closing_time=time(12, 0), increment_minutes=30,
        )
        self.assertEqual(self.times(slots), ["10:30", "11:00", "11:30"])

    def test_different_durations_produce_different_available_slots(self):
        client = self.make_client([
            self.make_event("booked", 11, 0, 12, 0),
        ])
        short_slots = client.find_available_slots(
            self.day, 30, opening_time=time(10, 0),
            closing_time=time(13, 0), increment_minutes=30,
        )
        long_slots = client.find_available_slots(
            self.day, 60, opening_time=time(10, 0),
            closing_time=time(13, 0), increment_minutes=30,
        )
        self.assertEqual(
            self.times(short_slots),
            ["10:00", "10:30", "12:00", "12:30"],
        )
        self.assertEqual(self.times(long_slots), ["10:00", "12:00"])

    def test_event_outside_requested_day_does_not_block_slots(self):
        yesterday = ReservationEvent(
            uid="yesterday", summary="yesterday",
            start=datetime(2026, 12, 17, 10, 0, tzinfo=self.tz),
            end=datetime(2026, 12, 17, 11, 0, tzinfo=self.tz),
        )
        tomorrow = ReservationEvent(
            uid="tomorrow", summary="tomorrow",
            start=datetime(2026, 12, 19, 10, 0, tzinfo=self.tz),
            end=datetime(2026, 12, 19, 11, 0, tzinfo=self.tz),
        )
        client = self.make_client([yesterday, tomorrow])
        slots = client.find_available_slots(
            self.day, 60, opening_time=time(10, 0),
            closing_time=time(12, 0), increment_minutes=30,
        )
        self.assertEqual(self.times(slots), ["10:00", "10:30", "11:00"])

    def test_slot_must_finish_by_closing_time(self):
        client = self.make_client([])
        slots = client.find_available_slots(
            self.day, 60, opening_time=time(10, 0),
            closing_time=time(11, 30), increment_minutes=30,
        )
        self.assertEqual(self.times(slots), ["10:00", "10:30"])



class AppointmentConfigurationDiscoveryTests(unittest.TestCase):
    def make_client(self):
        client = NextcloudReservations.__new__(NextcloudReservations)
        client.base_url = "https://nextcloud.example"
        client.ssl_context = None
        client.timeout = 5
        client.username = "test-user"
        client.password = "not-a-real-password"
        return client

    def test_discovers_and_sorts_configurations_without_exposing_tokens(self):
        payload = b"""{
            "status": "success",
            "data": [
                {
                    "id": 2,
                    "name": "60 minute session",
                    "length": 3600,
                    "increment": 1800,
                    "targetCalendarUri": "laserprep-test",
                    "visibility": "PRIVATE",
                    "token": "private-token-60"
                },
                {
                    "id": 1,
                    "name": "30 minute session",
                    "length": 1800,
                    "increment": 1800,
                    "targetCalendarUri": "laserprep-test",
                    "visibility": "PRIVATE",
                    "token": "private-token-30"
                }
            ]
        }"""

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return payload

        client = self.make_client()
        with patch("nextcloud_reservations.urlopen", return_value=Response()) as mocked:
            configs = client.get_appointment_configurations()

        self.assertEqual([item.duration_minutes for item in configs], [30, 60])
        self.assertEqual(configs[0].name, "30 minute session")
        self.assertEqual(configs[0].target_calendar_uri, "laserprep-test")
        self.assertEqual(configs[0].token, "private-token-30")
        self.assertNotIn("private-token-30", repr(configs[0]))

        request = mocked.call_args.args[0]
        self.assertEqual(request.method, "GET")
        self.assertEqual(
            request.full_url,
            "https://nextcloud.example/apps/calendar/v1/appointment_configs",
        )
        self.assertEqual(request.get_header("Ocs-apirequest"), "true")


    def test_booking_url_uses_nextcloud_public_appointment_route(self):
        config = AppointmentConfiguration(
            config_id=1,
            name="30 minute session",
            length_seconds=1800,
            increment_seconds=1800,
            target_calendar_uri="laserprep-test",
            visibility="PRIVATE",
            token="private token/with?chars",
        )
        self.assertEqual(
            config.get_booking_url("https://cloud.example/nextcloud/"),
            "https://cloud.example/nextcloud/apps/calendar/appointment/private%20token%2Fwith%3Fchars",
        )

    def test_empty_configuration_list_is_valid(self):
        payload = b'{"status":"success","data":[]}'

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return payload

        client = self.make_client()
        with patch("nextcloud_reservations.urlopen", return_value=Response()):
            self.assertEqual(client.get_appointment_configurations(), [])

    def test_rejects_unsuccessful_or_malformed_response(self):
        payload = b'{"status":"failure","data":[]}'

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return payload

        client = self.make_client()
        with patch("nextcloud_reservations.urlopen", return_value=Response()):
            with self.assertRaises(RuntimeError):
                client.get_appointment_configurations()

    def test_rejects_configuration_missing_booking_token(self):
        payload = b"""{
            "status":"success",
            "data":[{
                "id":1,
                "name":"30 minute session",
                "length":1800,
                "increment":1800,
                "targetCalendarUri":"laserprep-test",
                "visibility":"PRIVATE"
            }]
        }"""

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return payload

        client = self.make_client()
        with patch("nextcloud_reservations.urlopen", return_value=Response()):
            with self.assertRaises(RuntimeError):
                client.get_appointment_configurations()


if __name__ == "__main__":
    unittest.main()
