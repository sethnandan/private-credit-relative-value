# Decision Memo

Mode: `live`

Pack label: `licensed`

## Top Screen

| Rank | Deal | Action | RV score | RV gap (bps) | Pickup (bps) |
| --- | --- | --- | ---: | ---: | ---: |
| 1 | Imperative Worldwide LLC (Magnate Worldwide) | advance | 162.86 | 220.6 | 300.0 |
| 2 | PODS LLC | advance | 101.84 | 136.2 | 200.0 |
| 3 | Echo Global Logistics Inc | advance | 101.75 | 136.0 | 200.0 |

## Why The Ranking Looks This Way

- Top advance idea: `BF384820` with `221` bps of gap to fair spread.
- Highest-scoring gated deal: None.

## Workflow Notes

- T&L package: red2 LSRC workbook + salvaged margins from the comparables export; YAS floors/prices/yields/DMs observed for all 15 deals (tl_yas_transcription.csv, 2026-08-09).
- STGWAR and ODLOTE reclassified to CCC at observed market price (R-RATING-1-TL); CCC anchor = ICE BofA CCC index OAS (R-CCC-ANCHOR-TL).
- Remaining known gap: comparables re-export (margins-only salvage; documented in field dictionary). All estimates labeled estimated_overlay.

## Live Path Status

- ACTIVE: this run used the live student data package referenced by the manifest above; no stale root pipeline files were read.
- Issuer fundamentals are estimated overlays by design (source label `estimated_overlay`); rules are documented per field in the package field dictionary.
- Validation status for this package is recorded in `validation_report.md` alongside `tables/validation_checks.csv`.

## Non-Goals

- No raw vendor rows are committed.
- No new shared private-credit tables are introduced in this first build.
