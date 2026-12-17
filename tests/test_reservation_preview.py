import unittest
from unittest.mock import patch

from nextcloud_reservations import AppointmentConfiguration
from tools.preview_nextcloud_reservation import (
    main,
    positive_runtime_seconds,
)


class ReservationPreviewArgumentTests(unittest.TestCase):
    def test_accepts_fractional_runtime_seconds(self):
        self.assertEqual(positive_runtime_seconds("2220.5"), 2220.5)

    def test_accepts_zero_runtime(self):
        self.assertEqual(positive_runtime_seconds("0"), 0)

    def test_rejects_negative_runtime(self):
        from argparse import ArgumentTypeError
        with self.assertRaises(ArgumentTypeError):
            positive_runtime_seconds("-1")

    def test_rejects_non_finite_runtime(self):
        from argparse import ArgumentTypeError
        with self.assertRaises(ArgumentTypeError):
            positive_runtime_seconds("nan")


class ReservationPreviewMainTests(unittest.TestCase):
    @patch("tools.preview_nextcloud_reservation.NextcloudReservations")
    @patch("tools.preview_nextcloud_reservation.calculate_required_session_minutes")
    def test_prints_selected_configuration_and_booking_url(
        self, calculate, client_class
    ):
        calculate.return_value = 60
        client = client_class.return_value
        client.base_url = "https://cloud.example"
        client.get_appointment_configurations.return_value = [
            AppointmentConfiguration(
                1, "60 minute session", 3600, 1800,
                "laserprep-test", "PRIVATE", "private-token"
            )
        ]

        with patch("sys.argv", ["preview_nextcloud_reservation.py", "100W", "2220"]):
            with patch("builtins.print") as mocked_print:
                result = main()

        self.assertEqual(result, 0)
        calculate.assert_called_once_with(2220.0)
        output = "\n".join(
            str(call.args[0]) if call.args else ""
            for call in mocked_print.call_args_list
        )
        self.assertIn("Machine: 100W", output)
        self.assertIn("Required session including overhead: 60 minutes", output)
        self.assertIn("Selected appointment: 60 minute session", output)
        self.assertIn("Target calendar: 100W-LASER", output)
        self.assertIn("Calendar URI: laserprep-test", output)
        self.assertIn(
            "https://cloud.example/apps/calendar/appointment/private-token",
            output,
        )
        self.assertIn("No booking or calendar event was created.", output)

    @patch("tools.preview_nextcloud_reservation.NextcloudReservations")
    @patch("tools.preview_nextcloud_reservation.calculate_required_session_minutes")
    def test_returns_error_when_no_configuration_fits(
        self, calculate, client_class
    ):
        calculate.return_value = 61
        client = client_class.return_value
        client.get_appointment_configurations.return_value = [
            AppointmentConfiguration(
                1, "60 minute session", 3600, 1800,
                "laserprep-test", "PRIVATE", "private-token"
            )
        ]

        with patch("sys.argv", ["preview_nextcloud_reservation.py", "100W", "2220"]):
            with patch("sys.stderr"):
                result = main()

        self.assertEqual(result, 1)


if __name__ == "__main__":
    unittest.main()
