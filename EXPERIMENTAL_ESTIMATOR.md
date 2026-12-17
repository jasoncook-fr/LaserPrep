# Experimental integrated estimator

Run from the repository root:

```bash
python3 integrated_time_estimator.py --machine 60W --cut-length-mm 13676 --vector-length-mm 6869 --fill-area-mm2 550 --overhead-sec 120
```

Inputs: machine, filled-engraving speed/scan condition, filled area, cut length,
combined vector-engraving length, JcT toggle for cut-rate selection, overhead
and provisional vector seconds-per-metre.

The cut rate is derived from controlled-series data whose distance values are
explicitly flagged as suspect. The vector rate is an adjustable provisional
placeholder. The fill component is regression-calibrated but has three points
per condition. This is a test harness and must not be treated as validated
whole-job predictions or integrated into production workflow yet.


## New provisional complete-machine-cycle recordings

The colleague's workbook is now normalized under `data/machine_cycle_calibration/` and analyzed separately by `tools/analyze_machine_cycle_calibration.py`. These recordings time the **complete machine cycle**, including laser processing, head travel, machine movements and other overhead. They are not laser-on measurements.

The importer preserves the measured cells, records the currently blank conditions separately, and retains the material/colour profile values with unknown speed units. The confounded `bad distance` series are kept for reference but excluded from default summaries. Fill-test JcT is not specified and remains unknown.

This new calibration layer does **not** feed the existing `integrated_time_estimator.py` or `booking_estimator.runtime_model`. In particular, separate full-cycle cut and fill measurements cannot safely be added together because shared overhead may be counted more than once. The data must first be reconciled with production-job validation and the remaining workbook metadata before any coefficients are promoted.


## Source data and future calibration

The source datasets, current code-to-data dependencies, observation intake procedure and model-promotion policy are documented in [data/cut_time_calibration/DATA_PIPELINE.md](data/cut_time_calibration/DATA_PIPELINE.md).

Important: the controlled-test ledger currently informs the fill model and the provisional cut-rate function; the cut-rate function still selects a series whose reported distances are flagged as confounded. The production-job ledger, workbook-derived machine-cycle observations and LCF profile catalogue are not yet wired into this script. New production SVG observations should be appended through the documented intake workflow, but must not be used to silently change coefficients.
