#!/usr/bin/env python3
"""List Nextcloud appointment configurations without exposing booking tokens."""

from nextcloud_reservations import NextcloudReservations


def main() -> int:
    client = NextcloudReservations()
    configurations = client.get_appointment_configurations()

    if not configurations:
        print("No appointment configurations found.")
        return 0

    print(f"Found {len(configurations)} appointment configuration(s):")
    for config in configurations:
        print(
            f"- {config.name}: "
            f"{config.duration_minutes:g} minutes; "
            f"increment {config.increment_seconds / 60:g} minutes; "
            f"calendar {config.target_calendar_uri}; "
            f"visibility {config.visibility}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
