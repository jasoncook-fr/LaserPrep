import unittest
from types import SimpleNamespace
from unittest.mock import patch

from reservation_duration import (
    calculate_required_session_minutes,
    select_appointment_duration_minutes,
    select_appointment_configuration,
)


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


class AppointmentConfigurationSelectionTests(unittest.TestCase):
    def setUp(self):
        from nextcloud_reservations import AppointmentConfiguration
        self.configurations = [
            AppointmentConfiguration(3, "90 minute", 5400, 1800, "laserprep-test", "PRIVATE", "tok90"),
            AppointmentConfiguration(1, "30 minute", 1800, 1800, "laserprep-test", "PRIVATE", "tok30"),
            AppointmentConfiguration(2, "60 minute", 3600, 1800, "laserprep-test", "PRIVATE", "tok60"),
            AppointmentConfiguration(4, "60W 30 minute", 1800, 1800, "60w-laser", "PRIVATE", "tok60w30"),
            AppointmentConfiguration(5, "60W 60 minute", 3600, 1800, "60w-laser", "PRIVATE", "tok60w60"),
        ]

    def test_selects_shortest_real_configuration_that_fits(self):
        selected = select_appointment_configuration(45, self.configurations, "laserprep-test")
        self.assertEqual(selected.config_id, 2)
        self.assertEqual(selected.name, "60 minute")

    def test_exact_duration_boundary_fits(self):
        selected = select_appointment_configuration(30, self.configurations, "laserprep-test")
        self.assertEqual(selected.config_id, 1)

    def test_refuses_to_underbook(self):
        with self.assertRaisesRegex(ValueError, "exceeds the longest"):
            select_appointment_configuration(91, self.configurations, "laserprep-test")

    def test_rejects_empty_configuration_list(self):
        with self.assertRaisesRegex(LookupError, "No Nextcloud"):
            select_appointment_configuration(30, [], "laserprep-test")

    def test_rejects_invalid_required_duration(self):
        with self.assertRaises(TypeError):
            select_appointment_configuration(30.5, self.configurations, "laserprep-test")

    def test_selects_only_from_requested_machine_calendar(self):
        selected = select_appointment_configuration(
            45, self.configurations, "60w-laser"
        )
        self.assertEqual(selected.config_id, 5)
        self.assertEqual(selected.name, "60W 60 minute")

    def test_does_not_fall_back_to_other_machine_calendar(self):
        with self.assertRaisesRegex(LookupError, "No Nextcloud appointment"):
            select_appointment_configuration(
                30, self.configurations, "unknown-machine-calendar"
            )

    def test_reports_longest_duration_for_selected_machine_only(self):
        with self.assertRaisesRegex(ValueError, "longest configured appointment.*60 min"):
            select_appointment_configuration(
                91, self.configurations, "60w-laser"
            )


class AppointmentDurationTierTests(unittest.TestCase):
    TIERS = (30, 60, 90, 120)

    def test_selects_smallest_tier_that_fits(self):
        self.assertEqual(select_appointment_duration_minutes(31, self.TIERS), 60)
        self.assertEqual(select_appointment_duration_minutes(60, self.TIERS), 60)
        self.assertEqual(select_appointment_duration_minutes(61, self.TIERS), 90)

    def test_exact_tier_boundary_fits(self):
        self.assertEqual(select_appointment_duration_minutes(30, self.TIERS), 30)
        self.assertEqual(select_appointment_duration_minutes(120, self.TIERS), 120)

    def test_tiers_need_not_be_sorted_or_unique(self):
        self.assertEqual(
            select_appointment_duration_minutes(55, (90, 30, 60, 60)),
            60,
        )

    def test_refuses_to_underbook_when_no_tier_fits(self):
        with self.assertRaisesRegex(ValueError, "exceeds the longest"):
            select_appointment_duration_minutes(121, self.TIERS)

    def test_rejects_empty_tier_list(self):
        with self.assertRaises(ValueError):
            select_appointment_duration_minutes(20, ())

    def test_rejects_invalid_tier_values(self):
        with self.assertRaises(ValueError):
            select_appointment_duration_minutes(20, (30, 0, 60))

    def test_rejects_non_integer_required_duration(self):
        with self.assertRaises(TypeError):
            select_appointment_duration_minutes(30.5, self.TIERS)


if __name__ == "__main__":
    unittest.main()
