#!/usr/bin/env python3
"""List Nextcloud appointment configurations without exposing booking tokens."""

import sys
from pathlib import Path

# Allow direct execution from the tools/ directory without requiring PYTHONPATH.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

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
