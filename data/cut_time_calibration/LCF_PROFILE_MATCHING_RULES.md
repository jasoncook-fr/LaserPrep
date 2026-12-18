# LCF Profile Matching and Interpretation Rules

**Active estimator scope: 60W machine only.** The 100W machine is retired from this project. Historical 100W source records may remain in archival revisions for provenance, but must be excluded from active processing.

## 1. Authoritative profile source

The only active LCF source directory is `data/cut_time_calibration/lcf_files/60W/`. The estimator must read the selected LCF file at runtime, not copied settings. Every profile-dependent estimate must retain the exact relative path, filename and SHA-256 checksum of the exact LCF bytes read. Git history preserves earlier profile versions; a changed file checksum is a new profile revision.

## 2. Material/profile selection

1. Machine is fixed to 60W.
2. Use confirmed material and thickness when available.
3. Prefer an exact matching 60W profile.
4. If exact thickness is unavailable, select the next available thickness above the requested thickness within the same material family and record `rounded_up`.
5. If material cannot be determined, use `data/cut_time_calibration/lcf_files/60W/Carton bois 2mm.lcf` (CB_2mm). Record `selection_basis=fallback_unknown_material`; do not present it as confirmed material.
6. If no valid same-family profile exists, report an unresolved match. Never silently choose another material family.

## 3. Verified eight-channel mapping

The 60W CB_2mm LCF values were compared with the laser-driver interface. Array positions correspond in order to:

| Position | Driver channel | Colour |
|---:|---:|---|
| 1 | 1 | Black |
| 2 | 2 | Red |
| 3 | 3 | Green |
| 4 | 4 | Cyan |
| 5 | 5 | Blue |
| 6 | 6 | Magenta |
| 7 | 7 | Yellow |
| 8 | 8 | Orange |

This mapping is verified against the 60W CB_2mm interface. Validate that other 60W profiles follow the same channel convention before relying on them. Required arrays must contain exactly eight numeric values.

## 4. LCF value interpretation

For the verified 60W interface:
- Displayed Power (%) = LCF `Power` / 10.
- Displayed Speed (%) = LCF `Speed` / 10.
- PPI is used as stored, without scaling.

Example: CB_2mm blue channel (position 5): Power 1000 → 100%; Speed 126 → 12.6%; PPI 500. Preserve raw and converted values. Do not infer actual manually selected `JointCurves` or `VectorOptimization` states from the profile.

## 5. Geometry-to-channel association

Inspect both SVG `stroke` and `fill` for every element; do not use a precedence shortcut.
- Coloured vector strokes must map to their corresponding colour channels.
- Black filled geometry maps to the black channel and remains a fill workload, not merely vector path length.
- Black strokes and black fills remain distinguishable.
- An element with both stroke and fill may contribute to two separate operations.
- Handle `none`, inherited styles, opacity, CSS and unsupported colour representations explicitly. Unresolved visible paint must be reported.
- Preserve per-operation path length, segment counts and fill-area features separately.

Channel association does not itself provide a runtime formula; calibration and validation remain necessary.

## 6. Failure behaviour and provenance

Missing files, malformed arrays, unexpected channel counts, unsupported colours, incomplete geometry coverage and unresolved material matches must produce explicit diagnostics. Never invent settings or silently continue with a different channel. A catalogue match is not proof that the operator loaded that profile.

## 7. Implementation boundary

`booking_estimator/lcf_profiles.py` is the first read-only loader. It reads only the designated 60W folder, records the source checksum, validates eight values in each required array and exposes channel settings. It does not yet classify SVG elements or calculate runtime.

Next steps:
1. inventory all 60W profiles and validate channel consistency;
2. implement robust SVG fill/stroke classification;
3. implement material/profile selection and fallback provenance;
4. integrate operation-level LCF settings into the research estimator;
5. validate against independent 60W machine runs before production promotion.
