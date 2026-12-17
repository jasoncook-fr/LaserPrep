# Experiment BEZIER-OPT-001 — Bézier geometry and vector optimization

**Status:** completed  
**Reported/run date:** 2026-12-17  
**Machine:** 100W CO2 laser  
**Material:** Carton gris, 2 mm  
**LCF profile:** `Carton gris 2mm - TS.lcf`  
**Timing basis:** complete actual machine execution, not software estimate

## Question

Does converting the source SVG's cubic Bézier curves into straight-line segments
change the runtime, and does the effect depend on the Optim. Vectors setting?

## Files and identity

- Source SVG: `8m53s_100W_CartonGris-2mm_OPT_ON.svg`
- Source SHA-256: `f37b074396b687178870e8770bc8c0fbf03a370b9798ca88913160df778effe3`
- Flattened SVG: `8m53s_100W_CartonGris-2mm_OPT_ON_flattened_005mm.svg`
- Flattened SHA-256: `fb0b5eec38c829999df8b2db229d962b096cb672937f51043cca7d1cf087392b`
- Flattening tolerance: **0.05 mm**
- The flattened file is a derived experimental variant, not a separate production job.

The visual comparison was reported as pixel-identical after rendering. This is a
visual check, not a proof of exact mathematical equivalence or of how LTTI imports
the paths.

## Machine settings

The committed Carton gris profile has `JointCurves=1` and
`VectorOptimization=1`. For the OPT_OFF runs, Optim. Vectors was switched OFF;
JcT Courbes remained ON. Other settings and the profile were held constant as
reported by the operator.

The profile file is stored at:
`data/cut_time_calibration/lcf_files/100W/Carton gris 2mm - TS.lcf`

## Results

| Geometry | Optim. Vectors | JcT Courbes | Actual runtime | Production reference |
|---|---|---|---:|---|
| Original cubic Bézier | ON | ON | **14m23s (863 s)** | JOB-0020 |
| Original cubic Bézier | OFF | ON | **19m54s (1,194 s)** | JOB-0021 |
| Flattened, 0.05 mm | ON | ON | **14m49s (889 s)** | Experiment only |
| Flattened, 0.05 mm | OFF | ON | **17m42s (1,062 s)** | Experiment only |

The two original-file measurements are maintained in
`production_jobs_master.csv`; this experiment CSV references them by job ID.
The two flattened-file measurements are recorded here only and must not be added
as independent production jobs.

## Direct comparisons

- With Optim. Vectors **ON**, flattening increased runtime by **26 s**
  (863 to 889 s; approximately **3.0%**).
- With Optim. Vectors **OFF**, flattening reduced runtime by **132 s**
  (1,194 to 1,062 s; approximately **11.1%**).
- The ON-versus-OFF runtime difference was **331 s** for the original curves
  (1,194 − 863) and **173 s** for the flattened geometry (1,062 − 889).
- Thus, in this single job, flattening reduced the observed optimization advantage
  by **158 s**.

## Interpretation and limits

This is evidence of an interaction between SVG geometry representation and the
Optim. Vectors setting for this particular full-file job on this particular 100W
machine/profile combination.

It does **not** establish a general runtime coefficient or prove the internal
algorithm used by LTTI. Flattening changes both curve representation and segment
count, so these effects cannot be separated here. The result should guide further
investigation, not be used directly as a universal correction factor.

The original SVG is unusually curve-heavy according to the accompanying structural
diagnostics. Preserve those diagnostics as a separate analysis artifact; do not
assume segment count alone explains the runtime.

## Related profile-attribution observation (not part of the 2×2 experiment)

The same source SVG was also run with
`Carton bois 2mm - TS.lcf`, Optim. Vectors ON and JcT Courbes ON:
**8m53 (533 s)**, recorded as JOB-0019.

The filename contains `8m53s` and `CartonGris`, but the 8m53 measurement belongs
to the **Carton bois** profile run. The Carton gris profile's OPT_ON runtime is
14m23, not 8m53. Never infer the loaded LCF profile or actual runtime from this
filename alone.

## Data integrity

- Production observations: JOB-0019 through JOB-0021.
- Experiment: BEZIER-OPT-001, RUN-01 through RUN-04.
- Source and derived SVG checksums are recorded in the experiment CSV.
- No estimator coefficients, model files, or prior calibration observations were changed.
