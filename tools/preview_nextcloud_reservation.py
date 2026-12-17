#!/usr/bin/env python3
"""Preview the Nextcloud booking configuration for a hypothetical runtime.

This diagnostic is read-only. It reads the current appointment configurations
from Nextcloud, calculates the required session length, and prints the booking
URL for the shortest configuration that can accommodate it.
"""

import argparse
import importlib
import math
import sys
from pathlib import Path

# Allow direct execution from the tools/ directory without requiring PYTHONPATH.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import config
from nextcloud_reservations import NextcloudReservations
from reservation_duration import (
    calculate_required_session_minutes,
    select_appointment_configuration,
)


def positive_runtime_seconds(value: str) -> float:
    """Parse a finite, non-negative machine runtime in seconds."""
    try:
        runtime = float(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            "runtime must be a number of seconds"
        ) from error

    if not math.isfinite(runtime) or runtime < 0:
        raise argparse.ArgumentTypeError(
            "runtime must be a finite, non-negative number of seconds"
        )
    return runtime


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Preview the Nextcloud appointment configuration for a selected "
            "laser and machine runtime. This command does not create a booking."
        )
    )
    parser.add_argument(
        "machine",
        choices=("60W", "100W"),
        help="laser machine identifier (60W or 100W)",
    )
    parser.add_argument(
        "runtime_seconds",
        type=positive_runtime_seconds,
        help="estimated machine runtime in seconds",
    )
    args = parser.parse_args()

    try:
        current_config = importlib.reload(config)
        machine_calendars = current_config.RESERVATION_MACHINE_CALENDARS
        machine_calendar_names = getattr(
            current_config, "RESERVATION_MACHINE_CALENDAR_NAMES", {}
        )
        target_calendar_uri = machine_calendars.get(args.machine)
        target_calendar_name = machine_calendar_names.get(
            args.machine, target_calendar_uri
        )
        if not target_calendar_uri:
            raise LookupError(
                f"No Nextcloud calendar is configured for machine {args.machine}"
            )

        required_minutes = calculate_required_session_minutes(
            args.runtime_seconds
        )
        client = NextcloudReservations()
        configurations = client.get_appointment_configurations()
        selected = select_appointment_configuration(
            required_minutes,
            configurations,
            target_calendar_uri,
        )
    except (FileNotFoundError, LookupError, RuntimeError, TypeError, ValueError) as error:
        print(f"Could not preview reservation: {error}", file=sys.stderr)
        return 1

    print(f"Machine: {args.machine}")
    print(f"Estimated machine runtime: {args.runtime_seconds:g} seconds")
    print(f"Required session including overhead: {required_minutes} minutes")
    print(f"Selected appointment: {selected.name}")
    print(f"Appointment duration: {selected.duration_minutes:g} minutes")
    print(f"Target calendar: {target_calendar_name}")
    print(f"Calendar URI: {selected.target_calendar_uri}")
    print()
    print("Booking URL (treat this link as private):")
    print(selected.get_booking_url(client.base_url))
    print()
    print("No booking or calendar event was created.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
