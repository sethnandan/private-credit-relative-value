"""Build the Health Care Facilities & Services normalized add-on package (health_care_*.csv).

Mirrors build_normalized_pipeline.py (Software) with sector-specific adaptations, each documented:
- R-RATING-1 unchanged: margin >= 700bps -> CCC (VECLRE); 400-650bps & price >= 96 -> B.
- R-LEV-1-HC: leverage bands extended (>=700bps -> 6.5x); price test uses the YAS market price
  because the HC LSRC export has no Issue Price (all "NA").
- R-REV-1-HC: health-care-services sector-normal EBITDA margin of 20% (vs 30% software).
- R-SPON-2: HC LSRC export carries no Sponsors names; sponsor_led Y -> 0.65, N -> 0.50.
- R-FCF-1-HC: fcf = 20 - interest%revenue - 6 (capex+tax norm for services).
- R-HCSPR-1 (comparables): the FIW export's "Spread" column is a rounded yield, not a margin;
  comparable spread_bps = (Coupon% - current index%) * 100 to match the deals' Curr-Margin basis.
- R-HCLIQ-1 (comparables): LQA volume and issue size absent from this export; liquidity_score is
  the reduced-form price-proximity component only (full credit >= 98 decaying to 0 at 60) * 100.
- price_pct for HC deals = YAS market price (real below-par marks exist), unlike Software where
  the basis is Issue Price; basis documented per sector.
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
OUT = ROOT / "live_student_hc"
OUT.mkdir(exist_ok=True)

AS_OF_DEALS = "2026-07-21"     # HC YAS screens + comparables workbook pull date
AS_OF_BENCH = "2026-06-19"     # FRED curves (unchanged; one-month lag documented)
BUCKET_TO_BENCHMARK = {"BB": "BAMLH0A1HYBB", "B": "BAMLH0A2HYB", "CCC": "BAMLH0A3HYC"}
CANON_SECTOR = "Health Care"

MOODY_MAP = [("Caa", "CCC"), ("Ca", "CCC"), ("C", "CCC"), ("Ba", "BB"), ("Baa", "BBB"),
             ("B", "B"), ("Aaa", "IG"), ("Aa", "IG"), ("A", "IG")]
SP_MAP = [("CCC", "CCC"), ("CC", "CCC"), ("BBB", "BBB"), ("BB", "BB"), ("B", "B"), ("A", "IG")]


def moody_bucket(r: str) -> str | None:
    r = (r or "").strip()
    if not r or r in ("N.A.", "#N/A", "None", "nan", "WR", "NR"): return None
    for pre, b in [("Caa", "CCC"), ("Ca", "CCC"), ("Baa", "BBB"), ("Ba", "BB"),
                   ("Aaa", "IG"), ("Aa", "IG"), ("B", "B"), ("A", "IG"), ("C", "CCC")]:
        if r.startswith(pre): return b
    return None


def sp_bucket(r: str) -> str | None:
    r = (r or "").strip().rstrip("+-").replace("*", "").strip()
    if not r or r in ("N.A.", "#N/A", "None", "nan", "NR"): return None
    for pre, b in [("CCC", "CCC"), ("CC", "CCC"), ("BBB", "BBB"), ("BB", "BB"),
                   ("AAA", "IG"), ("AA", "IG"), ("B", "B"), ("A", "IG"), ("C", "CCC")]:
        if r.startswith(pre): return b
    return None


def rating_rule(margin: float, price: float) -> str:
    if margin >= 700 or price <= 90: return "CCC"
    if margin <= 250 and price >= 99: return "BB"
    return "B"


def leverage_rule_hc(margin: float, price: float) -> float:
    if margin <= 460: lev = 4.7
    elif margin <= 480: lev = 5.0
    elif margin <= 525: lev = 5.3
    elif margin <= 600: lev = 5.8
    elif margin < 700: lev = 6.0
    else: lev = 6.5
    if price >= 99.5: lev -= 0.2
    return round(lev, 1)


def main() -> None:
    wb = openpyxl.load_workbook(
        RAW / "Health Care Facilities/DLEN & DES/LSRC or DLEN - Health Care Facilities & Services - final.xlsx",
        data_only=True)
    lsrc = pd.DataFrame([dict(zip([c.value for c in wb["LSRC"][1]], r))
                         for r in wb["LSRC"].iter_rows(min_row=2, values_only=True)])
    lsrc = lsrc.dropna(subset=["Loan Deal Number"]).rename(columns={"Loan Deal Number": "deal_id"})
    des = pd.DataFrame([dict(zip([c.value for c in wb["DES"][1]], r))
                        for r in wb["DES"].iter_rows(min_row=2, values_only=True)])
    des = des.dropna(subset=["Sec Short Desc"]).set_index("Sec Short Desc")

    yas = pd.read_csv(TRANS / "hc_yas_yield_spread.csv")
    amort = pd.read_csv(TRANS / "hc_amortization_history.csv")
    yk = yas.set_index("deal_id")
    lk = lsrc.set_index("deal_id")

    # ---------------- deal_terms ----------------
    rows = []
    for did, r in lk.iterrows():
        tick = r["Sec Short Desc"].strip()
        y = yk.loc[did]
        margin = float(r["Curr Margin"]); px = float(y["yas_price"])
        sp = str(r["S&P Issuer Rating"]).strip()
        has_agency = sp not in ("", "NR", "#N/A N/A", "None", "nan")
        bucket = rating_rule(margin, px)
        d = des.loc[tick] if tick in des.index else des.loc[tick + " "] if (tick + " ") in des.index else None
        rows.append({
            "as_of_date": AS_OF_DEALS, "deal_id": did, "issuer_id": r["Obligor Company ID"],
            "deal_name": r["Issuer Name"], "sector": CANON_SECTOR,
            "rating_bucket": bucket,
            "rating_bucket_method": "implied_from_metrics",
            "rating_notes": (f"No usable agency rating (LSRC shows {sp or 'blank'}). Rule R-RATING-1: "
                              f"1L unitranche, margin {margin:.0f}bps, YAS price {px} -> {bucket} bucket"),
            "benchmark_id": BUCKET_TO_BENCHMARK[bucket],
            "market_spread_bps": margin,
            "all_in_yield_pct": round(float(y["yield_pct"]), 4),
            "price_pct": px,
            "doc_score": 70 + 5 + (5 if str(r["Sponsor Led"]).upper() == "Y" else 0),  # all cash-pay (DES PIK=0)
            "liquidity_score": None,  # filled below (needs cross-sectional rank)
            "lien": "1L", "currency": "USD",
            "spread_floor_bps": y["index_floor_bps"],
            "sector_raw": r["FI BICS Level 2"],
            "coupon_pct": round(float(r["Coupon"]), 4),
            "base_rate_index": y["base_rate_index"],
            "sponsor_led": r["Sponsor Led"],
            "cash_pay_flag": 1.0,
            "tranche_size_usd": float(r["Loan Tranche Size"]),
            "figi": y["figi"], "loan_id": y["loan_id"],
            "maturity": str(pd.to_datetime(y["maturity"]).date()),
            "avg_life_years": y["avg_life_years"], "dm_bps": y["dm_bps"], "zdm_bps": y["zdm_bps"],
            "amort_type": "bullet",
            "price_basis": "YAS market price 2026-07-21 (Issue Price not available in HC LSRC export)",
        })
    deals = pd.DataFrame(rows)
    deals["liquidity_score"] = (0.10 + 0.30 * deals["tranche_size_usd"].rank(pct=True)).round(3)
    deals.to_csv(OUT / "health_care_deal_terms.csv", index=False)

    # ---------------- issuer_fundamentals ----------------
    frs = []
    for _, r in deals.iterrows():
        lev = leverage_rule_hc(float(r["market_spread_bps"]), float(r["price_pct"]))
        coupon = float(r["coupon_pct"])
        tr_mm = float(r["tranche_size_usd"]) / 1e6
        ebitda = round(tr_mm / lev, 1)
        frs.append({
            "as_of_date": AS_OF_DEALS, "issuer_id": r["issuer_id"],
            "revenue_usd_mm": round(ebitda / 0.20, 1), "ebitda_usd_mm": ebitda,
            "debt_to_ebitda": lev,
            "interest_coverage": round(1.0 / (lev * coupon / 100.0), 2),
            "ebitda_margin_pct": 20.0,
            "sponsor_quality_score": 0.65 if str(r["sponsor_led"]).upper() == "Y" else 0.50,
            "covenant_headroom_pct": 20 - (5 if lev >= 5.5 else 0),
            "free_cash_flow_margin_pct": round(20.0 - lev * coupon * 0.20 - 6.0, 1),
            "estimation_method": "estimated_overlay",
            "estimation_rules": "R-LEV-1-HC;R-EBITDA-1;R-REV-1-HC;R-COV-1;R-SPON-2;R-HEAD-1;R-FCF-1-HC",
        })
    pd.DataFrame(frs).to_csv(OUT / "health_care_issuer_fundamentals.csv", index=False)

    # ---------------- liquid_comparables from Comparables_RV.xlsx ----------------
    cwb = openpyxl.load_workbook(RAW / "Health Care Facilities/Comparables/Comparables_RV.xlsx", data_only=True)
    ws = cwb["FIW Data"]
    hdr = [c.value for c in ws[1]]
    raw = pd.DataFrame([dict(zip(hdr, r)) for r in ws.iter_rows(min_row=2, values_only=True)])
    members = raw[raw["Security ID"].notna()].copy()          # drop rating-group header rows
    def num(x):
        try:
            v = float(x); return v
        except (TypeError, ValueError):
            return np.nan
    members["coupon"] = members["Coupon"].map(num)
    members["price_pct"] = members["P BVAL"].map(num)
    members["yield_pct"] = members["Yld BVAL"].map(num)
    members["bucket"] = [moody_bucket(str(m)) or sp_bucket(str(s))
                          for m, s in zip(members["Moody's Rating"], members["S&P Rating"])]
    idx_rate = 3.667  # TSFR1M on pull date (YAS screens)
    members["spread_bps"] = ((members["coupon"] - idx_rate) * 100).round(1)   # R-HCSPR-1
    mat = pd.to_datetime(members["Maturity Date"], errors="coerce")
    members["duration_years"] = ((mat - pd.Timestamp(AS_OF_DEALS)).dt.days / 365.25).round(3)
    liq = members["price_pct"].clip(60, 98).sub(60).div(38).mul(100).round(1)  # R-HCLIQ-1
    members["liquidity_score"] = liq

    comps = pd.DataFrame({
        "as_of_date": AS_OF_DEALS,
        "comparable_id": members["Security ID"],
        "sector": CANON_SECTOR,
        "rating_bucket": members["bucket"],
        "instrument_type": "Term Loan",
        "spread_bps": members["spread_bps"],
        "yield_pct": members["yield_pct"].round(4),
        "price_pct": members["price_pct"],
        "liquidity_score": members["liquidity_score"],
        "duration_years": members["duration_years"],
        "sector_raw": "Health Care (FIW comparables workbook)",
        "moody_rating_raw": members["Moody's Rating"],
        "sp_rating_raw": members["S&P Rating"],
        "security": members["Security"],
    })
    n_all = len(comps)
    missing = comps["spread_bps"].isna() | comps["price_pct"].isna() | comps["rating_bucket"].isna()
    outlier = (comps["yield_pct"] > 30) | (comps["price_pct"] < 70)
    comps["outlier_flag"] = outlier
    excluded = comps[missing | outlier]
    excluded.assign(exclusion_reason=np.where(missing[missing | outlier], "missing field", "outlier R-OUT-1")) \
            .to_csv(OUT / "health_care_comparables_excluded.csv", index=False)
    kept = comps[~(missing | outlier)]
    kept.to_csv(OUT / "health_care_liquid_comparables.csv", index=False)

    # ---------------- benchmark_curves ----------------
    bench = pd.read_csv(RAW / "Pipeline/benchmark_curves.csv")
    bench["rating_bucket_raw"] = bench["rating_bucket"]
    bench["rating_bucket"] = bench["rating_bucket"].replace({"CCC & lower": "CCC"})
    bench.to_csv(OUT / "health_care_benchmark_curves.csv", index=False)

    # ---------------- provenance ----------------
    yas.to_csv(OUT / "hc_yas_yield_spread_transcribed.csv", index=False)
    amort.to_csv(OUT / "hc_amortization_history_transcribed.csv", index=False)

    # ---------------- field dictionary ----------------
    HCWB = "Health Care Facilities/DLEN & DES/LSRC or DLEN - Health Care Facilities & Services - final.xlsx"
    CWB = "Health Care Facilities/Comparables/Comparables_RV.xlsx"
    fd = []
    def add(f, c, wbk, sh, fn, rule, asof, tr, miss, notes=""):
        fd.append({"output_file": f, "canonical_column": c, "source_workbook": wbk, "worksheet": sh,
                   "bloomberg_function": fn, "bloomberg_field_or_overlay_rule": rule, "as_of_date": asof,
                   "transformation_rule": tr, "missingness_count": miss, "notes": notes})
    add("health_care_deal_terms.csv", "deal_id/issuer_id/deal_name/market_spread_bps/coupon_pct/tranche_size_usd",
        HCWB, "LSRC", "LSRC <GO>", "Loan Deal Number; Obligor Company ID; Issuer Name; Curr Margin; Coupon; Loan Tranche Size",
        AS_OF_DEALS, "verbatim", 0)
    add("health_care_deal_terms.csv", "lien/loan_id/figi/base_rate_index", HCWB, "DES", "DES <GO>",
        "Lien / Seniority; Loan ID; FIGI; Base Rate Index", AS_OF_DEALS, "verbatim", 0,
        "PIK=0 for all 11 -> cash-pay confirmed on YAS (PIK Margin 0.0)")
    add("health_care_deal_terms.csv", "sector", HCWB, "LSRC", "LSRC <GO>", "FI BICS Level 2",
        AS_OF_DEALS, f"harmonized 'Health Care Facilities' -> '{CANON_SECTOR}'; raw in sector_raw", 0)
    add("health_care_deal_terms.csv", "rating_bucket", "derived", "-", "-", "rule R-RATING-1",
        AS_OF_DEALS, "no agency rating anywhere in HC structure (LSRC all NR/#N/A); margin>=700 -> CCC (VECLRE); else B",
        0, "method=implied_from_metrics for all 11; per-deal note in rating_notes")
    add("health_care_deal_terms.csv", "benchmark_id", "derived", "-", "-",
        "bucket map BB->BAMLH0A1HYBB, B->BAMLH0A2HYB, CCC->BAMLH0A3HYC", AS_OF_BENCH, "deterministic", 0)
    add("health_care_deal_terms.csv", "price_pct/all_in_yield_pct/dm_bps/zdm_bps/avg_life_years",
        "Yield & Spread photos", "YAS", "YAS <GO>", "Price; Yield; DM; Z-DM; Average Life", AS_OF_DEALS,
        "transcribed from YAS screenshots; PRICE BASIS = YAS market mark (Issue Price all 'NA' in HC LSRC)", 0,
        "unlike Software where price basis is Issue Price; below-par marks are real (GTIV 98.007)")
    add("health_care_deal_terms.csv", "spread_floor_bps", "Yield & Spread photos", "YAS", "YAS <GO>",
        "Index Floor (rule R-FLOOR-1)", AS_OF_DEALS, "base-rate floor bps",
        int(deals["spread_floor_bps"].isna().sum()),
        "AVINHO 100, CARVET 200, PREHEA 80; blank on YAS for the other 8 -> missing_not_used")
    add("health_care_deal_terms.csv", "doc_score", "internal overlay", "-", "-", "rule R-DOC-1", AS_OF_DEALS,
        "70 + 5 cash-pay + 5 sponsor-led (only AVINHO is sponsor-led)", 0)
    add("health_care_deal_terms.csv", "liquidity_score", "internal overlay", "-", "-", "rule R-LIQ-1",
        AS_OF_DEALS, "0.10 + 0.30 * pct_rank(tranche size); 0-1 model scale", 0)
    add("health_care_deal_terms.csv", "amort_type", "Amortization photos", "YAS", "YAS <GO> Amortization tab",
        "Amortization and Repayment History", AS_OF_DEALS, "all 11 bullet",
        0, "full schedule in hc_amortization_history_transcribed.csv")
    for c, rule, tr in [
        ("revenue_usd_mm", "R-REV-1-HC", "ebitda / 0.20 HC-services sector-normal margin"),
        ("ebitda_usd_mm", "R-EBITDA-1", "tranche_size / debt_to_ebitda"),
        ("debt_to_ebitda", "R-LEV-1-HC", "margin band -> leverage (>=700 -> 6.5x); -0.2x if YAS price >= 99.5"),
        ("interest_coverage", "R-COV-1", "1 / (debt_to_ebitda * coupon)"),
        ("sponsor_quality_score", "R-SPON-2", "sponsor_led Y -> 0.65, N -> 0.50 (no sponsor names in HC export)"),
        ("covenant_headroom_pct", "R-HEAD-1", "20 base - 5 if leverage >= 5.5x"),
        ("free_cash_flow_margin_pct", "R-FCF-1-HC", "20 - interest%rev - 6"),
    ]:
        add("health_care_issuer_fundamentals.csv", c, "internal overlay (estimated)", "-", "-",
            f"rule {rule}", AS_OF_DEALS, tr, 0, "estimated_overlay")
    add("health_care_liquid_comparables.csv", "spread_bps", CWB, "FIW Data", "FIW <GO>",
        "rule R-HCSPR-1: (Coupon - TSFR1M 3.667%) * 100", AS_OF_DEALS,
        "the export's 'Spread' column is a rounded yield, not a margin; derived margin used to match deal Curr-Margin basis",
        0)
    add("health_care_liquid_comparables.csv", "rating_bucket", CWB, "FIW Data", "FIW <GO>",
        "Moody's Rating (primary) / S&P Rating (fallback)", AS_OF_DEALS,
        "coarsened Caa->CCC, Ba->BB, B->B, Baa+->BBB/IG (BBB/IG rows never join deals)", 0)
    add("health_care_liquid_comparables.csv", "liquidity_score", CWB, "FIW Data", "FIW <GO>",
        "rule R-HCLIQ-1 (reduced form)", AS_OF_DEALS,
        "price-proximity component only, 0-100; LQA volume & issue size absent from this export", 0,
        "reduced-form vs the documented composite in liquidity_score_definition.docx")
    add("health_care_liquid_comparables.csv", "duration_years", CWB, "FIW Data", "FIW <GO>",
        "Maturity Date", AS_OF_DEALS, "(maturity - as-of)/365.25", 0)
    add("health_care_liquid_comparables.csv", "outlier/missing exclusions", "derived", "-", "-",
        "rule R-OUT-1 + missing-field filter", AS_OF_DEALS,
        f"kept {len(kept)} of {n_all}; excluded {int((missing|outlier).sum())} rows to health_care_comparables_excluded.csv",
        0)
    add("health_care_benchmark_curves.csv", "benchmark_spread_bps/benchmark_yield_pct", "FRED", "-",
        "FRED (non-Bloomberg)", "ICE BofA BB/B/CCC OAS + yield", AS_OF_BENCH,
        "curves dated 2026-06-19 vs HC deal as-of 2026-07-21: ONE-MONTH LAG, documented; refresh on next Bloomberg/FRED pull",
        0, "known limitation, flagged rather than hidden")
    add("valuation_features", "(derived by model)", "derived", "-", "-",
        "derive_valuation_features()", AS_OF_DEALS, "documented reason: derived from the four input tables", 0)
    pd.DataFrame(fd).to_csv(OUT / "health_care_field_dictionary.csv", index=False)

    # ---------------- manifest ----------------
    manifest = {
        "example_id": "chapter13_private_credit_rv_live_student_health_care",
        "pack_label": "licensed",
        "output_dir": "outputs/live_student_hc",
        "tables": {
            "deal_terms": {"family": "bloomberg_lsrc_dlen_plus_overlays", "path": "health_care_deal_terms.csv", "format": "csv"},
            "issuer_fundamentals": {"family": "internal_estimated_overlay", "path": "health_care_issuer_fundamentals.csv", "format": "csv"},
            "liquid_comparables": {"family": "bloomberg_fiw_comparables", "path": "health_care_liquid_comparables.csv", "format": "csv"},
            "benchmark_curves": {"family": "fred_ice_bofa_oas", "path": "health_care_benchmark_curves.csv", "format": "csv"},
        },
        "notes": [
            "Health Care add-on: LSRC/DLEN + DES workbook, FIW comparables (normalized via R-HCSPR-1),",
            "FRED ICE BofA curves (one-month lag documented), YAS + amortization screenshot transcriptions,",
            "documented overlays (R-*-HC rules in health_care_field_dictionary.csv).",
            "valuation_features intentionally omitted: derived by the model (documented).",
        ],
    }
    (OUT / "manifest_live_student_hc.json").write_text(json.dumps(manifest, indent=2))

    print("deals:", len(deals), "| buckets:", deals["rating_bucket"].value_counts().to_dict())
    print("nulls:", deals[["rating_bucket", "benchmark_id", "doc_score", "liquidity_score", "spread_floor_bps"]].isna().sum().to_dict())
    print("comps kept", len(kept), "of", n_all, "| bucket counts:", kept["rating_bucket"].value_counts().to_dict())


if __name__ == "__main__":
    main()
