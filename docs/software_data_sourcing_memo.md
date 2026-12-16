# Data Sourcing & Overlay Memo — Software Sector Live Package

**Package:** `live_student/` · **Deal as-of:** 2026-06-18 (LSRC/DLEN export) · **Curves as-of:** 2026-06-19 (FRED) · **YAS screens:** 2026-06-21
**Run:** `python project/l3_13_1_private_credit_rv_ideas.py --mode live --manifest live_student/manifest_live_student.json`
Verified to run from a fresh folder containing only `project/` + `live_student/`; deal_screen output reproduces identically.

## 1. What changed vs. the Week 7 package

The Week 7 pipeline had 10 deals with `rating_bucket`, `benchmark_id`, `doc_score`, `liquidity_score`, and
`spread_floor_bps` blank for 10 of 10, no `issuer_fundamentals.csv`, no manifest, no field dictionary, and a silent
sector-join failure (deals said "Software & Services", comparables said "Technology"), which forced every deal onto the
self-anchor fallback. All of these are now fixed: **0 nulls** in the five flagged columns (one documented exception:
NXGN `spread_floor_bps`, see §4), all four required inputs plus manifest and field dictionary are present, and **0 of 10
deals self-anchor** — every deal prices against the Technology/B comparable median (350 bps, n=152) and the ICE BofA
B index OAS (283 bps).

## 2. Rating hierarchy (one method per deal, per the course hierarchy)

- **agency (1 deal):** Inovalon — S&P issuer rating `B+ *-` on the LSRC export; coarsened B+ → B to match the
  benchmark bucket set {BB, B, CCC}; true rating preserved in `rating_notes`.
- **implied_from_metrics (9 deals):** no agency rating exists anywhere in the structure (LSRC shows NR / #N/A).
  Rule **R-RATING-1**, written down before scoring: 1L sponsor-led unitranche with margin 400–650 bps and issue
  price ≥ 96 → single-B bucket; margin ≤ 250 at ~par → BB; margin ≥ 700 or price ≤ 90 → CCC. All nine fall in the
  single-B band. This is consistent with the liquid comparable set, where the B bucket dominates (152 of 220 rows).
- No deal uses `scenario_assumption`; `missing_not_used` applies only to the NXGN floor field (§4).

## 3. Estimated overlays (issuer_fundamentals.csv) — every value carries its rule id

No vendor sells private-issuer fundamentals; these are **estimates from documented rules** anchored to observables in
the LSRC/DES export, flagged `estimation_method = estimated_overlay`:

- **R-LEV-1** leverage from margin band (≤450→4.7x, 475→5.0x, 500–525→5.3x, 550–575→5.8x, ≥600→6.0x; −0.2x when
  issue price ≥ 99.5). Inverts the course's metrics→bucket rule into a bucket-consistent leverage band.
- **R-EBITDA-1 / R-REV-1** EBITDA = tranche / leverage (unitranche = total 1L debt); revenue at the 30% software
  sector-normal EBITDA margin.
- **R-COV-1** coverage = 1 / (leverage × coupon) — cash interest coverage implied by the actual coupon.
- **R-SPON-1** sponsor tier from the actual LSRC `Sponsors` field (0.80 global large-cap: Insight, Thoma Bravo, KKR,
  EQT, Permira, General Atlantic, BC Partners, Hg, Providence; 0.70 established mid-market: Charlesbank, K1, 22C).
- **R-DOC-1** doc score = 70 base + 5 cash-pay + 5 sponsor-led → all deals 80. Uniform by construction; deal-level
  doc differentiation would require credit agreements we do not have. Stated openly rather than faked.
- **R-HEAD-1** covenant headroom 20% base, −5 when leverage ≥ 5.5x (INOV, NXGN → 15%, exactly at the gate).
- **R-LIQ-1** deal liquidity score (0–1 model scale) = 0.10 + 0.30 × pct-rank(tranche size). Note the **scale split**:
  deals carry the model's 0–1 contract scale; comparables carry the separately documented 0–100 composite
  (`liquidity_score_definition.docx`). The model consumes only the deal-level score; documented in the field dictionary.

**Upgrade path (do-not-promote note):** Inovalon and NextGen have public-parent filing history (pre-take-private);
their overlays could be upgraded to `public_parent`-anchored figures in a later pass. Not done yet — current values
remain labeled as estimates.

## 4. Screenshot → machine-readable conversion

- **YAS Yield & Spread (10 photos)** → `yas_yield_spread_transcribed.csv`: price, all-in, yield, DM, Z-DM, avg life,
  base-rate index + current index rate, margin, **Index Floor → `spread_floor_bps`** (base-rate floor, bps), PIK
  margin (0.0 for all ten — confirms Cash Pay flags), maturity, tranche size, each row with its source photo.
  **NXGN's floor field is blank on YAS** → left missing (`missing_not_used`), missingness count 1 in the dictionary.
- **DES p.16 Amortization (10 photos)** → `amortization_history_transcribed.csv`: full drawing/repayment history.
  Nine bullets; **SPIRHL is not a pure bullet** (1% repayment 2025-05-09, 99% at 2028-09-13 maturity).
- Margins and coupons in the workbook were cross-checked against the YAS DMs (all within 0.4 bps).

## 5. Joins, benchmarks, comparables

- **Sector harmonization:** deals (FI BICS L2 "Software & Services") and comparables (BCLASS "Technology") both map
  to canonical `Technology & Software`; raw labels preserved in `sector_raw`.
- **benchmark_id:** deterministic bucket map BB→BAMLH0A1HYBB, B→BAMLH0A2HYB, CCC→BAMLH0A3HYC. Benchmark bucket
  label "CCC & lower" normalized to "CCC" (raw kept). Curve date 2026-06-19 vs deal date 2026-06-18: one-day
  difference over a weekend, documented rather than hidden.
- **Comparable coverage per sector-rating bucket:** B n=152, BB n=37, CCC n=31 (pre-exclusion). All deals join B.
- **Outliers (R-OUT-1):** 28 of 220 comparable rows excluded (yield > 30% or price < 70 — distressed, stub-maturity
  quotes); preserved in `comparables_excluded.csv`. Post-exclusion Technology/B median spread: 350 bps.

## 6. Reading the result honestly

All 10 deals screen **advance**: 75–250 bps of raw pickup vs the liquid B median survives the model's expected-loss,
documentation, liquidity, and sponsor charges, and every deal passes the doc (80 ≥ 70) and headroom (≥15) gates.
Dispersion in the ranking is driven almost entirely by `market_spread_bps` (NXGN 600 ranks first, EMBURS 425 last),
because the overlays are rule-based on a homogeneous 1L sponsor-led unitranche set. That is the correct behavior of
the documented rules on this universe, not evidence of ten independently attractive credits: the binding caveat is
that doc_score and headroom come from rules, not credit agreements. The gate results should be re-read once real
covenant terms are overlaid, and the uniform advance outcome is flagged rather than presented as differentiated alpha.
