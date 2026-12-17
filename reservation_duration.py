"""Translate estimated machine runtime into a complete booking duration.

Operational overhead is read from config.py on every calculation so changes
to RESERVATION_SESSION_OVERHEAD_MINUTES apply without restarting LaserPrep.
"""

from __future__ import annotations

import importlib
import math
from numbers import Real
from typing import Iterable, TYPE_CHECKING

if TYPE_CHECKING:
    from nextcloud_reservations import AppointmentConfiguration


def calculate_required_session_minutes(machine_runtime_seconds: Real) -> int:
    """Return machine runtime rounded up to minutes plus configured overhead.

    The configured overhead covers setup, material positioning, removal,
    clearing the machine, and a safety buffer.
    """
    if isinstance(machine_runtime_seconds, bool) or not isinstance(
        machine_runtime_seconds, Real
    ):
        raise TypeError("machine_runtime_seconds must be a real number")
    if not math.isfinite(machine_runtime_seconds):
        raise ValueError("machine_runtime_seconds must be finite")
    if machine_runtime_seconds < 0:
        raise ValueError("machine_runtime_seconds cannot be negative")

    import config

    current_config = importlib.reload(config)
    overhead = current_config.RESERVATION_SESSION_OVERHEAD_MINUTES

    if isinstance(overhead, bool) or not isinstance(overhead, int):
        raise TypeError("RESERVATION_SESSION_OVERHEAD_MINUTES must be an integer")
    if overhead < 0:
        raise ValueError("RESERVATION_SESSION_OVERHEAD_MINUTES cannot be negative")

    runtime_minutes = math.ceil(machine_runtime_seconds / 60)
    return runtime_minutes + overhead


def select_appointment_duration_minutes(
    required_session_minutes: int,
    appointment_durations: Iterable[int],
) -> int:
    """Choose the shortest configured appointment duration that fits.

    appointment_durations must contain only durations for configurations
    that actually exist and are enabled in Nextcloud. If no duration fits,
    raise ValueError rather than silently under-booking the session.
    """
    if isinstance(required_session_minutes, bool) or not isinstance(
        required_session_minutes, int
    ):
        raise TypeError("required_session_minutes must be an integer")
    if required_session_minutes <= 0:
        raise ValueError("required_session_minutes must be positive")

    durations = list(appointment_durations)
    if not durations:
        raise ValueError("At least one appointment duration must be supplied")

    for duration in durations:
        if isinstance(duration, bool) or not isinstance(duration, int):
            raise TypeError("Appointment durations must be integers")
        if duration <= 0:
            raise ValueError("Appointment durations must be positive")

    fitting = [duration for duration in set(durations)
               if duration >= required_session_minutes]
    if not fitting:
        longest = max(durations)
        raise ValueError(
            f"Required session ({required_session_minutes} min) exceeds "
            f"the longest configured appointment ({longest} min)"
        )

    return min(fitting)


def select_appointment_configuration(
    required_session_minutes: int,
    configurations: Iterable[AppointmentConfiguration],
    target_calendar_uri: str,
) -> AppointmentConfiguration:
    """Return the shortest real configuration for one machine that fits.

    Only configurations targeting target_calendar_uri are considered. This
    keeps each machine's booking links isolated to its own Nextcloud calendar.
    The input must be the current configuration list read from Nextcloud.
    No configuration is created or modified.
    """
    if isinstance(required_session_minutes, bool) or not isinstance(
        required_session_minutes, int
    ):
        raise TypeError("required_session_minutes must be an integer")
    if required_session_minutes <= 0:
        raise ValueError("required_session_minutes must be positive")
    if not isinstance(target_calendar_uri, str) or not target_calendar_uri.strip():
        raise ValueError("A target calendar URI must be supplied")

    available = [
        item for item in configurations
        if item.target_calendar_uri == target_calendar_uri
    ]
    if not available:
        raise LookupError(
            f"No Nextcloud appointment configurations found for calendar "
            f"{target_calendar_uri!r}"
        )

    for configuration in available:
        duration = configuration.length_seconds
        if isinstance(duration, bool) or not isinstance(duration, int):
            raise TypeError("Configuration lengths must be integer seconds")
        if duration <= 0:
            raise ValueError("Configuration lengths must be positive")

    fitting = [
        configuration
        for configuration in available
        if configuration.length_seconds >= required_session_minutes * 60
    ]
    if not fitting:
        longest = max(item.duration_minutes for item in available)
        raise ValueError(
            f"Required session ({required_session_minutes} min) exceeds "
            f"the longest configured appointment for calendar "
            f"{target_calendar_uri!r} ({longest:g} min)"
        )

    return min(fitting, key=lambda item: (item.length_seconds, item.name.casefold()))
