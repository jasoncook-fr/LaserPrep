# Experimental Time Estimation — Benchmarks and Usage

## Purpose and status
This is an isolated research experiment intended to produce a rough runtime estimate from the final LaserPrep SVG geometry. It is **not production code**, is not currently integrated into the LaserPrep processing/rejection workflow, and its estimates must not be used as authoritative machine-time promises or rejection decisions.

## Benchmark #001 (2026-11-20)
- Machine: 60W
- Optimization: Optim. Vectors ON; JcT Courbes ON (as recorded for the test)
- Profile: CB-2mm
- Final LaserPrep geometry: 71,219.862 mm total categorized stroked length (blue cut 18,787.697 mm; green vector 38,511.993 mm; black stroke 13,920.172 mm)
- SVG path elements: 3,491
- Estimate: 1,436 seconds (23m56s)
- Actual machine runtime: 1,785 seconds (29m45s)
- Error: +349 seconds; +24.3% underestimate relative to actual
- Implied actual effective rate: 39.90 mm/s
- Estimate effective rate: 49.58 mm/s

Geometry totals were validated with a second independent parser for this SVG. Filled-area engraving was not included in the initial model. The estimate used a pooled 60W OPT_ON rate from only two historical observations, so this is an early sanity check, not a validated model.

## Benchmarks #002 and #003 (2026-11-24)
These additional validation observations use the same pooled 60W OPT_ON rate (49.58 mm/s) and are recorded without recalibrating the model.

### Benchmark #002
- Source SVG: 22m29s_60W_CB-2mm_OPT_ON.svg
- Machine: 60W
- Optimization: Optim. Vectors ON; JcT Courbes ON
- Profile: CB-2mm
- Geometry: 49,512.04 mm total (blue cut 48,530.16 mm; vector 981.88 mm; black stroke 0 mm)
- Estimate: 999 seconds (~16m39s)
- Actual runtime: 1,349 seconds (22m29s)
- Error: +350 seconds; +25.9% underestimate relative to actual

### Benchmark #003
- Source SVG: 13m33s_60W_CB_1mm_OPT_ON.svg
- Machine: 60W
- Optimization: Optim. Vectors ON; JcT Courbes ON
- Profile: CB-1mm
- Geometry: 42,192.49 mm total (blue cut 14,981.63 mm; vector 27,210.86 mm; black stroke 0 mm)
- Estimate: 851 seconds (~14m11s)
- Actual machine runtime: 813 seconds (13m33s)
- Error: -38 seconds; -4.7% overestimate

## Current prototype model
The first prototype is deliberately simple:
`estimated seconds = total categorized stroked length (mm) / pooled effective rate (mm/s)`
The prototype groups historical specimens by machine and explicit optimization marker in the specimen filename, then pools length and runtime for the group. For the first comparison, it used 60W / OPT_ON. Filenames lacking an explicit OPT marker are treated as UNKNOWN, not guessed. The experimental script currently has Benchmark #001 geometry hard-coded; make it accept arbitrary geometry before considering operational integration.

## Files
- `benchmark_results.csv`: benchmark validation ledger; record predicted and actual time, inputs and provenance here. It is distinct from controlled calibration and production job ledgers.
- `estimate_cut_time.py`: isolated prototype rate calculation / Benchmark #001 estimate.
- `README.md`: this protocol and benchmark summary.

## How to resume
1. Check out `feature/calibration-analysis` and inspect the working tree; preserve local changes.
2. Review `benchmark_results.csv` and this document first.
3. Benchmark another representative SVG by obtaining the final LaserPrep SVG geometry, recording geometry totals and metadata, and comparing the prediction with actual runtime when available.
4. Do not alter the existing controlled-test or production-job ledgers with benchmark validation observations unless their data definitions and provenance justify a separate, explicitly reviewed entry.
5. Before implementing a rejection/alert threshold, build a small sample of validation benchmarks, include a large-file test, and document limitations/false-positive risk.
6. Keep the estimator experimental and isolated from production until explicitly reviewed.

## Current next step
Test the estimator on a large final LaserPrep SVG that is believed to take hours, without sending that file to the machine. The immediate goal is to see whether the estimate can flag a job as potentially impractical. Then improve the script to accept an arbitrary SVG or geometry summary instead of the hard-coded benchmark geometry.

## Caveats
- Samples are few and conditions are heterogeneous.
- Effective rates conflate cutting, vector movement/engraving, travel, path ordering, acceleration, job overhead, profile, material and other factors.
- OPT_ON/OFF metadata may be incomplete in legacy filenames.
- Filled engraving area is not yet modeled by the prototype.
- A simple length/rate model can be inaccurate; benchmark validation is required.
- Do not silently update coefficients from a single benchmark.

### Prototype dependency / portability note
The prototype currently reads `data/cut_time_calibration/analysis_output/geometry_extraction/geometry_summary.csv`, a locally generated analysis file that is **not committed on this branch**. It will therefore not run on a fresh checkout unless that analysis CSV is generated or copied into place. The script is retained to document the calculation used during this experiment, not as a portable ready-to-run tool. A next development task is to make the estimator consume a user-specified SVG and extract geometry itself (using the experimental extractor), or otherwise formalize and commit a reproducible input dataset.

## Benchmark #004 (2026-11-24)
- Source SVG: 11m23s_100W_CB-2mm_OPT_ON.svg
- Machine: 100W
- Vector optimization: ON (from filename)
- JcT Curves: not confirmed
- Profile: CB-2mm
- Actual machine runtime: 683 seconds (11m23s)
- Geometry totals and estimate: pending geometry extraction; no prediction or error calculation.

This is a provisional benchmark record only. Do not recalibrate from it until the geometry is extracted and the machine/profile settings are confirmed.

## Benchmarks #005 and #006 — Black-fill engraving pair (2026-11-24)
These two observations use identical SVG geometry and contain black filled paths only. They are intended as comparative fill-engraving runtime observations for the two machines, not yet as calibration coefficients.

### Benchmark #005
- Source SVG: `22m13s_100W_CB-2mm_OPT_ON.svg`
- Machine: 100W
- Profile: CB-2mm
- Vector optimization: ON (filename)
- JcT Curves: unknown
- Actual runtime: 1,333 seconds (22m13s)
- SVG dimensions: 1000 × 600 mm
- Geometry: 17 paths, all black fill (`#000000`), no strokes
- Fill geometry: identical to Benchmark #006; filled-area measurement not yet extracted

### Benchmark #006
- Source SVG: `15m25s_60W_CB-2mm_OPT_OFF.svg`
- Machine: 60W
- Profile: CB-2mm
- Vector optimization: OFF (filename)
- JcT Curves: unknown
- Actual runtime: 925 seconds (15m25s)
- SVG dimensions: 1000 × 600 mm
- Geometry: 17 paths, all black fill (`#000000`), no strokes
- Fill geometry: identical to Benchmark #005; filled-area measurement not yet extracted

The two SVGs were inspected and their path geometry (`d` attributes) verified identical. Their paths are uniformly black-filled and have no stroke. The runtimes are not a clean machine-power comparison because vector optimization differs (ON for 100W, OFF for 60W); JcT Curves settings were not confirmed. No model estimate was made and no coefficients were changed. These are experimental fill-engraving observations.


## Benchmarks #007 and #008 — Mixed-operation Shapely-estimator comparison (2026-11-24)

These observations use the same SVG geometry, but different machines and vector-optimization states. They are validation observations only; the comparison does not isolate the effect of machine wattage or optimization.

### Benchmark #007
- Source SVG: `7m26s_60W_CB-2mm_OPT_OFF.svg`
- Machine: 60W
- Profile: CB-2mm
- Vector optimization: OFF (filename)
- JcT Curves: unknown
- Actual runtime: 446 seconds (7m26s)
- SVG paths: 42
- Geometry: blue cut 302.857 mm; other vector strokes 485.868 mm; total categorized stroke length 788.725 mm
- Black fill union area (Shapely): 1,294.640 mm²
- Prototype estimate: 62.1 seconds, assuming 100% fill speed and Normal scan
- Estimate components: blue cut 6.4 s; other vector 17.5 s; black fill 38.1 s
- Difference (actual minus estimate): approximately 384 seconds; 86.1% of actual runtime

### Benchmark #008
- Source SVG: `6m17s_100W_CB-2mm_OPT_ON.svg`
- Machine: 100W
- Profile: CB-2mm
- Vector optimization: ON (filename)
- JcT Curves: unknown
- Actual runtime: 377 seconds (6m17s)
- SVG paths: 42
- Geometry: identical to Benchmark #007; blue cut 302.857 mm; other vector strokes 485.868 mm; total categorized stroke length 788.725 mm
- Black fill union area (Shapely): 1,294.640 mm²
- Prototype estimate: 76.1 seconds, assuming 100% fill speed and Normal scan
- Estimate components: blue cut 6.4 s; other vector 15.3 s; black fill 54.5 s
- Difference (actual minus estimate): approximately 301 seconds; 79.8% of actual runtime

The SVG path geometry was verified identical between these two files. The Shapely prototype uses union-based geometry for the black filled paths in these specimens. The estimated times remain conditional on the CLI settings supplied for these runs (100% fill speed, Normal scan), which were not independently confirmed as the actual machine settings. The estimator substantially underpredicts both runtimes. The 100W estimate is higher than the 60W estimate despite identical geometry; this is an artifact of the current regression coefficients, not evidence that the 100W machine is slower.

No calibration coefficients were changed. These entries should be treated as validation observations, not calibration points.
## LCF profile matching rules

The profile selection and interpretation rules for this research are documented in [`../LCF_PROFILE_MATCHING_RULES.md`](../LCF_PROFILE_MATCHING_RULES.md). In brief: when an exact thickness profile is missing, use the next available thickness above it within the same machine and material family; analyze only the LCF `Power` and `Speed` values; and ignore `JointCurves` and `VectorOptimization`, which are managed manually. Record exact versus rounded-up profile matches and keep manually selected run settings separate from profile data.


## Runtime v2 central-ledger evaluator (2026-12-17)

The runtime-v2 research evaluator now consumes the central production datasets
directly:

- `../production_jobs_master.csv` — measured machine-cycle runtime and run metadata.
- `../production_job_geometry_features.csv` — versioned geometry features and source
  checksums.

Run from the repository root:

```bash
python tools/evaluate_runtime_v2.py
```

The evaluator joins by job ID and exact SVG SHA-256, selects one geometry extraction
version, derives blue cut length and combined green/red/black-stroke vector length,
and validates by holding out complete geometry-fingerprint groups. An optional
`--holdout-job-id JOB-####` holds out the entire geometry group containing that job.

Current geometry coverage is 22 production observations (JOB-0007 through JOB-0014
and JOB-0016 through JOB-0029) across 16 connected geometry groups. The geometry
ledger retains 44 feature rows: 22 at version .1 (marked superseded) and 22 at the
active style-aware version .2. JOB-0019 through JOB-0021 have confirmed manual
settings, but those observations share one geometry group; the condition model is
therefore skipped for insufficient independent condition coverage. Other blank settings are not inferred from filename markers.
JOB-0001 through JOB-0006 and JOB-0015 remain without geometry rows. The old
49m30s stress specimen is not in the production master ledger and is not silently
pulled into this central cohort.

The first central-ledger grouped cross-validation run reports:

| Candidate | n | MAE | RMSE | Bias |
|---|---:|---:|---:|---:|
| Distance | 22 | 321.1 s | 411.6 s | +1.4 s |
| Geometry (distance + segment count) | 22 | 305.4 s | 398.6 s | +32.9 s |

The segment-count extension is modestly better in this small sample, but several
individual predictions remain poor. JOB-0017 is predicted at zero seconds by both candidates despite an actual runtime
of 624 seconds; this is a failure signal, not a physical estimate. No model is selected for production.

The first central-ledger run is exploratory only. The sample is small, the distance
candidate currently outperforms the segment-count extension in grouped validation,
and some held-out predictions are poor. No model is selected for production.
