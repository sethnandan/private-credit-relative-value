# Decision Memo

Mode: `live`

Pack label: `licensed`

## Top Screen

| Rank | Deal | Action | RV score | RV gap (bps) | Pickup (bps) |
| --- | --- | --- | ---: | ---: | ---: |
| 1 | AVG Intermediate Holdings LLC | advance | 142.58 | 218.4 | 225.0 |
| 2 | CareVet LLC | advance | 132.38 | 200.8 | 225.0 |
| 3 | INW Manufacturing LLC | advance | 114.98 | 175.8 | 200.0 |

## Why The Ranking Looks This Way

- Top advance idea: `BF359309` with `218` bps of gap to fair spread.
- Highest-scoring gated deal: None.

## Workflow Notes

- Health Care add-on: LSRC/DLEN + DES workbook, FIW comparables (normalized via R-HCSPR-1),
- FRED ICE BofA curves (one-month lag documented), YAS + amortization screenshot transcriptions,
- documented overlays (R-*-HC rules in health_care_field_dictionary.csv).
- valuation_features intentionally omitted: derived by the model (documented).

## Live Path Status

- ACTIVE: this run used the live student data package referenced by the manifest above; no stale root pipeline files were read.
- Issuer fundamentals are estimated overlays by design (source label `estimated_overlay`); rules are documented per field in the package field dictionary.
- Validation status for this package is recorded in `validation_report.md` alongside `tables/validation_checks.csv`.

## Non-Goals

- No raw vendor rows are committed.
- No new shared private-credit tables are introduced in this first build.
