# 60W Production Archive Audit — 2026-12-18

## Scope and source

Audited the user-supplied `60W.zip` archive. It contains 16 SVG files. The user
confirmed that every duration encoded in the filenames is the actual measured
machine execution time. All observations are for the 60W machine.

The ZIP itself is not committed to the repository. Each file's SHA-256 and the
source archive reference are recorded in `production_jobs_master.csv`.

## Reconciliation

- Existing active production ledger before intake: 8 jobs.
- Exact SHA-256 matches to existing jobs: 5 (JOB-0007, JOB-0009, JOB-0016,
  JOB-0017 and JOB-0029). These were not duplicated.
- Additional observations: 11, recorded as JOB-0030 through JOB-0040.
- Active production ledger after intake: 19 jobs, all 60W.
- Existing ledger jobs not represented in this ZIP remain valid records.

The two 26-minute files are not duplicates. Existing JOB-0015 is OPT_ON and the
archive's `26m00s_60W_CB-1.5_OPT_OFF.svg` is a different file with a different
SHA-256. The archive file is recorded as JOB-0037.

## Geometry extraction

The current style-aware v2.2 extraction was applied without bypassing its
safeguards.

- Eight of the 16 archive files were parseable by the current extractor.
- Four parseable files exactly match existing production jobs and already have
  geometry records.
- Four new jobs received version .2 geometry rows: JOB-0033, JOB-0034, JOB-0038
  and JOB-0040.
- Seven additional new jobs remain pending geometry extraction because the
  current extractor rejects group-level CSS styling.
- The remaining parseable file among the exact matches is JOB-0009's 4m34s SVG;
  its existing geometry feature record is retained.

The geometry ledger now contains 14 rows across 9 jobs. The four newly extracted jobs have `geometry_quality_status=ok`. Their path
operations are classified under the current colour rules; the `ok` status means
path syntax was supported and transforms/clipping were absent, not that every
derived metric is exact.

## Same-geometry repeat

JOB-0033 (17m52s) has the same exact ordered-path geometry fingerprint as
JOB-0016 (4m58s), although the SVG file bytes differ. They are separate machine
runs with different measured durations. The evaluator groups matching geometry
fingerprints during validation, so these must not be treated as independent
geometries.

## 200m05s black-fill reference — JOB-0034

The file is retained as a genuine production observation, not discarded as an
outlier.

- Actual runtime: 12,005 seconds.
- Total paths: 1,806.
- Total segments: 322,161.
- Black-filled paths: 1,204.
- Green vector paths: 215 (20,892.416708 mm).
- Approximate summed black-fill area: 61,545.721859 mm2.
- Black-fill path extents: 862.463 x 538.391 mm.
- Cutter bed reference: 990 x 590 mm.
- Black-fill extents therefore span about 87% of bed width and 91% of bed height.
- Approximate summed fill area is about 10.5% of bed area; this is not a fill-union
  calculation because compound holes are not subtracted.
- Overall geometry bounds: 880.920 x 557.255 mm.

## Metadata discipline

The user confirmed runtime provenance and 60W machine scope. Filename material
and OPT_ON/OFF markers remain source labels only. No material, thickness,
actual loaded LCF profile, Optim. Vectors or JcT Courbes values were inferred
from those markers. Unknown fields remain blank.

## Next audit step

Do not change estimator coefficients or refusal logic. The next geometry task is
to decide how the extractor should safely resolve group-level CSS styles, then
re-run the seven pending files with a new, explicit extraction version. Preserve
the current strict behavior until that work is complete.
