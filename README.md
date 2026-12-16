# Systematic Relative Value in Private Credit

A reproducible screening pipeline that ranks private credit deals on relative value against liquid leveraged-loan comparables and high-yield benchmarks, applied to 36 first-lien deals across three sectors.

Team project for Prof. Michael Robbins' L3 13.1 private credit course at Columbia University (Summer 2026), by **Nandan Seth, Ben Qualls and Chenhao Liu**.

## What we built

The course provided the screening model (score weights, gates and action thresholds are pre-specified and we never changed them). Our work was everything that makes it run on real deals:

1. **Data layer.** Scripts that turn raw Bloomberg terminal exports (LSRC/DLEN deal screens, DES, FIW comparables, YAS pricing screenshots) plus FRED ICE BofA OAS curves into a validated, machine-readable package per sector.
2. **Estimation rules.** Borrower fundamentals in private credit are mostly unobservable. We wrote a documented, reproducible rule for every estimated field (rating bucket, leverage, revenue, sponsor quality and so on), and every estimated value carries an `estimated_overlay` source tag so it is never passed off as observed. See [`docs/Estimation_Rule_Specification.docx`](docs/Estimation_Rule_Specification.docx). Liquidity is a 0 to 100 composite of percentile ranks: 50% traded volume, 30% log issue size and 20% proximity to par ([`docs/liquidity_score_definition.docx`](docs/liquidity_score_definition.docx)).
3. **Field dictionaries and validation.** Each package ships with a 10-column field dictionary and a manifest, and a seven-check validator (files present, columns present, deal IDs reconcile, numeric fields parse, missing values flagged with a documented reason, and more) must pass before the model runs.
4. **Observed market marks.** Transcribed YAS prices, yields, discount margins and spread floors replace coupon-based proxies.

## Sectors screened

| Sector | Deals | As of | Top ideas |
|---|---|---|---|
| Technology & Software | 10 | 2026-06-18 | NextGen Healthcare, Inovalon, Aptean |
| Health Care | 11 | 2026-07-21 | AVG Intermediate Holdings, CareVet, INW Manufacturing |
| Transportation & Logistics | 15 | 2026-07-30 | Magnate Worldwide, PODS, Echo Global Logistics |

## Key finding

Observed market prices matter more than anything else in the data. One deal ranked first on contractual margin alone, but it was trading at 36 cents on the dollar. Once marks entered the pipeline, the pipeline's own rating rule reclassified it to CCC and the recommendation reversed from first-ranked "advance" to "pass".

![Risk-adjusted frontier, Transportation & Logistics](results/transportation-logistics/figure_02_risk_adjusted_frontier.svg)

## Repository layout

```
paper/                   the full paper (PDF and LaTeX source): methodology, results for all 36 deals, limitations
pipeline/
  build_normalized_pipeline.py    Software package builder
  build_health_care_package.py    Health Care package builder
  build_tl_package.py             Transportation & Logistics package builder
  rebuild_hc_comparables.py       rebuilds Health Care comparables from observed margins
  apply_tl_yas.py                 applies transcribed YAS marks to the T&L package
  make_data_ready.py              field dictionaries, source labels, package manifests
  validate_live_package.py        the seven-check package validator
results/<sector>/        spread ladder, risk-adjusted frontier, score decomposition, score-and-gate figures, decision memo
docs/                    estimation rule specification, liquidity score definition, per-sector data sourcing memos
```

## Data

The deal data comes from a Bloomberg terminal (plus FIW comparables), which is licensed and cannot be redistributed, so the raw exports and the per-deal data packages built from them are **not included**. The course's screening model is not ours to publish and is also not included. The pipeline scripts, data sourcing memos and estimation rules document exactly what each input is and how it was transformed.

## Authors

Nandan Seth, Ben Qualls, Chenhao Liu
