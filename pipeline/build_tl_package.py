"""Build the Transportation & Logistics live package (live_student_tl).

Source: Drive folder 'Bloomberg Data/Transportation & Logistics' (uploaded by baq2106).
- Deals: 'LSRC or DLEN - transportation and logistics - red2.xlsx' (curated 1L universe),
  read via the Drive connector 2026-08-03. Filtered to 1L TERM loans (revolvers and the
  ATLAVI 2L tranche excluded); one tranche per Loan Deal Number (largest kept).
- Comparables: 'Comparables_T&L.xlsx' is DAMAGED (saved with unresolved Bloomberg formulas:
  member rows show #NAME? for every field except Curr. Margin). Salvage: member margins +
  rating buckets inferred from the workbook's rating-group sections. Price/yield exist only
  as group-level aggregates -> member-level price/yield/duration/liquidity are missing and
  documented as such. A values-only re-export from the terminal is the fix.
- Benchmarks: same FRED ICE BofA curves (lag documented).
- Floors/YAS marks: T&L YAS photos exist only on Drive (not transcribable this pass) ->
  spread_floor_bps missing_not_used for all deals; price basis is Issue Price.

Sector rule variants (documented in the field dictionary):
- R-RATING-1-TL: broadly-syndicated 1L TL; margin <= 250 & px >= 99 -> BB; 251-650 -> B;
  >= 700 or px <= 90 -> CCC.
- R-LEV-1-TL: margin <= 200 -> 3.5x; 201-275 -> 4.0x; 276-350 -> 4.5x; 351-450 -> 5.0x;
  451-550 -> 5.5x; 551-650 -> 5.8x; minus 0.2x when issue price >= 99.5.
- R-EBITDA-1-TL: total 1L debt proxy = Agg Amt Out (multi-tranche issuers) / leverage.
- R-REV-1-TL: sector-normal EBITDA margin 15% (asset-heavy services).
- R-FCF-1-TL: 15 - interest%revenue - 6 (capex/tax norm).
- R-SPON-2 reused: Sponsor Led flag only (no sponsor names in export): Y -> 0.65.
- R-DOC-1 reused with a stated assumption: cash-pay assumed for BSL term loans (+5).
"""
from __future__ import annotations
import json
import numpy as np
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "live_student_tl"
OUT.mkdir(exist_ok=True)
AS_OF = "2026-07-30"
BUCKET_TO_BENCHMARK = {"BB": "BAMLH0A1HYBB", "B": "BAMLH0A2HYB", "CCC": "BAMLH0A3HYC"}
SECTOR = "Transportation & Logistics"

# ---- deals (from red2, transcribed via Drive connector; 1L TERM, deduped) ----------------
D = [
    # deal_id, issuer_id, name, ticker, margin, issue_px, coupon, tranche, agg_out, maturity, yrs, loan_id, figi
    ("BF364490", 69642091, "Apple Bidco LLC (Atlantic Aviation)", "ATLAVI TL B 1L USD", 250.0, 99.75, 6.1677, 3285000000, 3252150000, "2031-09-23", 5.150, "BL5004512", "BBG01S7R3HZ1"),
    ("BF360452", 69541721, "Brown Group Holding LLC (Signature Aviation)", "SIGLN TL B2 1L USD", 250.0, 100.0, 6.2375, 2626717500, 4440695713, "2031-07-01", 4.920, "BL5337896", "BBG01YVPNKK2"),
    ("BF498951", 72183273, "Stonepeak Nile Parent LLC (ATSG)", "ATSG TL B 1L USD", 200.0, 100.0, 5.7309, 1895500000, 1895500000, "2032-04-09", 5.695, "BL5688355", "BBG022FYCCH4"),
    ("BF177401", 7349102, "Kenan Advantage Group Inc", "KEADGR TL B4 1L USD", 325.0, 100.0, 6.9809, 1646300000, 1689920000, "2029-01-25", 2.491, "BL4731347", "BBG01P0ZDVQ4"),
    ("BF566428", 73065790, "GB AIT Buyer Inc (AIT Worldwide)", "AITWOR TL B 1L USD", 425.0, 99.0, 7.9809, 1600000000, 1600000000, "2033-04-29", 6.749, "BL5664315", "BBG021QRLBH1"),
    ("BF412078", 70889330, "Rand Parent LLC (Atlas Air)", "AAWW TL B 1L USD", 300.0, 100.0, 6.8227, 1285050000, 970274250, "2030-03-18", 3.633, "BL4990570", "BBG01S0S3MF7"),
    ("LN352276", 342286, "Allison Transmission Inc", "ALSN TL B 1L USD", 175.0, 99.75, 5.4809, 1200000000, 1857640000, "2033-01-03", 6.431, "BL5279189", "BBG01Y8HMZZ8"),
    ("BF360031", 1747196, "PODS LLC", "PODLLC TL B 1L USD", 450.0, 98.5, 8.1594, 900000000, 900000000, "2031-05-14", 4.789, "BL5672235", "BBG021ZVVXF5"),
    ("BF376073", 11981230, "Echo Global Logistics Inc", "ECHO TL B 1L USD", 450.0, 96.5, 8.1931, 780300000, 1355300000, "2028-11-24", 2.322, "BL5509247", "BBG01ZVWK673"),
    ("BF390222", 31488153, "STG Logistics Inc", "STGWAR TL 1L USD", 600.0, 98.5, 9.7751, 750000000, 805625000, "2028-03-24", 1.651, "BL3902238", "BBG016Q84861"),
    ("BF252788", 18706743, "Odyssey Logistics & Technology Corp", "ODLOTE TL B 1L USD", 450.0, 98.0, 8.2244, 501011456, 510011456, "2027-10-12", 1.202, "BL4330736", "BBG01HBGWZV6"),
    ("BF569958", 71202683, "Boluda Towage Luxembourg Sarl", "BOLMAR TL B 1L USD", 250.0, 100.0, 6.1931, 500000000, 2454480000, "2033-05-24", 6.817, "BL5699709", "BBG022H304M5"),
    ("BF568076", 73113743, "Modern Aviation FBO Holdings LLC", "MODAVI TL B 1L USD", 300.0, 99.5, 6.7309, 500000000, 500000000, "2033-06-30", 6.919, "BL5680774", "BBG0227GMB10"),
    ("BF370343", 69743470, "Carriage Purchaser Inc (PS Logistics)", "PSLOGI TL B 1L USD", 350.0, 100.0, 7.2398, 460312500, 456850000, "2028-09-29", 2.168, "BL5173820", "BBG01W8ZS8V0"),
    ("BF384820", 53340267, "Imperative Worldwide LLC (Magnate Worldwide)", "MAGWOR TL 1L USD", 550.0, 98.0, 10.4602, 260000000, 329000000, "2028-12-29", 2.418, "BL3848225", "BBG0154DBFN3"),
]

def bucket_tl(margin, px):
    if margin >= 700 or px <= 90: return "CCC"
    if margin <= 250 and px >= 99: return "BB"
    return "B"

def lev_tl(margin, px):
    if margin <= 200: lev = 3.5
    elif margin <= 275: lev = 4.0
    elif margin <= 350: lev = 4.5
    elif margin <= 450: lev = 5.0
    elif margin <= 550: lev = 5.5
    else: lev = 5.8
    if px >= 99.5: lev -= 0.2
    return round(lev, 1)

rows, frows = [], []
sizes = pd.Series([d[7] for d in D])
liq = (0.10 + 0.30 * sizes.rank(pct=True)).round(3)
for i, d in enumerate(D):
    (did, iid, name, tick, mgn, px, cpn, tranche, agg, mat, yrs, lid, figi) = d
    b = bucket_tl(mgn, px)
    rows.append({
        "as_of_date": AS_OF, "deal_id": did, "issuer_id": iid, "deal_name": name,
        "sector": SECTOR, "rating_bucket": b, "rating_bucket_method": "implied_from_metrics",
        "rating_notes": (f"No rating column in T&L LSRC export. Rule R-RATING-1-TL: broadly-syndicated "
                          f"1L TL, margin {mgn:.0f}bps, issue price {px} -> {b} bucket"),
        "benchmark_id": BUCKET_TO_BENCHMARK[b], "market_spread_bps": mgn,
        "all_in_yield_pct": cpn, "price_pct": px, "doc_score": 80,
        "liquidity_score": liq[i], "lien": "1L", "currency": "USD",
        "spread_floor_bps": np.nan, "sector_raw": "Transportation & Logistics (FI BICS)",
        "coupon_pct": cpn, "base_rate_index": "TSFR (inferred: coupon - margin ~= 3.67-3.73%)",
        "sponsor_led": "Y", "cash_pay_flag": 1.0, "tranche_size_usd": float(tranche),
        "agg_amt_out_usd": float(agg), "figi": figi, "loan_id": lid, "maturity": mat,
        "avg_life_years": yrs, "amort_type": "not_transcribed (photos on Drive only)",
        "price_basis": "Issue Price (LSRC red2); YAS photos not yet transcribed",
        "doc_score_source": "estimated_overlay", "liquidity_score_source": "estimated_overlay",
        "rating_bucket_source": "estimated_overlay",
    })
    lev = lev_tl(mgn, px)
    ebitda = round(agg / 1e6 / lev, 1)
    frows.append({
        "as_of_date": AS_OF, "issuer_id": iid,
        "revenue_usd_mm": round(ebitda / 0.15, 1), "ebitda_usd_mm": ebitda,
        "debt_to_ebitda": lev, "interest_coverage": round(1 / (lev * cpn / 100), 2),
        "ebitda_margin_pct": 15.0, "sponsor_quality_score": 0.65,
        "covenant_headroom_pct": 20 - (5 if lev >= 5.5 else 0),
        "free_cash_flow_margin_pct": round(15.0 - lev * cpn * 0.15 - 6.0, 1),
        "source_label": "estimated_overlay",
        "estimation_rules": "R-LEV-1-TL;R-EBITDA-1-TL;R-REV-1-TL;R-COV-1;R-SPON-2;R-HEAD-1;R-FCF-1-TL",
    })
deals = pd.DataFrame(rows)
deals.to_csv(OUT / "tl_deal_terms.csv", index=False)
pd.DataFrame(frows).to_csv(OUT / "tl_issuer_fundamentals.csv", index=False)

# ---- comparables salvage -----------------------------------------------------------------
C = [  # (id, margin, moody_section)
    ("BL392846 Corp", 200, "Baa3"), ("BL576052 Corp", 200, "Ba1"), ("BL576053 Corp", 200, "Ba1"),
    ("BL499057 Corp", 300, "Ba1"), ("BL516272 Corp", 250, "Ba1"), ("BL568846 Corp", 150, "Ba1"),
    ("BL569970 Corp", 250, "Ba3"), ("BL1000J4 Corp", 200, "Ba3"), ("BL550870 Corp", 225, "B1"),
    ("BL533539 Corp", 275, "B1"), ("BL567432 Corp", 200, "B1"), ("BL533789 Corp", 250, "B2"),
    ("BL517975 Corp", 250, "B2"), ("BL542606 Corp", 275, "B2"), ("BL576044 Corp", 250, "NA"),
    ("BL576042 Corp", 250, "NA"), ("BL568835 Corp", 200, "NA"), ("BL550872 Corp", 225, "WR"),
]
MB = {"Baa3": "BBB", "Ba1": "BB", "Ba3": "BB", "B1": "B", "B2": "B"}
crows = []
for cid, mgn, sec in C:
    crows.append({
        "as_of_date": AS_OF, "comparable_id": cid, "sector": SECTOR,
        "rating_bucket": MB.get(sec), "instrument_type": "Term Loan",
        "spread_bps": float(mgn), "yield_pct": np.nan, "price_pct": np.nan,
        "liquidity_score": np.nan, "duration_years": np.nan,
        "moody_section_raw": sec, "outlier_flag": False,
        "salvage_note": ("member margin + section rating salvaged from damaged workbook; "
                          "price/yield exist only as rating-group aggregates"),
    })
comps = pd.DataFrame(crows)
excluded = comps[comps["rating_bucket"].isna()].assign(exclusion_reason="unrated section (NA/WR)")
kept = comps[comps["rating_bucket"].notna()]
kept.to_csv(OUT / "tl_liquid_comparables.csv", index=False)
excluded.to_csv(OUT / "tl_comparables_excluded.csv", index=False)

# group-level aggregates preserved for audit
pd.DataFrame([
    {"rating_group": "Baa3", "n": 1, "avg_margin_bps": 200.0, "avg_price": np.nan, "avg_yield": np.nan, "avg_3yr_bid_dm": np.nan},
    {"rating_group": "Ba1", "n": 5, "avg_margin_bps": 220.0, "avg_price": 99.8, "avg_yield": 5.96, "avg_3yr_bid_dm": 221.467},
    {"rating_group": "Ba3", "n": 2, "avg_margin_bps": 225.0, "avg_price": 100.313, "avg_yield": 5.804, "avg_3yr_bid_dm": 215.872},
    {"rating_group": "B1", "n": 3, "avg_margin_bps": 233.333, "avg_price": 100.042, "avg_yield": 5.983, "avg_3yr_bid_dm": 227.192},
    {"rating_group": "B2", "n": 3, "avg_margin_bps": 258.333, "avg_price": 100.25, "avg_yield": 6.154, "avg_3yr_bid_dm": 247.415},
    {"rating_group": "NA", "n": 3, "avg_margin_bps": 233.333, "avg_price": 99.75, "avg_yield": 6.094, "avg_3yr_bid_dm": 239.449},
    {"rating_group": "WR", "n": 1, "avg_margin_bps": 225.0, "avg_price": 100.125, "avg_yield": 5.896, "avg_3yr_bid_dm": 220.431},
]).to_csv(OUT / "tl_comparables_group_aggregates.csv", index=False)

# ---- benchmarks --------------------------------------------------------------------------
bench = pd.read_csv(ROOT / "live_student" / "benchmark_curves.csv")
bench.to_csv(OUT / "tl_benchmark_curves.csv", index=False)

# ---- field dictionary (10-column schema) -------------------------------------------------
MISS = ("if no direct issuer data exists, use the documented sector/comparable fallback stated "
        "in the estimation rule; never invent a value")
RED2 = "Transportation & Logistics/DLEN & DES/LSRC or DLEN - transportation and logistics - red2.xlsx (Drive)"
CWB = "Transportation & Logistics/Comparables/Comparables_T&L.xlsx (Drive; damaged)"
fd = []
def add(f, oe, sf, ss, sfn, ad, tr, er, mr, qf):
    fd.append(dict(zip(
        ["field_name", "observed_or_estimated", "source_file", "source_system",
         "source_field_or_function", "as_of_date", "transformation", "estimation_rule",
         "missing_value_rule", "quality_flag"], [f, oe, sf, ss, sfn, ad, tr, er, mr, qf])))
add("deal_id/issuer_id/deal_name/market_spread_bps/coupon_pct/tranche_size_usd/agg_amt_out_usd/figi/loan_id/maturity/avg_life_years",
    "observed", RED2, "Bloomberg Terminal", "LSRC <GO> — Loan Deal Number; Obligor ID; Issuer Name; Curr Margin; Coupon; Loan Tranche Size; Agg Amt Out; FIGI; Bloomberg ID; Maturity; Years to Maturity",
    AS_OF, "verbatim; filtered to 1L TERM loans (REV + 2L excluded); one tranche per deal (largest)",
    "n/a", "no missing values permitted; build fails if blank", "ok")
add("price_pct", "observed", RED2, "Bloomberg Terminal", "LSRC <GO> — Issue Price", AS_OF,
    "Issue Price basis; YAS market marks pending photo transcription (photos on Drive only)",
    "n/a", "no missing values permitted; build fails if blank", "ok")
add("spread_floor_bps", "observed (pending)", "YAS photos (Drive only, not yet transcribed)",
    "Bloomberg Terminal", "YAS <GO> — Index Floor", AS_OF, "not yet transcribed", "n/a",
    "missing_not_used for all 15 deals until photos are transcribed", "pending_missing")
add("rating_bucket", "estimated", "tl_deal_terms.csv", "estimated_overlay", "rule R-RATING-1-TL",
    AS_OF, "no rating column in the T&L LSRC export; bucket by rule for all 15 deals",
    "broadly-syndicated 1L TL: margin <= 250 & px >= 99 -> BB; 251-650 -> B; >= 700 or px <= 90 -> CCC",
    MISS, "estimated_overlay")
add("benchmark_id", "derived", "tl_deal_terms.csv", "derived", "map from rating_bucket", "2026-06-19",
    "BB->BAMLH0A1HYBB, B->BAMLH0A2HYB, CCC->BAMLH0A3HYC", "n/a",
    "no missing values permitted; build fails if blank", "ok")
add("documentation_score (doc_score)", "estimated", "tl_deal_terms.csv", "estimated_overlay",
    "rule R-DOC-1", AS_OF, "0-100; gate >= 70",
    "70 base + 5 cash-pay (ASSUMED for BSL term loans; PIK flag not in export) + 5 sponsor-led",
    MISS, "estimated_overlay")
add("liquidity_score (deal)", "estimated", "tl_deal_terms.csv", "estimated_overlay", "rule R-LIQ-1",
    AS_OF, "0-1 model scale", "0.10 + 0.30 x pct_rank(tranche size within sector cohort)", MISS,
    "estimated_overlay")
for f, rule, tr in [
    ("debt_to_ebitda (leverage_bucket)", "R-LEV-1-TL", "margin band 3.5x-5.8x; -0.2x if issue price >= 99.5"),
    ("ebitda_usd_mm (EBITDA_bucket)", "R-EBITDA-1-TL", "Agg Amt Out (total 1L debt proxy for multi-tranche issuers) / debt_to_ebitda"),
    ("revenue_usd_mm / ebitda_margin_pct", "R-REV-1-TL", "ebitda / 0.15 sector-normal margin (asset-heavy services)"),
    ("interest_coverage (interest_coverage_bucket)", "R-COV-1", "1 / (debt_to_ebitda x coupon)"),
    ("sponsor_quality_score", "R-SPON-2", "Sponsor Led flag only (no names in export): Y -> 0.65"),
    ("covenant_quality_score (covenant_headroom_pct)", "R-HEAD-1", "20 base - 5 if leverage >= 5.5x"),
    ("free_cash_flow_margin_pct", "R-FCF-1-TL", "15 - interest%rev - 6 capex/tax norm"),
]:
    add(f, "estimated", "tl_issuer_fundamentals.csv", "estimated_overlay", f"rule {rule}", AS_OF,
        "estimated overlay by design — issuers are private or terms-level data unavailable; NOT a Bloomberg field",
        tr, MISS, "estimated_overlay")
add("comparables: spread_bps", "observed", CWB, "Bloomberg Terminal",
    "FIW <GO> — Curr. Margin (only field that survived as values in the damaged workbook)", AS_OF,
    "member margins salvaged; buckets from the workbook's rating-group sections (Ba->BB, B1/B2->B, Baa->BBB)",
    "n/a", "unrated sections (NA/WR: 4 rows) excluded with reasons", "salvaged_partial")
add("comparables: yield_pct/price_pct/duration_years/liquidity_score", "observed (unavailable)", CWB,
    "Bloomberg Terminal", "FIW <GO> — #NAME? at member level (formulas saved off-terminal)", AS_OF,
    "missing at member level; rating-group aggregates preserved in tl_comparables_group_aggregates.csv",
    "n/a", "missing for all rows; REQUIRES values-only re-export from the terminal", "damaged_missing")
add("benchmark_spread_bps / benchmark_yield_pct", "observed", "tl_benchmark_curves.csv",
    "FRED (non-Bloomberg)", "ICE BofA BB/B/CCC OAS + yield", "2026-06-19",
    "SIX-WEEK lag vs T&L deal as-of; documented; refresh on next pull", "n/a",
    "no missing values permitted; build fails if blank", "stale_date_documented")
add("valuation_features (table)", "derived", "(derived in-model)", "model",
    "derive_valuation_features()", AS_OF, "documented reason: derived from the four input tables",
    "see code", "n/a", "ok")
pd.DataFrame(fd).to_csv(OUT / "tl_field_dictionary.csv", index=False)

# ---- manifest, package manifest, active marker -------------------------------------------
(OUT / "manifest_live_student_tl.json").write_text(json.dumps({
    "example_id": "chapter13_private_credit_rv_live_student_transportation_logistics",
    "pack_label": "licensed", "output_dir": "outputs/live_student_tl",
    "tables": {
        "deal_terms": {"family": "bloomberg_lsrc_dlen_plus_overlays", "path": "tl_deal_terms.csv", "format": "csv"},
        "issuer_fundamentals": {"family": "internal_estimated_overlay", "path": "tl_issuer_fundamentals.csv", "format": "csv"},
        "liquid_comparables": {"family": "bloomberg_fiw_comparables_salvaged", "path": "tl_liquid_comparables.csv", "format": "csv"},
        "benchmark_curves": {"family": "fred_ice_bofa_oas", "path": "tl_benchmark_curves.csv", "format": "csv"},
    },
    "notes": [
        "T&L package: red2 LSRC workbook (Drive) + salvaged margins from damaged comparables workbook.",
        "DRAFT DATA STATUS: YAS floors/marks pending photo transcription; comparables need a",
        "values-only re-export from the terminal. All estimates labeled estimated_overlay.",
    ]}, indent=2))
pd.DataFrame([
    ("deal_terms.csv", "tl_deal_terms.csv", "model input (15 1L term loans)"),
    ("issuer_fundamentals.csv / estimated_credit_overlays.csv", "tl_issuer_fundamentals.csv",
     "ALL rows estimated overlays (source_label = estimated_overlay)"),
    ("liquid_comparables.csv", "tl_liquid_comparables.csv", "SALVAGED margins only — see field dictionary"),
    ("benchmark_curves.csv", "tl_benchmark_curves.csv", "model input"),
    ("field_dictionary.csv", "tl_field_dictionary.csv", "10-column schema"),
    ("manifest (model entry point)", "manifest_live_student_tl.json", "run: --mode live --manifest <this file>"),
    ("validation_report", "validation_report.md", "7-check package report"),
    ("deal_screen output", "outputs/tables/deal_screen.csv", "model output"),
    ("decision memo", "outputs/notes/decision_memo.md", "model output"),
    ("comparables audit", "tl_comparables_excluded.csv; tl_comparables_group_aggregates.csv",
     "unrated exclusions + preserved group aggregates"),
], columns=["required_file", "actual_file_in_this_package", "notes"]).to_csv(OUT / "package_manifest.csv", index=False)
(OUT / "ACTIVE_PACKAGE.md").write_text("""# ACTIVE DATA PACKAGE — Transportation & Logistics (DRAFT DATA STATUS)

This folder (`live_student_tl/`) is the active live path for the T&L sector.

- Run: `python project/l3_13_1_private_credit_rv_ideas.py --mode live --manifest live_student_tl/manifest_live_student_tl.json`
- Issuer fundamentals are estimated overlays by design (`source_label = estimated_overlay`).
- KNOWN DATA GAPS (documented per field in tl_field_dictionary.csv):
  1. Comparables workbook was saved with unresolved Bloomberg formulas — only margins salvaged
     (BB n=7 median 200bps, B n=6 median 250bps). Fix: values-only re-export from the terminal.
  2. YAS floors/market marks pending: photos exist only in the Drive folder. Fix: sync the
     Transportation & Logistics folder to the local project and transcribe.
- Validation: validation_report.md in this folder.
""")
print("deals:", len(deals), "| buckets:", deals["rating_bucket"].value_counts().to_dict())
print("comps kept:", len(kept), "| BB median:", kept[kept.rating_bucket=='BB'].spread_bps.median(),
      "| B median:", kept[kept.rating_bucket=='B'].spread_bps.median())
