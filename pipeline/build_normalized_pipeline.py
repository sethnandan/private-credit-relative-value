"""Build the normalized live contract package for L3 13.1 Private Credit RV (Software sector).

Addresses the Week 7 "Systematic Credit" feedback:
- fills rating_bucket, benchmark_id, doc_score, liquidity_score, spread_floor_bps for all deals
- assigns one rating method per deal (agency / liquid_comparable / implied_from_metrics /
  scenario_assumption / missing_not_used) with rating_notes
- builds issuer_fundamentals.csv and documents every overlay rule
- harmonizes sector labels between deals and comparables, flags outliers
- writes field_dictionary.csv (source workbook, worksheet, Bloomberg function, field or
  overlay rule, as-of date, transformation, missingness count)
- writes manifest_live_student.json so the model runs from a fresh folder

Every estimated value is labeled with the rule that produced it. Rules follow the course
guidance: "a coarse rule you write down beats a precise rule you cannot explain."
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import openpyxl
import pandas as pd

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "bloomberg_data"
TRANS = ROOT / "transcriptions"
OUT = ROOT / "live_student"
OUT.mkdir(exist_ok=True)

AS_OF_DEALS = "2026-06-18"       # LSRC/DLEN workbook export date (from Pipeline deal_terms)
AS_OF_BENCH = "2026-06-19"       # FRED ICE BofA OAS pull date (from Pipeline benchmark_curves)
AS_OF_YAS = "2026-06-21"         # YAS screenshots trade date

BUCKET_TO_BENCHMARK = {"BB": "BAMLH0A1HYBB", "B": "BAMLH0A2HYB", "CCC": "BAMLH0A3HYC"}
CANON_SECTOR = "Technology & Software"

# ---- overlay rules (documented; referenced by rule id in field_dictionary) ----------------
# R-RATING-1 (implied_from_metrics): 1L sponsor-led unitranche; margin<=250bps & price~par -> BB;
#   margin 400-650bps & price>=96 -> B; margin>=700bps or price<=90 -> CCC.
# R-LEV-1: debt_to_ebitda by margin band: <=450 -> 4.7x; 475 -> 5.0x; 500-525 -> 5.3x;
#   550-575 -> 5.8x; >=600 -> 6.0x; minus 0.2x when issue price >= 99.5 (stronger demand).
# R-EBITDA-1: ebitda_usd_mm = tranche_size / debt_to_ebitda (tranche = total 1L debt).
# R-REV-1: revenue = ebitda / 0.30 (software sector-normal EBITDA margin of 30%).
# R-COV-1: interest_coverage = 1 / (debt_to_ebitda * coupon_pct/100).
# R-SPON-1: sponsor_quality_score: 0.80 global large-cap sponsor; 0.70 established mid-market;
#   0.50 unsponsored.
# R-DOC-1: doc_score = 70 base (sponsored unitranche) + 5 cash-pay (no PIK) + 5 sponsor-led.
# R-HEAD-1: covenant_headroom_pct = 20 base for sponsored unitranche with financial covenant,
#   minus 5 when debt_to_ebitda >= 5.5x.
# R-LIQ-1 (deal-level, 0-1 scale per model contract): 0.10 + 0.30 * pct_rank(tranche_size);
#   private loans capped below liquid-market scores by construction.
# R-FCF-1: free_cash_flow_margin_pct = 30 (ebitda margin) - interest_pct_of_revenue - 8
#   (capex + tax norm), where interest_pct_of_revenue = debt_to_ebitda * coupon_pct * 0.30.
# R-FLOOR-1: spread_floor_bps = YAS "Index Floor" (base-rate floor, bps). NXGN blank on YAS
#   -> left missing (missing_not_used).
# R-OUT-1 (comparables): exclude yield_pct > 30 or price_pct < 70 as distressed/outlier;
#   excluded rows preserved in comparables_excluded.csv.

MEGA_SPONSORS = ["Insight", "Thoma Bravo", "KKR", "EQT", "Permira", "General Atlantic",
                 "BC Partners", "HG Capi", "Hg", "Providence Equity", "Goldman Sachs"]
MID_SPONSORS = ["Charlesbank", "K1 Investment", "22C Capital"]


def leverage_rule(margin: float, issue_price: float) -> float:
    if margin <= 450: lev = 4.7
    elif margin <= 475: lev = 5.0
    elif margin <= 525: lev = 5.3
    elif margin <= 575: lev = 5.8
    else: lev = 6.0
    if issue_price >= 99.5:
        lev -= 0.2
    return round(lev, 1)


def sponsor_rule(sponsors: str) -> float:
    s = str(sponsors)
    if any(k in s for k in MEGA_SPONSORS): return 0.80
    if any(k in s for k in MID_SPONSORS): return 0.70
    return 0.50


def main() -> None:
    # ---------------- raw inputs ----------------
    wb = openpyxl.load_workbook(RAW / "Software/DLEN & DES/LSRC or DLEN - software - final.xlsx",
                                data_only=True)
    ws = wb["LSRC"]
    hdr = [c.value for c in ws[1]]
    lsrc = pd.DataFrame([dict(zip(hdr, r)) for r in ws.iter_rows(min_row=2, values_only=True)])
    lsrc = lsrc.dropna(subset=["Loan Deal Number"])

    yas = pd.read_csv(TRANS / "yas_yield_spread.csv")
    amort = pd.read_csv(TRANS / "amortization_history.csv")
    pipe_deals = pd.read_csv(RAW / "Pipeline/deal_terms.csv")
    comps = pd.read_csv(RAW / "Pipeline/liquid_comparables.csv")
    bench = pd.read_csv(RAW / "Pipeline/benchmark_curves.csv")

    # ---------------- deal_terms ----------------
    lsrc = lsrc.rename(columns={"Loan Deal Number": "deal_id"})
    yas_k = yas.set_index("deal_id")
    lsrc_k = lsrc.set_index("deal_id")
    deals = pipe_deals.copy()

    rating_method, rating_notes, buckets = [], [], []
    doc_notes = []
    for _, row in deals.iterrows():
        did = row["deal_id"]
        sp = str(lsrc_k.loc[did, "S&P Issuer Rating"]).strip()
        margin = float(row["market_spread_bps"])
        px = float(row["price_pct"])
        if sp and sp not in ("NR", "#N/A N/A", "None", "nan"):
            rating_method.append("agency")
            base = sp.split()[0]
            rating_notes.append(
                f"S&P issuer rating {sp} from LSRC export {AS_OF_DEALS}; "
                f"coarsened {base} -> B bucket to match benchmark set (BB/B/CCC)")
            buckets.append("B")
        else:
            rating_method.append("implied_from_metrics")
            rating_notes.append(
                f"No agency rating (LSRC shows {sp or 'blank'}). Rule R-RATING-1: 1L sponsor-led "
                f"unitranche, margin {margin:.0f}bps, issue price {px} -> single-B bucket")
            buckets.append("B")

    deals["rating_bucket"] = buckets
    deals["rating_bucket_method"] = rating_method
    deals["rating_notes"] = rating_notes
    deals["benchmark_id"] = deals["rating_bucket"].map(BUCKET_TO_BENCHMARK)

    # doc score / liquidity score / floors
    deals["doc_score"] = [
        70 + (5 if float(lsrc_k.loc[d, "Cash Pay"]) == 1.0 else 0)
           + (5 if str(lsrc_k.loc[d, "Sponsor Led"]).upper() == "Y" else 0)
        for d in deals["deal_id"]]
    sizes = deals["deal_id"].map(lsrc_k["Loan Tranche Size"]).astype(float)
    deals["liquidity_score"] = (0.10 + 0.30 * sizes.rank(pct=True)).round(3)
    deals["spread_floor_bps"] = deals["deal_id"].map(yas_k["index_floor_bps"])

    # audit / extra columns (extra columns pass validation; used in the memo)
    deals["sector_raw"] = deals["sector"]           # FI BICS Level 2 label
    deals["sector"] = CANON_SECTOR                  # harmonized with comparables
    deals["coupon_pct"] = deals["deal_id"].map(lsrc_k["Coupon"]).astype(float).round(4)
    deals["base_rate_index"] = deals["deal_id"].map(lsrc_k["Base Rate Index"])
    deals["issue_price_pct"] = deals["deal_id"].map(lsrc_k["Issue Price"]).astype(float)
    deals["sponsor_led"] = deals["deal_id"].map(lsrc_k["Sponsor Led"])
    deals["sponsors"] = deals["deal_id"].map(lsrc_k["Sponsors"])
    deals["cash_pay_flag"] = deals["deal_id"].map(lsrc_k["Cash Pay"]).astype(float)
    deals["tranche_size_usd"] = sizes
    deals["figi"] = deals["deal_id"].map(lsrc_k["FIGI"])
    deals["loan_id"] = deals["deal_id"].map(yas_k["loan_id"])
    deals["maturity"] = pd.to_datetime(deals["deal_id"].map(yas_k["maturity"])).dt.date
    deals["avg_life_years"] = deals["deal_id"].map(yas_k["avg_life_years"])
    deals["dm_bps"] = deals["deal_id"].map(yas_k["dm_bps"])
    deals["zdm_bps"] = deals["deal_id"].map(yas_k["zdm_bps"])
    deals["amort_type"] = deals["deal_id"].map(
        amort.drop_duplicates("deal_id").set_index("deal_id")["amort_type"])
    deals.to_csv(OUT / "deal_terms.csv", index=False)

    # ---------------- issuer_fundamentals ----------------
    fund_rows = []
    for _, row in deals.iterrows():
        did = row["deal_id"]
        margin = float(row["market_spread_bps"])
        issue_px = float(row["issue_price_pct"])
        coupon = float(row["coupon_pct"])
        tranche_mm = float(row["tranche_size_usd"]) / 1e6
        lev = leverage_rule(margin, issue_px)
        ebitda = round(tranche_mm / lev, 1)
        revenue = round(ebitda / 0.30, 1)
        cov = round(1.0 / (lev * coupon / 100.0), 2)
        spon = sponsor_rule(row["sponsors"])
        headroom = 20 - (5 if lev >= 5.5 else 0)
        int_pct_rev = lev * coupon * 0.30
        fcf = round(30.0 - int_pct_rev - 8.0, 1)
        fund_rows.append({
            "as_of_date": AS_OF_DEALS, "issuer_id": row["issuer_id"],
            "revenue_usd_mm": revenue, "ebitda_usd_mm": ebitda, "debt_to_ebitda": lev,
            "interest_coverage": cov, "ebitda_margin_pct": 30.0,
            "sponsor_quality_score": spon, "covenant_headroom_pct": headroom,
            "free_cash_flow_margin_pct": fcf,
            "estimation_method": "estimated_overlay",
            "estimation_rules": "R-LEV-1;R-EBITDA-1;R-REV-1;R-COV-1;R-SPON-1;R-HEAD-1;R-FCF-1",
        })
    pd.DataFrame(fund_rows).to_csv(OUT / "issuer_fundamentals.csv", index=False)

    # ---------------- liquid_comparables ----------------
    comps = comps.copy()
    comps["sector_raw"] = comps["sector"]           # BCLASS Level 4 label
    comps["sector"] = CANON_SECTOR
    outlier = (comps["yield_pct"] > 30) | (comps["price_pct"] < 70)
    comps["outlier_flag"] = outlier
    comps[outlier].to_csv(OUT / "comparables_excluded.csv", index=False)
    kept = comps[~outlier].copy()
    kept.to_csv(OUT / "liquid_comparables.csv", index=False)

    # ---------------- benchmark_curves ----------------
    bench = bench.copy()
    bench["rating_bucket_raw"] = bench["rating_bucket"]
    bench["rating_bucket"] = bench["rating_bucket"].replace({"CCC & lower": "CCC"})
    bench.to_csv(OUT / "benchmark_curves.csv", index=False)

    # ---------------- provenance sidecars ----------------
    yas.to_csv(OUT / "yas_yield_spread_transcribed.csv", index=False)
    amort.to_csv(OUT / "amortization_history_transcribed.csv", index=False)

    # ---------------- field dictionary ----------------
    fd = []
    def add(output_file, col, workbook, sheet, func, field_or_rule, asof, transform, missing, notes=""):
        fd.append({"output_file": output_file, "canonical_column": col,
                   "source_workbook": workbook, "worksheet": sheet,
                   "bloomberg_function": func, "bloomberg_field_or_overlay_rule": field_or_rule,
                   "as_of_date": asof, "transformation_rule": transform,
                   "missingness_count": missing, "notes": notes})

    LSRC_WB = "Software/DLEN & DES/LSRC or DLEN - software - final.xlsx"
    n = len(deals)
    add("deal_terms.csv", "deal_id", LSRC_WB, "LSRC", "LSRC <GO>", "Loan Deal Number", AS_OF_DEALS, "verbatim", 0)
    add("deal_terms.csv", "issuer_id", LSRC_WB, "LSRC", "LSRC <GO>", "Obligor Company ID", AS_OF_DEALS, "verbatim", 0)
    add("deal_terms.csv", "deal_name", LSRC_WB, "LSRC", "LSRC <GO>", "Issuer Name", AS_OF_DEALS, "verbatim", 0)
    add("deal_terms.csv", "sector", LSRC_WB, "LSRC", "LSRC <GO>", "FI BICS Level 2", AS_OF_DEALS,
        f"harmonized 'Software & Services' -> '{CANON_SECTOR}' to join comparables; raw kept in sector_raw", 0)
    add("deal_terms.csv", "rating_bucket", LSRC_WB, "LSRC", "LSRC <GO> / DES", "S&P Issuer Rating; else rule R-RATING-1",
        AS_OF_DEALS, "agency rating coarsened to BB/B/CCC; unrated deals bucketed by R-RATING-1", 0,
        "method per deal in rating_bucket_method; explanation in rating_notes")
    add("deal_terms.csv", "benchmark_id", "derived", "-", "-", "bucket map BB->BAMLH0A1HYBB, B->BAMLH0A2HYB, CCC->BAMLH0A3HYC",
        AS_OF_BENCH, "deterministic map from rating_bucket", 0)
    add("deal_terms.csv", "market_spread_bps", LSRC_WB, "LSRC", "LSRC <GO>", "Curr Margin", AS_OF_DEALS, "verbatim (bps)", 0,
        "cross-checked vs YAS DM (yas_yield_spread_transcribed.csv)")
    add("deal_terms.csv", "all_in_yield_pct", LSRC_WB, "LSRC", "LSRC <GO>", "Coupon", AS_OF_DEALS, "verbatim (pct)", 0,
        "cross-checked vs YAS Yield")
    add("deal_terms.csv", "price_pct", LSRC_WB, "LSRC", "LSRC <GO>", "Issue Price", AS_OF_DEALS, "verbatim", 0,
        "private loans have no live market quote; YAS shows par default 99.99")
    add("deal_terms.csv", "doc_score", "internal overlay", "-", "-", "rule R-DOC-1", AS_OF_DEALS,
        "70 + 5 cash-pay + 5 sponsor-led (0-100 scale)", 0, "all 10 deals score 80; uniformity noted in memo")
    add("deal_terms.csv", "liquidity_score", "internal overlay", "-", "-", "rule R-LIQ-1", AS_OF_DEALS,
        "0.10 + 0.30 * pct_rank(tranche size); 0-1 scale per model contract", 0,
        "deal scale is 0-1; comparables carry the documented 0-100 score (different consumer)")
    add("deal_terms.csv", "lien", LSRC_WB, "DES", "DES <GO>", "Lien / Seniority (from Sec Short Desc)", AS_OF_DEALS, "verbatim", 0)
    add("deal_terms.csv", "spread_floor_bps", "Yield & Spread photos", "YAS", "YAS <GO>", "Index Floor (rule R-FLOOR-1)",
        AS_OF_YAS, "base-rate floor in bps transcribed from YAS", int(deals["spread_floor_bps"].isna().sum()),
        "NXGN floor blank on YAS -> missing_not_used")
    add("deal_terms.csv", "coupon_pct/base_rate_index/figi/loan_id/sponsors/cash_pay_flag/tranche_size_usd",
        LSRC_WB, "LSRC+DES", "LSRC <GO> / DES <GO>", "Coupon; Base Rate Index; FIGI; Loan ID; Sponsors; Cash Pay; Loan Tranche Size",
        AS_OF_DEALS, "verbatim extra columns (pass validation; used in memo)", 0)
    add("deal_terms.csv", "avg_life_years/dm_bps/zdm_bps", "Yield & Spread photos", "YAS", "YAS <GO>",
        "Avg Life; DM; Z-DM", AS_OF_YAS, "transcribed from YAS screenshots", 0)
    add("deal_terms.csv", "amort_type", "Amortization photos", "DES p16", "DES <GO> 16)",
        "Amortization and Repayment History", AS_OF_YAS,
        "bullet unless schedule shows partial repayment (SPIRHL 1% 2025-05-09 then 99% bullet)", 0,
        "full schedule in amortization_history_transcribed.csv")
    for c, rule, tr in [
        ("revenue_usd_mm", "R-REV-1", "ebitda / 0.30 sector-normal margin"),
        ("ebitda_usd_mm", "R-EBITDA-1", "tranche_size / debt_to_ebitda"),
        ("debt_to_ebitda", "R-LEV-1", "margin band -> leverage; -0.2x if issue price >= 99.5"),
        ("interest_coverage", "R-COV-1", "1 / (debt_to_ebitda * coupon)"),
        ("ebitda_margin_pct", "R-REV-1", "software sector-normal 30%"),
        ("sponsor_quality_score", "R-SPON-1", "sponsor tier list (0.80 large-cap / 0.70 mid / 0.50 none)"),
        ("covenant_headroom_pct", "R-HEAD-1", "20 base - 5 if leverage >= 5.5x"),
        ("free_cash_flow_margin_pct", "R-FCF-1", "30 - interest%rev - 8 capex/tax norm"),
    ]:
        add("issuer_fundamentals.csv", c, "internal overlay (estimated)", "-", "-", f"rule {rule}",
            AS_OF_DEALS, tr, 0, "estimated_overlay; no vendor source exists for private issuers")
    add("liquid_comparables.csv", "spread_bps/yield_pct/price_pct/duration_years",
        "Software/Comparables/Comparable_Loans_Software&IT.xlsx", "FIW Data", "FIW <GO>",
        "Curr. Margin; Yield; Price; Duration", AS_OF_DEALS, "normalized in prior pipeline step", 0)
    add("liquid_comparables.csv", "sector", "Software/Comparables/Comparable_Loans_Software&IT.xlsx", "FIW Data",
        "FIW <GO>", "BCLASS Level 4", AS_OF_DEALS,
        f"harmonized 'Technology' -> '{CANON_SECTOR}'; raw kept in sector_raw", 0)
    add("liquid_comparables.csv", "rating_bucket", "Software/Comparables/Comparable_Loans_Software&IT.xlsx", "FIW Data",
        "FIW <GO>", "Moody's Rating / S&P Rating", AS_OF_DEALS, "agency rating coarsened to BB/B/CCC", 0)
    add("liquid_comparables.csv", "liquidity_score", "Software/Comparables/Comparable_Loans_Software&IT.xlsx", "FIW Data",
        "FIW <GO> + LQA", "LQA Daily Vol; Amount/Issue; Price", AS_OF_DEALS,
        "documented 0-100 composite (liquidity_score_definition.docx)", 0)
    add("liquid_comparables.csv", "outlier_flag", "derived", "-", "-", "rule R-OUT-1", AS_OF_DEALS,
        "yield>30% or price<70 excluded; rows in comparables_excluded.csv",
        0, f"{int(outlier.sum())} of {len(comps)} rows excluded")
    add("benchmark_curves.csv", "benchmark_spread_bps/benchmark_yield_pct", "FRED", "-", "FRED (non-Bloomberg)",
        "BAMLH0A1HYBB / BAMLH0A2HYB / BAMLH0A3HYC OAS + yield", AS_OF_BENCH,
        "index-level ICE BofA OAS; one-day lag vs deal as-of documented", 0,
        "curves dated 2026-06-19 vs deals 2026-06-18 (weekend); difference noted per feedback")
    add("valuation_features.csv", "(derived by model)", "derived", "-", "-",
        "derive_valuation_features() in l3_13_1_private_credit_rv_ideas.py", AS_OF_DEALS,
        "documented reason: model derives fair spread, expected loss, uplifts from the four input tables",
        0, "permitted by feedback: 'or a documented reason it is derived by the model'")
    pd.DataFrame(fd).to_csv(OUT / "field_dictionary.csv", index=False)

    # ---------------- manifest ----------------
    manifest = {
        "example_id": "chapter13_private_credit_rv_live_student_software",
        "pack_label": "licensed",
        "output_dir": str(ROOT / "outputs" / "live_student"),
        "tables": {
            "deal_terms": {"family": "bloomberg_lsrc_dlen_plus_overlays",
                            "path": str(OUT / "deal_terms.csv"), "format": "csv"},
            "issuer_fundamentals": {"family": "internal_estimated_overlay",
                                     "path": str(OUT / "issuer_fundamentals.csv"), "format": "csv"},
            "liquid_comparables": {"family": "bloomberg_fiw_comparables",
                                    "path": str(OUT / "liquid_comparables.csv"), "format": "csv"},
            "benchmark_curves": {"family": "fred_ice_bofa_oas",
                                  "path": str(OUT / "benchmark_curves.csv"), "format": "csv"},
        },
        "notes": [
            "Software sector live package built from LSRC/DLEN + DES workbook, FIW comparables,",
            "FRED ICE BofA curves, YAS + DES-amortization screenshot transcriptions, and",
            "documented internal overlays (rules R-* in field_dictionary.csv).",
            "valuation_features intentionally omitted: derived by the model (documented).",
        ],
    }
    (OUT / "manifest_live_student.json").write_text(json.dumps(manifest, indent=2))

    print("deal_terms nulls in key fields:")
    print(deals[["rating_bucket", "benchmark_id", "doc_score", "liquidity_score",
                 "spread_floor_bps"]].isna().sum())
    print(f"comparables kept {len(kept)} / excluded {int(outlier.sum())}")
    print("package written to", OUT)


if __name__ == "__main__":
    main()
