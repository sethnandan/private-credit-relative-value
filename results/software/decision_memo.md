# Decision Memo

Mode: `live`

Pack label: `licensed`

## Top Screen

| Rank | Deal | Action | RV score | RV gap (bps) | Pickup (bps) |
| --- | --- | --- | ---: | ---: | ---: |
| 1 | NextGen Healthcare Inc | advance | 150.44 | 221.9 | 250.0 |
| 2 | Inovalon Holdings Inc | advance | 135.66 | 202.6 | 225.0 |
| 3 | Aptean Inc | advance | 109.94 | 168.5 | 175.0 |

## Why The Ranking Looks This Way

- Top advance idea: `BF442170` with `222` bps of gap to fair spread.
- Highest-scoring gated deal: None.

## Workflow Notes

- Software sector live package built from LSRC/DLEN + DES workbook, FIW comparables,
- FRED ICE BofA curves, YAS + DES-amortization screenshot transcriptions, and
- documented internal overlays (rules R-* in field_dictionary.csv).
- valuation_features intentionally omitted: derived by the model (documented).

## Live Path Status

- ACTIVE: this run used the live student data package referenced by the manifest above; no stale root pipeline files were read.
- Issuer fundamentals are estimated overlays by design (source label `estimated_overlay`); rules are documented per field in the package field dictionary.
- Validation status for this package is recorded in `validation_report.md` alongside `tables/validation_checks.csv`.

## Non-Goals

- No raw vendor rows are committed.
- No new shared private-credit tables are introduced in this first build.
