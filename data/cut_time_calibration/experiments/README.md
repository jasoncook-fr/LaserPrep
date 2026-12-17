# Controlled SVG experiments

This directory contains controlled experiments using complete SVG jobs on the laser
machine. These records are separate from the normalized colleague-workbook dataset
in `controlled_tests_master.csv`.

## Experiment index

- [BEZIER_OPTIMIZATION_01.md](BEZIER_OPTIMIZATION_01.md): original Bézier geometry
  versus 0.05 mm flattened geometry, each tested with Optim. Vectors ON and OFF.
- [BEZIER_OPTIMIZATION_01.csv](BEZIER_OPTIMIZATION_01.csv): machine-run ledger,
  with original runs cross-referenced to production job IDs.

## Recording rules

- Store actual machine execution durations in seconds.
- Keep source and derived SVG identities separate; use SHA-256 checksums.
- Record the exact machine, material, LCF profile and independent optimization toggles.
- Link baseline production observations by `job_id`; do not silently duplicate them
  as new production jobs.
- Do not use experimental variants as independent production jobs in model validation.
