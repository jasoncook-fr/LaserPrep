# Experiment SAME-GEOMETRY-OPT-001 — vector optimization on identical SVG geometry

**Status:** completed observation; controlled comparison  
**Reported date:** 2026-12-17  
**Machine:** 60W CO2 laser  
**Material:** Carton bois, 1 mm  
**LCF profile:** Carton bois 1mm (same profile for both runs; exact profile filename should be retained with the machine's profile archive)  
**Timing basis:** actual machine execution, as recorded in the source job filenames / calibration observations

## Question

What is the runtime difference between Optim. Vectors ON and OFF when the same SVG cutting geometry is run with the same machine and material profile?

## Files and identity

| Setting | SVG filename | SHA-256 |
|---|---|---|
| Optim. Vectors ON | `4m58s_60W_CB-1mm_OPT_ON.svg` | `590770615568e6523985a8968995e83169f8501fddf7e09c83716119c19a4745` |
| Optim. Vectors OFF | `17m52s_60W_CB-1mm_OPT-OFF.svg` | `4d1d1603762a3add25e82a67f6ec4898418e24e5ca5bdaa320a24a00ffdebeb0` |

The SHA-256 hashes differ, so the SVG files are not byte-identical. Direct SVG content comparison found:

- 96 path elements in each file.
- The paths occur in the same order.
- All 96 path `d` attributes match exactly.
- Path attributes and styling match.
- Document dimensions match (1000 × 600 mm).
- The differences are confined to Inkscape/document metadata and named-view state (including document name, viewport position and window state).

Therefore, the files have **identical recorded vector path geometry**, although they are not byte-identical SVG documents. No canonical geometry fingerprint has been generated; the evidence is the direct comparison of path data and path attributes.

## Machine settings

The operator confirmed that both runs used the same **60W Carton bois 1mm LCF profile**, with no changes to power, speed or PPI. The intended independent setting is Optim. Vectors:

- RUN-01: Optim. Vectors ON
- RUN-02: Optim. Vectors OFF

The two source SVGs were not modified or merged.

## Results

| Run | Optim. Vectors | Actual runtime | Seconds | SVG |
|---|---|---:|---:|---|
| RUN-01 | ON | **4m58s** | 298 | `4m58s_60W_CB-1mm_OPT_ON.svg` |
| RUN-02 | OFF | **17m52s** | 1,072 | `17m52s_60W_CB-1mm_OPT-OFF.svg` |

## Direct comparison

- OFF minus ON: **774 s** (12m54s).
- OFF / ON runtime ratio: **3.60×**.
- Runtime reduction with ON relative to OFF: **72.2%**.

## Interpretation and limits

This is a strong within-geometry comparison: the SVG path geometry, machine, material profile, power, speed and PPI were held constant according to direct file comparison and operator confirmation; Optim. Vectors was the stated differing setting.

The observation shows a very large optimization effect for this particular geometry and 60W Carton bois 1mm profile. It does **not** establish a universal 3.60× runtime ratio or a general correction coefficient. It is a single pair of machine runs, with no repeat runs to estimate normal execution variability.

The different file hashes must not be interpreted as different cutting geometry: the compared path data and path attributes are identical, while document/viewport metadata differs.

## Validation and data-handling implications

- Assign both observations to the same geometry group: `SAME-GEOMETRY-OPT-001`.
- Grouped cross-validation must keep both observations together in the same held-out fold; neither may appear in training when the other is in testing.
- Keep this pair available for a dedicated analysis of the Optim. Vectors effect.
- Do not silently add either row as an independent geometry to production calibration, and do not use this pair to fit a universal optimization multiplier.
- Preserve both original SVG files and their distinct SHA-256 hashes.

## Provenance caveat

The operator confirmed the common profile and unchanged power, speed and PPI. The exact profile filename and independent machine-run log/reference IDs were not supplied in this record; add them if recovered. The runtime values are transcribed from the filenames and the current experiment record, and should be linked to stable production job IDs only after checking the production ledger.
