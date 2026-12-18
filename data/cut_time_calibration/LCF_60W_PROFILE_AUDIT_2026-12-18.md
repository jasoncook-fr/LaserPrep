# 60W LCF Profile Inventory — Read-only Audit

Audit date: 2026-12-18  
Branch: `experiment/runtime-v2-audit`  
Scope: `data/cut_time_calibration/lcf_files/60W/` only  
Machine scope: 60W only

## Summary

- 21 active 60W `.lcf` files inspected.
- All 21 contain exactly eight whitespace-separated values for each of `Power`, `Speed`, `PPI`, `EngraveFlag`, and `CutFlag`.
- All inspected `EngraveFlag` arrays are eight values of `1`.
- All inspected `CutFlag` arrays are eight values of `1`.
- `PPI` arrays share the same pattern across the inspected profiles: positions 1–6 are 500 and positions 7–8 are 1000.
- `Power` and `Speed` values vary by profile and by channel. They must be read from the selected LCF at estimate time.
- No profile was modified by this audit.

## Profile inventory

| Profile | Power/Speed/PPI lengths | EngraveFlag | CutFlag |
|---|---:|---|---|
| Canson.lcf | 8 / 8 / 8 | 8 × 1 | 8 × 1 |
| Carton blanc 1mm.lcf | 8 / 8 / 8 | 8 × 1 | 8 × 1 |
| Carton bois 0.7mm.lcf | 8 / 8 / 8 | 8 × 1 | 8 × 1 |
| Carton bois 1mm.lcf | 8 / 8 / 8 | 8 × 1 | 8 × 1 |
| Carton bois 1.5mm.lcf | 8 / 8 / 8 | 8 × 1 | 8 × 1 |
| Carton bois 2mm.lcf | 8 / 8 / 8 | 8 × 1 | 8 × 1 |
| Carton bois 2.5mm.lcf | 8 / 8 / 8 | 8 × 1 | 8 × 1 |
| Carton bois 3mm.lcf | 8 / 8 / 8 | 8 × 1 | 8 × 1 |
| Carton bois 3mm TD.lcf | 8 / 8 / 8 | 8 × 1 | 8 × 1 |
| Carton bois 3.5mm.lcf | 8 / 8 / 8 | 8 × 1 | 8 × 1 |
| Carton gris 1mm.lcf | 8 / 8 / 8 | 8 × 1 | 8 × 1 |
| Carton gris 1.5mm.lcf | 8 / 8 / 8 | 8 × 1 | 8 × 1 |
| Carton gris 2mm.lcf | 8 / 8 / 8 | 8 × 1 | 8 × 1 |
| Carton gris 2.2mm.lcf | 8 / 8 / 8 | 8 × 1 | 8 × 1 |
| Carton gris 3mm - TD.lcf | 8 / 8 / 8 | 8 × 1 | 8 × 1 |
| Carton gris 3mm - TS.lcf | 8 / 8 / 8 | 8 × 1 | 8 × 1 |
| Cuir 1mm.lcf | 8 / 8 / 8 | 8 × 1 | 8 × 1 |
| Medium 3mm.lcf | 8 / 8 / 8 | 8 × 1 | 8 × 1 |
| Medium 3mm TD.lcf | 8 / 8 / 8 | 8 × 1 | 8 × 1 |
| PMMA 2mm.lcf | 8 / 8 / 8 | 8 × 1 | 8 × 1 |
| PMMA 3mm.lcf | 8 / 8 / 8 | 8 × 1 | 8 × 1 |

## Interpretation and boundaries

### What is established

1. The active 60W profiles have a consistent eight-entry structure for the five arrays required by the initial loader.
2. The eight-channel order recorded in `LCF_PROFILE_MATCHING_RULES.md` is supported directly by the 60W CB_2mm driver-interface screenshot.
3. For CB_2mm, LCF `Power` and `Speed` values divided by 10 match the driver's displayed percentages; PPI is unchanged.
4. The profile files contain material-specific settings. A static settings table would become stale when an LCF changes; runtime reading and per-run file checksums are therefore appropriate.

### What is not established by this file-only audit

- The screenshot directly verifies the channel mapping and displayed-value conversion for CB_2mm. It does not independently prove that every other material profile uses the same mapping/conversion. The common eight-entry structure is consistent with that interpretation, but it is not a substitute for checking additional profiles in the driver interface.
- The all-ones `EngraveFlag` and `CutFlag` arrays are recorded as raw flags. Their exact operational meaning and interaction are not inferred here.
- The audit does not establish which channel a particular SVG element will activate. That requires the separate SVG paint/style classification stage and validation against the laser software.
- The audit does not establish runtime equations or justify using speed/power as simple linear multipliers.

## Implementation consequences

- Keep `data/cut_time_calibration/lcf_files/60W/` as the sole active profile source.
- Continue to load raw profile values at runtime and retain the exact file SHA-256 with every estimate.
- Validate array lengths and numeric values before use.
- Use the CB_2mm file as the explicitly labelled fallback when material cannot be determined.
- Preserve the eight-channel order in one documented mapping, not duplicated in multiple modules.
- Classify SVG fill and stroke independently. Black fill must remain distinct from black stroke; other visible colour strokes must be assigned to their matching channel.
- If a profile changes, a checksum change must make the profile revision visible in estimate provenance.
- Do not interpret the flag arrays or infer undocumented channel semantics without software-level evidence.

## Next step

The next technical task is a read-only comparison of all profile section structures and a focused software-interface check of at least one additional 60W profile. After that, implement SVG colour/fill/stroke classification with explicit handling for inherited CSS, opacity, `none`, and unsupported colours.
