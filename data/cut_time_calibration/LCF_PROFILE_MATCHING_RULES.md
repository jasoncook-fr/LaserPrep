# LCF Profile Matching and Interpretation Rules

These rules govern the runtime-estimation research and any associated geometry/profile analysis. They are experimental-data handling rules, not changes to LaserPrep's production machine configuration.

## 1. Select the profile by machine, material, and thickness

Match the LCF profile to the machine and material family used for the job.

If an exact material thickness profile is unavailable, select the **next available thickness above the requested thickness** (round up). For example:

- Requested: 100W / Carton Bois / 1.0 mm
- Selected substitute: 100W / Carton Bois / 1.5 mm

Do not round down. Do not silently substitute a different material family or machine. If no same-machine, same-material profile exists at or above the requested thickness, mark the profile match unresolved and document the gap rather than inventing a substitute.

For every specimen, retain:
- requested machine, material, and thickness;
- selected LCF filename and machine folder;
- whether the match is exact or rounded-up;
- requested thickness and selected profile thickness.

A rounded-up profile is a documented proxy, not an exact match to the requested material thickness.

## 2. Use only Power and Speed from the LCF profile

For this analysis, the relevant LCF profile parameters are:
- `Power`
- `Speed`

Retain the values exactly as stored in the selected LCF file. Do not infer the meaning of individual array positions or map them to colours/operations unless that mapping has been independently verified from the machine software configuration.

## 3. Exclude manually managed options

Ignore these LCF options as explanatory variables in the profile analysis:
- `JointCurves`
- `VectorOptimization`

These options are managed manually during machine operation. Their values in an LCF file must not be treated as the settings actually used for a specimen, nor used to classify a test condition. If the actual manually selected state is known from the test record, it may be recorded separately as run metadata; it is not derived from the LCF profile.

## 4. Provenance and reporting

Do not assume that a profile was loaded merely because its filename resembles the material/thickness in an SVG filename. Record the selected profile and the basis for matching it. Keep profile-derived Power/Speed data distinct from manually configured machine options and from uncertain or missing run metadata.

When reporting results, identify rounded-up substitutions explicitly and avoid presenting them as exact profile matches.
