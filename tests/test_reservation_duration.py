import unittest
from types import SimpleNamespace
from unittest.mock import patch

from reservation_duration import calculate_required_session_minutes


class ReservationDurationTests(unittest.TestCase):
    @patch("importlib.reload")
    def test_adds_configured_overhead_to_rounded_up_runtime(self, reload_config):
        reload_config.return_value = SimpleNamespace(
            RESERVATION_SESSION_OVERHEAD_MINUTES=23
        )

        self.assertEqual(calculate_required_session_minutes(37 * 60), 60)
        self.assertEqual(calculate_required_session_minutes(37 * 60 + 1), 61)

    @patch("importlib.reload")
    def test_reads_updated_overhead_on_each_calculation(self, reload_config):
        reload_config.side_effect = [
            SimpleNamespace(RESERVATION_SESSION_OVERHEAD_MINUTES=23),
            SimpleNamespace(RESERVATION_SESSION_OVERHEAD_MINUTES=25),
        ]

        self.assertEqual(calculate_required_session_minutes(37 * 60), 60)
        self.assertEqual(calculate_required_session_minutes(37 * 60), 62)
        self.assertEqual(reload_config.call_count, 2)

    @patch("importlib.reload")
    def test_zero_runtime_is_valid(self, reload_config):
        reload_config.return_value = SimpleNamespace(
            RESERVATION_SESSION_OVERHEAD_MINUTES=23
        )
        self.assertEqual(calculate_required_session_minutes(0), 23)

    def test_negative_runtime_is_rejected(self):
        with self.assertRaises(ValueError):
            calculate_required_session_minutes(-1)

    def test_non_numeric_runtime_is_rejected(self):
        with self.assertRaises(TypeError):
            calculate_required_session_minutes("2220")

    @patch("importlib.reload")
    def test_negative_configured_overhead_is_rejected(self, reload_config):
        reload_config.return_value = SimpleNamespace(
            RESERVATION_SESSION_OVERHEAD_MINUTES=-1
        )
        with self.assertRaises(ValueError):
            calculate_required_session_minutes(60)

    @patch("importlib.reload")
    def test_non_integer_configured_overhead_is_rejected(self, reload_config):
        reload_config.return_value = SimpleNamespace(
            RESERVATION_SESSION_OVERHEAD_MINUTES=2.5
        )
        with self.assertRaises(TypeError):
            calculate_required_session_minutes(60)


if __name__ == "__main__":
    unittest.main()
