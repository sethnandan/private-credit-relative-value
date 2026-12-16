"""Data-ready hardening pass (Week 8 feedback).

1. Rebuilds field_dictionary.csv for both packages in the required 10-column schema:
   field_name, observed_or_estimated, source_file, source_system, source_field_or_function,
   as_of_date, transformation, estimation_rule, missing_value_rule, quality_flag
2. Adds row/column-level `estimated_overlay` source labels inside the data files themselves
   (issuer_fundamentals.source_label; deal_terms *_source columns for estimated fields).
3. Writes package_manifest.csv + ACTIVE_PACKAGE.md mapping every required file to the
   actual filename in this package (explicit equivalents where names differ).
"""
from __future__ import annotations

import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parent

PKGS = {
    "live_student": {
        "prefix": "", "sector": "Software", "as_of": "2026-06-18", "yas": "2026-06-21",
        "lsrc": "Software/DLEN & DES/LSRC or DLEN - software - final.xlsx",
        "comps_wb": "Software/Comparables/Comparable_Loans_Software&IT.xlsx",
        "price_note": "Issue Price (LSRC); private loans have no market quote in this export",
        "sponsor_rule": "R-SPON-1", "manifest": "manifest_live_student.json",
        "floor_missing": "1 of 10 (NXGN blank on YAS)",
    },
    "live_student_hc": {
        "prefix": "health_care_", "sector": "Health Care", "as_of": "2026-07-21", "yas": "2026-07-21",
        "lsrc": "Health Care Facilities/DLEN & DES/LSRC or DLEN - Health Care Facilities & Services - final.xlsx",
        "comps_wb": "Health Care Facilities/Comparables/Comparables_RV.xlsx",
        "price_note": "YAS market mark (Issue Price is 'NA' in the HC LSRC export)",
        "sponsor_rule": "R-SPON-2", "manifest": "manifest_live_student_hc.json",
        "floor_missing": "8 of 11 (blank on YAS)",
    },
}

MISS_SECTOR_FALLBACK = ("if no direct issuer data exists, use the documented sector/comparable "
                        "fallback stated in the estimation rule; never invent a value")
NO_MISSING = "no missing values permitted; build fails if blank"

def dict_rows(cfg):
    P = cfg["prefix"]; lsrc = cfg["lsrc"]; asof = cfg["as_of"]; yas = cfg["yas"]
    dt = f"{P}deal_terms.csv"; fu = f"{P}issuer_fundamentals.csv"
    lc = f"{P}liquid_comparables.csv"; bc = f"{P}benchmark_curves.csv"
    r = []
    def add(field, oe, sfile, ssys, sfield, ad, tr, erule, mrule, qflag):
        r.append({"field_name": field, "observed_or_estimated": oe, "source_file": sfile,
                  "source_system": ssys, "source_field_or_function": sfield, "as_of_date": ad,
                  "transformation": tr, "estimation_rule": erule, "missing_value_rule": mrule,
                  "quality_flag": qflag})
    BBG = "Bloomberg Terminal"
    # ---- deal_terms observed fields ----
    for f, src in [("deal_id", "Loan Deal Number"), ("issuer_id", "Obligor Company ID"),
                   ("deal_name", "Issuer Name"), ("market_spread_bps", "Curr Margin"),
                   ("coupon_pct", "Coupon"), ("tranche_size_usd", "Loan Tranche Size")]:
        add(f, "observed", lsrc, BBG, f"LSRC <GO> — {src}", asof, "verbatim", "n/a", NO_MISSING, "ok")
    for f, src in [("lien", "Lien / Seniority"), ("loan_id", "Loan ID"), ("figi", "FIGI"),
                   ("base_rate_index", "Base Rate Index"), ("cash_pay_flag", "PIK flag inverted")]:
        add(f, "observed", lsrc, BBG, f"DES <GO> — {src}", asof, "verbatim", "n/a", NO_MISSING, "ok")
    add("sector", "observed", lsrc, BBG, "LSRC <GO> — FI BICS Level 2", asof,
        "harmonized to canonical label shared with comparables; raw kept in sector_raw",
        "n/a", NO_MISSING, "ok")
    add("all_in_yield_pct", "observed",
        dt if P else dt, BBG,
        "LSRC Coupon (Software) / YAS Yield (Health Care)", yas,
        "verbatim; cross-checked against YAS DM to within 0.4bps", "n/a", NO_MISSING, "ok")
    add("price_pct", "observed", dt, BBG, "Issue Price or YAS Price (see price_basis column)",
        yas, cfg["price_note"], "n/a", NO_MISSING, "ok")
    add("spread_floor_bps", "observed", f"Yield & Spread photos -> {P or ''}yas transcription csv",
        BBG, "YAS <GO> — Index Floor", yas, "transcribed from screenshots (source_photo per row)",
        "n/a", f"missing_not_used when blank on YAS ({cfg['floor_missing']})", "partial_missing")
    add("avg_life_years / dm_bps / zdm_bps", "observed", "YAS transcription csv", BBG,
        "YAS <GO> — Average Life; DM; Z-DM", yas, "transcribed from screenshots", "n/a", NO_MISSING, "ok")
    add("amort_type", "observed", "Amortization transcription csv", BBG,
        "DES/YAS Amortization and Repayment History", yas,
        "bullet unless schedule shows partial repayment (SPIRHL 1%+99%)", "n/a", NO_MISSING, "ok")
    # ---- deal_terms estimated fields ----
    add("rating_bucket", "estimated (1 deal observed via agency)", dt, "estimated_overlay",
        "rule R-RATING-1; Inovalon only: S&P Issuer Rating (LSRC)", asof,
        "agency rating coarsened to BB/B/CCC where it exists",
        "assign bucket using seniority, margin level, and price: 1L unitranche margin<=250 & px>=99 -> BB; "
        "margin 400-650 & px>=96 -> B; margin>=700 or px<=90 -> CCC; method + note per deal in "
        "rating_bucket_method / rating_notes", MISS_SECTOR_FALLBACK, "estimated_overlay")
    add("benchmark_id", "derived", dt, "derived", "deterministic map from rating_bucket", "2026-06-19",
        "BB->BAMLH0A1HYBB, B->BAMLH0A2HYB, CCC->BAMLH0A3HYC", "n/a", NO_MISSING, "ok")
    add("documentation_score (doc_score)", "estimated", dt, "estimated_overlay", "rule R-DOC-1", asof,
        "0-100 scale; gate >= 70",
        "70 base for sponsored unitranche + 5 cash-pay (PIK=0 confirmed on YAS) + 5 sponsor-led; "
        "real doc terms require credit agreements (not held)", MISS_SECTOR_FALLBACK, "estimated_overlay")
    add("liquidity_score (deal)", "estimated", dt, "estimated_overlay", "rule R-LIQ-1", asof,
        "0-1 model scale (distinct from comparables 0-100 composite)",
        "0.10 + 0.30 x pct_rank(tranche size within sector cohort); private loans capped at 0.40 by construction",
        MISS_SECTOR_FALLBACK, "estimated_overlay")
    # ---- issuer_fundamentals: all estimated overlays ----
    fund = [
        ("debt_to_ebitda (leverage_bucket)", "R-LEV-1" + ("-HC" if P else ""),
         "assign leverage using sector, spread level, and seniority: margin band -> 4.7x-6.5x; "
         "minus 0.2x when priced >= 99.5 (demand signal); mirrors course leverage->bucket rule inverted"),
        ("ebitda_usd_mm (EBITDA_bucket)", "R-EBITDA-1",
         "tranche_size / debt_to_ebitda (unitranche approximates total 1L debt)"),
        ("revenue_usd_mm", "R-REV-1" + ("-HC" if P else ""),
         f"ebitda / sector-normal EBITDA margin ({'20%' if P else '30%'})"),
        ("ebitda_margin_pct", "R-REV-1" + ("-HC" if P else ""),
         f"sector-normal constant ({'20%' if P else '30%'})"),
        ("interest_coverage (interest_coverage_bucket)", "R-COV-1",
         "1 / (debt_to_ebitda x coupon) — identity on estimated leverage and observed coupon"),
        ("sponsor_quality_score", cfg["sponsor_rule"],
         ("named-sponsor tier list: global large-cap 0.80 / mid-market 0.70 / none 0.50" if not P else
          "Sponsor Led flag only (no names in HC export): Y -> 0.65, N -> 0.50")),
        ("covenant_quality_score (covenant_headroom_pct)", "R-HEAD-1",
         "20% base for sponsored unitranche with financial covenant, minus 5 when leverage >= 5.5x; gate >= 15"),
        ("free_cash_flow_margin_pct", "R-FCF-1" + ("-HC" if P else ""),
         f"sector margin - leverage x coupon x margin - capex/tax norm ({'6' if P else '8'} pts)"),
    ]
    for f, rule, txt in fund:
        add(f, "estimated", fu, "estimated_overlay", f"rule {rule}", asof,
            "estimated overlay by design — private issuers publish no fundamentals; NOT a Bloomberg field",
            txt, MISS_SECTOR_FALLBACK, "estimated_overlay")
    # ---- liquid_comparables ----
    add("comparables: spread_bps/yield_pct/price_pct", "observed", lc, BBG,
        ("FIW <GO> — Curr. Margin; Yield; Price" if not P else
         "FIW <GO> — Coupon & BVAL fields; spread via rule R-HCSPR-1 = (Coupon - TSFR1M 3.667%) x 100 "
         "because the export's 'Spread' column is a rounded yield"), asof,
        "normalized to canonical columns; outliers excluded via R-OUT-1", "n/a",
        "rows with missing BVAL fields excluded to the *_excluded file with reasons", "ok")
    add("comparables: rating_bucket", "observed (coarsened)", lc, BBG,
        "FIW <GO> — Moody's Rating (primary) / S&P Rating (fallback)", asof,
        "coarsened Caa->CCC, Ba->BB, B->B, Baa+->BBB/IG", "n/a",
        "unrated rows excluded from the model file", "ok")
    add("comparables: liquidity_score", "estimated", lc, "estimated_overlay",
        ("documented 0-100 composite: 50% LQA Daily Vol, 30% log Amount/Issue, 20% price proximity"
         if not P else "rule R-HCLIQ-1 reduced form: price-proximity component only (LQA/size absent)"),
        asof, "0-100 scale; not consumed by the model (deal-level 0-1 score is)", "see source_field",
        "median rank substituted for missing components (Software composite only)", "estimated_overlay")
    # ---- benchmark_curves ----
    add("benchmark_spread_bps / benchmark_yield_pct", "observed", bc, "FRED (non-Bloomberg)",
        "BAMLH0A1HYBB / BAMLH0A2HYB / BAMLH0A3HYC (ICE BofA OAS + yield)", "2026-06-19",
        ("one-day lag vs deal as-of (weekend); documented" if not P else
         "ONE-MONTH lag vs HC deal as-of; documented; refresh on next pull"), "n/a", NO_MISSING,
        "ok" if not P else "stale_date_documented")
    add("valuation_features (table)", "derived", "(derived in-model)", "model",
        "derive_valuation_features() in l3_13_1_private_credit_rv_ideas.py", asof,
        "documented reason: derived from the four input tables; intentionally not supplied as a file",
        "fair spread = benchmark anchor + 0.35x(comp ref - anchor) + leverage/coverage/sponsor/covenant/"
        "liquidity adjustments (see code)", "n/a", "ok")
    return pd.DataFrame(r)


def manifest_rows(pkg, cfg):
    P = cfg["prefix"]
    rows = [
        ("deal_terms.csv", f"{P}deal_terms.csv", "model input"),
        ("issuer_fundamentals.csv / estimated_credit_overlays.csv", f"{P}issuer_fundamentals.csv",
         "model input — ALL rows are estimated overlays (source_label column = estimated_overlay)"),
        ("liquid_comparables.csv", f"{P}liquid_comparables.csv", "model input"),
        ("benchmark_curves.csv", f"{P}benchmark_curves.csv", "model input"),
        ("field_dictionary.csv", f"{P}field_dictionary.csv" if P else "field_dictionary.csv",
         "10-column schema per Week 8 feedback"),
        ("manifest (model entry point)", cfg["manifest"], "run: --mode live --manifest <this file>"),
        ("validation_report", "validation_report.md (+ outputs/tables/validation_checks.csv from the model run)",
         "package-level 7-check report + in-model checks"),
        ("deal_screen output", "outputs/tables/deal_screen.csv", "model output"),
        ("decision memo", "outputs/notes/decision_memo.md", "model output (Live Path Status section)"),
        ("screenshot transcriptions", f"{P if P else ''}yas_yield_spread_transcribed.csv; "
         f"{P if P else ''}amortization_history_transcribed.csv"
         if not P else "hc_yas_yield_spread_transcribed.csv; hc_amortization_history_transcribed.csv",
         "provenance for photo-sourced fields"),
        ("excluded comparables audit", f"{P}comparables_excluded.csv", "R-OUT-1 + missing-field rows, with reasons"),
    ]
    return pd.DataFrame(rows, columns=["required_file", "actual_file_in_this_package", "notes"])


for pkg, cfg in PKGS.items():
    out = ROOT / pkg
    P = cfg["prefix"]
    # 1) field dictionary in required schema
    dict_rows(cfg).to_csv(out / (f"{P}field_dictionary.csv" if P else "field_dictionary.csv"), index=False)
    # 2) row/column-level estimated_overlay labels
    fu = pd.read_csv(out / f"{P}issuer_fundamentals.csv")
    fu = fu.rename(columns={"estimation_method": "source_label"})
    fu["source_label"] = "estimated_overlay"
    fu.to_csv(out / f"{P}issuer_fundamentals.csv", index=False)
    dt = pd.read_csv(out / f"{P}deal_terms.csv")
    dt["doc_score_source"] = "estimated_overlay"
    dt["liquidity_score_source"] = "estimated_overlay"
    dt["rating_bucket_source"] = ["agency_sp_coarsened" if m == "agency" else "estimated_overlay"
                                    for m in dt["rating_bucket_method"]]
    dt.to_csv(out / f"{P}deal_terms.csv", index=False)
    # 3) package manifest + active marker
    manifest_rows(pkg, cfg).to_csv(out / "package_manifest.csv", index=False)
    (out / "ACTIVE_PACKAGE.md").write_text(f"""# ACTIVE DATA PACKAGE — {cfg['sector']}

This folder (`{pkg}/`) is the **active live path** for the {cfg['sector']} sector.

- Run: `python project/l3_13_1_private_credit_rv_ideas.py --mode live --manifest {pkg}/{cfg['manifest']}`
- File equivalences: see `package_manifest.csv` in this folder.
- Issuer fundamentals are **estimated overlays by design** (`source_label = estimated_overlay` on every
  row); estimation rules are stated per field in the field dictionary. They are NOT observed issuer
  disclosures and Bloomberg did NOT supply them.
- Stale predecessors (the header-only root pipeline CSVs with blank rating/benchmark/doc/liquidity
  columns) are quarantined under `Bloomberg Data/Pipeline/_stale_quarantined/` and must not be used.
- Package-level validation: `validation_report.md` here; in-model checks: `outputs/tables/validation_checks.csv`.
""")
print("data-ready hardening applied to both packages")
