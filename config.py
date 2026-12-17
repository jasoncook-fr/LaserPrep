# ============================================================
# LASERPREP CONFIGURATION
# Version : 2.2B
# Milestone : 1.1 - Diagnostics Infrastructure
# ============================================================
from pathlib import Path

# declare batch processing ADMIN folders
HOME = Path.home()
REPORT_RETENTION_DAYS = 7

BATCH_ROOT = HOME / "Nextcloud" / "LaserPrep" / "STUDENTS"
ADMIN_ROOT = HOME / "Nextcloud" / "LaserPrep" / "ADMIN"

RESOURCES_ROOT = BATCH_ROOT.parent / "RESOURCES"
STUDENT_DOCUMENTS_FOLDER = "Documents"
STUDENT_GUIDE = RESOURCES_ROOT / "Guide-Decoupe-Laser.pdf"
# ============================================================
# Student Folder Cleanup
# ============================================================
STUDENT_FILE_RETENTION_DAYS = 10
STUDENT_CLEANUP_DRY_RUN = False

# -------------------------------------------------------------
# Debug
# -------------------------------------------------------------
DEBUG = True

# ============================================================
# RESERVATION CONFIGURATION
# ============================================================
# Combined allowance for setup, material positioning, removal,
# clearing the machine, and a safety buffer.
# Read dynamically by the reservation duration calculation.
RESERVATION_SESSION_OVERHEAD_MINUTES = 23

# Explicit mapping from LaserPrep machine identifiers to the
# Nextcloud calendar URI used by that machine's appointment configs.
# Appointment configurations are selected only from the matching calendar,
# preventing a booking link for the wrong laser.
RESERVATION_MACHINE_CALENDARS = {
    "100W": "laserprep-test",  # Stable CalDAV URI; visible name is below.
    "60W": "60w-laser",
}

# Human-readable calendar names as displayed in Nextcloud.
RESERVATION_MACHINE_CALENDAR_NAMES = {
    "100W": "100W-LASER",
}

# ============================================================
# LARGE LASER
# ============================================================
LARGE_BED_WIDTH_MM = 1000.0
LARGE_BED_HEIGHT_MM = 600.0
DISPLAY_OFFSET_X_MM = 5.0
DISPLAY_OFFSET_Y_MM = 5.0
LARGE_USABLE_WIDTH_MM = LARGE_BED_WIDTH_MM - (2 * DISPLAY_OFFSET_X_MM)
LARGE_USABLE_HEIGHT_MM = LARGE_BED_HEIGHT_MM - (2 * DISPLAY_OFFSET_Y_MM)

# ============================================================
# SMALL LASER
# ============================================================
SMALL_BED_WIDTH_MM = 700.0
SMALL_BED_HEIGHT_MM = 500.0
SMALL_USABLE_WIDTH_MM = SMALL_BED_WIDTH_MM - (2 * DISPLAY_OFFSET_X_MM)
SMALL_USABLE_HEIGHT_MM = SMALL_BED_HEIGHT_MM - (2 * DISPLAY_OFFSET_Y_MM)

# ============================================================
# DISPLAY
# ============================================================
DISPLAY_STROKE_WIDTH_MM = 0.01
LASER_STROKE_WIDTH_MM = 0.01

# ============================================================
# LASER COLOUR CONFIGURATION
# ============================================================
FIT_TOLERANCE_MM = 1.0
COLOUR_TOLERANCE = 25.0

# ============================================================
# Complexity Analysis
# ============================================================
COMPLEXITY_WARNING_OBJECTS = 20000
COMPLEXITY_HIGH_OBJECTS = 100000
COMPLEXITY_ABORT_OBJECTS = 250000
# Estimated vector point complexity in the source PDF.
# Used for early rejection before SVG export/import.
COMPLEXITY_WARNING_POINTS = 250000
COMPLEXITY_HIGH_POINTS = 400000
COMPLEXITY_ABORT_POINTS = 500000

# ============================================================
# Suspiciously small / densely detailed PDF detection
# ============================================================
SUSPECT_SCALE_MAX_MM = 200.0
SUSPECT_SCALE_MIN_OBJECTS = 2000

# ============================================================
# DIAGNOSTICS
# ============================================================
DEBUG_MODE = True
DEBUG_REPORT = True
DEBUG_EXPORT_GEOMETRY = True
DEBUG_EXPORT_TEXT = False
DEBUG_EXPORT_MERGED = True
DEBUG_COLOUR_GEOMETRY = (0, 0, 255)
DEBUG_COLOUR_TEXT = (255, 0, 0)
SOFTWARE_STAMP_MIN_GLYPHS = 20
SOFTWARE_STAMP_MIN_WIDTH_MM = 40.0
SOFTWARE_STAMP_MIN_HEIGHT_MM = 2.0
SOFTWARE_STAMP_MAX_HEIGHT_MM = 4.5

# ============================================================
# COLLINEAR OVERLAP DIAGNOSTIC
# ============================================================
# Same-colour straight lines are flagged when they are almost
# parallel, physically close, and substantially overlapping.
# These values are diagnostic thresholds only; no geometry is
# automatically modified by this detector.
COLLINEAR_ANGLE_TOLERANCE_DEG = 1.0
COLLINEAR_SEPARATION_TOLERANCE_MM = 0.50
COLLINEAR_MIN_SEGMENT_LENGTH_MM = 1.00
COLLINEAR_MIN_OVERLAP_RATIO = 0.80
# ------------------------------------------------------------
# Collinear / redundant geometry warning thresholds
# ------------------------------------------------------------
# Number of non-exact overlap groups before a warning is issued.
COLLINEAR_OVERLAP_WARNING_GROUPS = 150
# Number of non-exact overlap groups at which the file is rejected.
COLLINEAR_OVERLAP_REJECT_GROUPS = 500

# Optional nearest-neighbour ordering of disconnected laser-cutting strokes.
OPTIMIZE_CUT_ORDER = True
