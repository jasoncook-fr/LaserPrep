"""Translate estimated machine runtime into a complete session duration.

The operational overhead is read from config.py on every call so changes to
RESERVATION_SESSION_OVERHEAD_MINUTES apply without restarting LaserPrep.
"""

from __future__ import annotations

import importlib
import math
from numbers import Real


def calculate_required_session_minutes(machine_runtime_seconds: Real) -> int:
    """Return machine runtime rounded up to minutes plus configured overhead.

    The configured overhead covers setup, material positioning, removal,
    clearing the machine, and a safety buffer. This function deliberately
    does not choose a Nextcloud appointment-duration tier; that policy can
    be applied separately once the available appointment configurations
    have been finalized.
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
