# Data Sourcing & Overlay Memo — Health Care Add-On Package

**Package:** `live_student_hc/` · **Deal as-of:** 2026-07-21 (YAS screens + FIW comparables pull) · **Curves as-of:** 2026-06-19 (FRED)
**Run:** `python project/l3_13_1_private_credit_rv_ideas.py --mode live --manifest live_student_hc/manifest_live_student_hc.json`
Verified to run from a fresh folder; deal_screen reproduces identically. All 6 validation checks pass; 0 of 11 deals self-anchor.

## 1. What this package contains

The Health Care normalized add-on requested in the Week 7 feedback: `health_care_deal_terms.csv` (11 deals),
`health_care_issuer_fundamentals.csv`, `health_care_liquid_comparables.csv` (normalized from Comparables_RV.xlsx),
`health_care_benchmark_curves.csv`, field dictionary, manifest, screenshot transcriptions, and live-run outputs.
Rules shared with the Software package keep their ids (R-RATING-1, R-EBITDA-1, R-COV-1, R-HEAD-1, R-LIQ-1, R-OUT-1);
sector adaptations carry an `-HC` suffix and are documented in the field dictionary.

## 2. Where Health Care differs from Software — and why it matters

- **No agency ratings at all.** Every deal is NR/#N/A in the LSRC export, so all 11 buckets are
  `implied_from_metrics` under R-RATING-1. Ten fall in the single-B band; **VECLRE (margin 750bps) crosses the
  ≥700bps line and buckets CCC** — the first deal in either sector to leave the B bucket.
- **Real market prices exist.** The HC LSRC export has no Issue Price (all "NA"), but the YAS screens carry real
  below-par marks (GTIV 98.007, VECLRE and PABIIN 98.50). `price_pct` therefore uses the YAS mark, and the
  `price_basis` column states this explicitly — a deliberate basis difference vs Software (issue price), documented
  rather than blended.
- **Mostly unsponsored.** Only AVINHO is sponsor-led. With no sponsor names in the export, R-SPON-2 assigns
  0.65 (led) / 0.50 (not led) — more conservative than Software's named-sponsor tiers, and it shows up as smaller
  sponsor uplifts in the score.
- **Floors are sparse but meaningful where present:** AVINHO 100bps, CARVET 200bps, PREHEA 80bps from YAS;
  blank on screen for the other 8 → `missing_not_used` (missingness count 8 in the dictionary).
- **Smaller tranches** ($79mm–$428mm vs $350mm–$2.3bn in Software) → lower deal liquidity scores under the same
  R-LIQ-1 rule, i.e. bigger liquidity haircuts. Correct direction, same written rule.

## 3. The comparables workbook needed real repair (the feedback's point in action)

`Comparables_RV.xlsx` (FIW export, 1,824 rows) had three traps, each handled and documented:

1. **Its "Spread" column is not a spread** — it is the BVAL yield rounded to one decimal. Using it as bps would have
   been off by two orders of magnitude. R-HCSPR-1 derives the margin-basis spread instead:
   (Coupon − TSFR1M 3.667%) × 100, matching the deals' Curr-Margin basis.
2. **Rating-group header rows** ("B1 (11)", "Baa3 (5)") interleave the data and would have polluted any groupby;
   they are stripped by keying on a non-null Security ID.
3. **Sparse BVAL coverage:** only 102 of 1,809 member rows carry a usable coupon, price, and rating together.
   The other 1,707 are preserved in `health_care_comparables_excluded.csv` with an exclusion reason
   (1,701 missing-field, 6 outlier under R-OUT-1). Stated openly: the usable HC comparable set is
   B n=70 (median 379bps), BB n=17, CCC n=10 (median 478bps) — thinner than Software's, especially CCC.

## 4. Reading the result honestly

10 of 11 deals advance with 71–221bps of pickup over the B comparable median (379bps). The interesting one is
**VECLRE: recommended action = pass, rv_score −9.8.** As a CCC credit it is measured against the CCC comparable
median (478bps) and the ICE BofA CCC index (947bps): its 750bps margin is 272bps above CCC comps but **197bps
below the CCC index**, and the model's expected-loss and liquidity charges at CCC-implied leverage (6.5x) erase the
comp pickup. The screen is doing exactly what the professor asked the pipeline to make possible: the widest-margin
loan in the book is the one flagged, because wide spread is not the same thing as good relative value.

Caveats that carry over from Software: doc_score and covenant headroom are rule-based (not from credit agreements),
fundamentals are estimated overlays (R-*-HC rules), and the one-month benchmark-curve lag (06-19 curves vs 07-21
deals) is a known limitation to refresh on the next FRED pull. The single-CCC bucket rests on one rule threshold;
if VECLRE's true quality is strong-B, it would instead rank first among advances — worth one line of discussion in
class, since it shows how bucket assignment drives the answer.
