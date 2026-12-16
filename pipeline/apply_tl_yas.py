"""Apply the transcribed T&L YAS photos to the live_student_tl package.

Fills the last observed gaps from the 15 YAS screenshots (synced from Drive to the
local project folder on 2026-08-09 and transcribed):
  - spread_floor_bps: OBSERVED for all 15 deals (0 for most; 50 SIGLN/ODLOTE; 75 STGWAR/PSLOGI/MAGWOR)
  - price_pct: OBSERVED BVAL market price (replaces Issue Price basis)
  - all_in_yield_pct: OBSERVED YAS yield (replaces coupon proxy)
  - dm_bps: OBSERVED discount margin (new column)
  - rating buckets re-evaluated under R-RATING-1-TL at the observed market price:
      STGWAR (px 36.35) and ODLOTE (px 81.75) -> CCC (px <= 90)
  - fundamentals recomputed under the same rules with the observed market price
  - a documented CCC anchor row (ICE BofA CCC index OAS, FRED) is added to the
    comparables so CCC deals anchor to observed public CCC risk instead of falling
    back to the sector median (rule R-CCC-ANCHOR-TL). The damaged workbook has no
    surviving CCC comps; the index is the best observed CCC anchor available.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "live_student_tl"
AS_OF = "2026-07-30"
PHOTO_DIR = "Transportation & Logistics/Transportation & Logistics/Yield & Spread"

# (loan_id, ticker, photo, index, floor_bps, price_bval, yield_yas, dm_bps, bval_bid, bval_ask)
T = [
    ("BL5004512", "ATLAVI TL B 1L USD",  "IMG_6005.HEIC", "TSFR1M",  0,  100.500,  6.1147,  238.38, 100.250, 100.500),
    ("BL5688355", "ATSG TL B 1L USD",    "IMG_6007.HEIC", "TSFR1M",  0,  100.250,  5.6781,  194.73,  99.875, 100.250),
    ("BL5337896", "SIGLN TL B2 1L USD",  "IMG_6010.HEIC", "TSFR3M", 50,  100.500,  6.1974,  237.47, 100.250, 100.500),
    ("BL4731347", "KEADGR TL B4 1L USD", "IMG_6013.HEIC", "TSFR1M",  0,  100.625,  6.7080,  297.71, 100.000, 100.625),
    ("BL5664315", "AITWOR TL B 1L USD",  "IMG_6016.HEIC", "TSFR1M",  0,  100.000,  7.9803,  424.95,  99.875, 100.000),
    ("BL4990570", "AAWW TL B 1L USD",    "IMG_6019.HEIC", "TSFR3M",  0,  100.500,  6.6591,  283.64, 100.125, 100.500),
    ("BL5279189", "ALSN TL B 1L USD",    "IMG_6022.HEIC", "TSFR1M",  0,  100.625,  5.3629,  163.20, 100.250, 100.625),
    ("BL5672235", "PODLLC TL B 1L USD",  "IMG_6025.HEIC", "TSFR1M",  0,   97.125,  8.9827,  525.18,  96.750,  97.125),
    ("BL5509247", "ECHO TL B 1L USD",    "IMG_6028.HEIC", "TSFR1M",  0,   97.250,  9.5529,  582.35,  96.375,  97.250),
    ("BL3902238", "STGWAR TL 1L USD",    "IMG_6031.HEIC", "TSFR3M", 75,   36.352, 86.1052, 8228.25,  32.000,  36.352),
    ("BL4330736", "ODLOTE TL B 1L USD",  "IMG_6034.HEIC", "TSFR1M", 50,   81.750, 26.2663, 2253.55,  80.500,  81.750),
    ("BL5699709", "BOLMAR TL B 1L USD",  "IMG_6037.HEIC", "TSFR1M",  0,  100.750,  6.0966,  236.58, 100.375, 100.750),
    ("BL5680774", "MODAVI TL B 1L USD",  "IMG_6040.HEIC", "TSFR1M",  0,  101.250,  6.5002,  276.93, 100.250, 101.250),
    ("BL5173820", "PSLOGI TL B 1L USD",  "IMG_6043.HEIC", "TSFR1M", 75,  100.750,  6.8535,  312.26, 100.375, 100.750),
    ("BL3848225", "MAGWOR TL 1L USD",    "IMG_6046.HEIC", "US0001M", 75,  99.625, 10.6359,  567.58,  98.750,  99.625),
]
tr = pd.DataFrame(T, columns=["loan_id", "ticker", "source_photo", "base_rate_index",
                               "spread_floor_bps", "price_pct", "yield_pct", "dm_bps",
                               "bval_bid", "bval_ask"])
tr.insert(0, "as_of_date", AS_OF)
tr["source_photo_dir"] = PHOTO_DIR
tr["note"] = ""
tr.loc[tr.loan_id == "BL3848225", "note"] = "IMG_6047.HEIC is a duplicate shot of the same YAS screen"
tr.to_csv(OUT / "tl_yas_transcription.csv", index=False)
print("transcription written:", len(tr), "rows")

# ---- deal terms ---------------------------------------------------------------------------
def bucket_tl(margin, px):
    if margin >= 700 or px <= 90: return "CCC"
    if margin <= 250 and px >= 99: return "BB"
    return "B"

BUCKET_TO_BENCHMARK = {"BB": "BAMLH0A1HYBB", "B": "BAMLH0A2HYB", "CCC": "BAMLH0A3HYC"}

dt = pd.read_csv(OUT / "tl_deal_terms.csv")
m = tr.set_index("loan_id")
assert set(dt["loan_id"]) == set(m.index), "loan_id mismatch between deal terms and transcription"
old_px = dt.set_index("loan_id")["price_pct"]

for col_src, col_dst in [("spread_floor_bps", "spread_floor_bps"), ("price_pct", "price_pct"),
                          ("yield_pct", "all_in_yield_pct"), ("dm_bps", "dm_bps"),
                          ("base_rate_index", "base_rate_index"), ("source_photo", "yas_source_photo")]:
    dt[col_dst] = dt["loan_id"].map(m[col_src])
dt["price_basis"] = "BVAL market price (YAS photo, trade date 07/30/26); replaces Issue Price basis"
dt["spread_floor_source"] = "observed (YAS Index Floor)"

reclass = []
for i, r in dt.iterrows():
    b = bucket_tl(r["market_spread_bps"], r["price_pct"])
    if b != r["rating_bucket"]:
        reclass.append(f"{r['deal_name']}: {r['rating_bucket']} -> {b} (market px {r['price_pct']})")
    dt.loc[i, "rating_bucket"] = b
    dt.loc[i, "benchmark_id"] = BUCKET_TO_BENCHMARK[b]
    dt.loc[i, "rating_notes"] = (f"R-RATING-1-TL at OBSERVED market price: margin "
                                  f"{r['market_spread_bps']:.0f}bps, BVAL px {r['price_pct']} -> {b}. "
                                  f"(At issue price the bucket was {r['rating_bucket']}.)")
dt["market_distress_flag"] = (dt["all_in_yield_pct"] > 30) | (dt["price_pct"] < 70)
dt.to_csv(OUT / "tl_deal_terms.csv", index=False)
print("deal terms updated; reclassified:", reclass)
print("distress-flagged:", dt.loc[dt.market_distress_flag, "deal_name"].tolist())

# ---- fundamentals recomputed at observed market price -------------------------------------
def lev_tl(margin, px):
    if margin <= 200: lev = 3.5
    elif margin <= 275: lev = 4.0
    elif margin <= 350: lev = 4.5
    elif margin <= 450: lev = 5.0
    elif margin <= 550: lev = 5.5
    else: lev = 5.8
    if px >= 99.5: lev -= 0.2
    return round(lev, 1)

frows = []
for _, r in dt.iterrows():
    lev = lev_tl(r["market_spread_bps"], r["price_pct"])
    cpn = r["coupon_pct"]
    ebitda = round(r["agg_amt_out_usd"] / 1e6 / lev, 1)
    frows.append({
        "as_of_date": AS_OF, "issuer_id": r["issuer_id"],
        "revenue_usd_mm": round(ebitda / 0.15, 1), "ebitda_usd_mm": ebitda,
        "debt_to_ebitda": lev, "interest_coverage": round(1 / (lev * cpn / 100), 2),
        "ebitda_margin_pct": 15.0, "sponsor_quality_score": 0.65,
        "covenant_headroom_pct": 20 - (5 if lev >= 5.5 else 0),
        "free_cash_flow_margin_pct": round(15.0 - lev * cpn * 0.15 - 6.0, 1),
        "source_label": "estimated_overlay",
        "estimation_rules": ("R-LEV-1-TL(at observed market px);R-EBITDA-1-TL;R-REV-1-TL;"
                              "R-COV-1;R-SPON-2;R-HEAD-1;R-FCF-1-TL"),
    })
pd.DataFrame(frows).to_csv(OUT / "tl_issuer_fundamentals.csv", index=False)
print("fundamentals recomputed at observed market price")

# ---- CCC anchor row in comparables --------------------------------------------------------
cp = pd.read_csv(OUT / "tl_liquid_comparables.csv")
cp = cp[cp["comparable_id"] != "TL_CCC_INDEX_ANCHOR"]  # idempotent
anchor = {c: np.nan for c in cp.columns}
anchor.update({
    "as_of_date": AS_OF, "comparable_id": "TL_CCC_INDEX_ANCHOR",
    "sector": "Transportation & Logistics", "rating_bucket": "CCC",
    "instrument_type": "Index proxy (not a loan)", "spread_bps": 947.0,
})
if "spread_basis" in cp.columns:
    anchor["spread_basis"] = ("R-CCC-ANCHOR-TL: no CCC 1L comps survive in the damaged workbook; "
                               "CCC anchor = ICE BofA CCC US HY Index OAS (FRED BAMLH0A3HYC, 2026-06-19). "
                               "Observed index level, not a fabricated loan.")
cp = pd.concat([cp, pd.DataFrame([anchor])], ignore_index=True)
cp.to_csv(OUT / "tl_liquid_comparables.csv", index=False)
print("comparables:", len(cp), "rows; buckets:", cp["rating_bucket"].value_counts().to_dict())

# ---- field dictionary ---------------------------------------------------------------------
fdp = OUT / "tl_field_dictionary.csv"
fd = pd.read_csv(fdp, keep_default_na=False)
YAS_SRC = "Transportation & Logistics/Yield & Spread/IMG_6005-6047.HEIC (local project folder; transcribed to tl_yas_transcription.csv)"

i = fd["field_name"] == "spread_floor_bps"
fd.loc[i, "observed_or_estimated"] = "observed"
fd.loc[i, "source_file"] = YAS_SRC
fd.loc[i, "source_field_or_function"] = "YAS <GO> — Index Floor"
fd.loc[i, "transformation"] = "transcribed verbatim from the 15 YAS screens; 0 where the floor field shows 0"
fd.loc[i, "estimation_rule"] = "n/a"
fd.loc[i, "missing_value_rule"] = "none missing (all 15 observed)"
fd.loc[i, "quality_flag"] = "ok"

i = fd["field_name"] == "price_pct"
fd.loc[i, "source_file"] = YAS_SRC
fd.loc[i, "source_field_or_function"] = "YAS <GO> — BVAL Price (trade date 07/30/26)"
fd.loc[i, "transformation"] = ("market price replaces the earlier Issue Price basis; bid/ask preserved in "
                                "tl_yas_transcription.csv")

new_rows = pd.DataFrame([
    {"field_name": "all_in_yield_pct / dm_bps", "observed_or_estimated": "observed",
     "source_file": YAS_SRC, "source_system": "Bloomberg Terminal",
     "source_field_or_function": "YAS <GO> — Yield; DM", "as_of_date": AS_OF,
     "transformation": "yield replaces the earlier coupon proxy; DM added as a new observed column",
     "estimation_rule": "n/a", "missing_value_rule": "none missing", "quality_flag": "ok"},
    {"field_name": "rating_bucket (re-evaluated at market price)", "observed_or_estimated": "estimated_overlay",
     "source_file": "tl_deal_terms.csv", "source_system": "internal rule",
     "source_field_or_function": "R-RATING-1-TL applied at observed BVAL price", "as_of_date": AS_OF,
     "transformation": ("STGWAR (px 36.35) and ODLOTE (px 81.75) reclassified B -> CCC under the px<=90 "
                         "branch; all other buckets unchanged; benchmark_id follows the bucket"),
     "estimation_rule": "R-RATING-1-TL: margin>=700 or px<=90 -> CCC; margin<=250 and px>=99 -> BB; else B",
     "missing_value_rule": "n/a", "quality_flag": "review (rule-based, no agency rating)"},
    {"field_name": "comparables: TL_CCC_INDEX_ANCHOR row", "observed_or_estimated": "observed (index proxy)",
     "source_file": "tl_benchmark_curves.csv (FRED BAMLH0A3HYC)", "source_system": "FRED (non-Bloomberg)",
     "source_field_or_function": "ICE BofA CCC & Lower US HY Index OAS", "as_of_date": "2026-06-19",
     "transformation": ("single CCC anchor row added so CCC deals anchor to observed public CCC risk; "
                         "prevents the model's sector-median fallback (self-anchoring) for buckets with "
                         "no surviving comps in the damaged workbook"),
     "estimation_rule": "R-CCC-ANCHOR-TL", "missing_value_rule": "yield/price/liquidity/duration n/a for an index row",
     "quality_flag": "review (index proxy, not a loan comp)"},
    {"field_name": "market_distress_flag", "observed_or_estimated": "observed-derived",
     "source_file": "tl_deal_terms.csv", "source_system": "internal rule",
     "source_field_or_function": "yield_pct > 30 or price_pct < 70 (same thresholds as comps rule R-OUT-1)",
     "as_of_date": AS_OF, "transformation": "True only for STGWAR (yield 86.1, px 36.35)",
     "estimation_rule": "R-OUT-1 thresholds applied to deals as a flag (deals are NOT excluded, only flagged)",
     "missing_value_rule": "n/a", "quality_flag": "ok"},
])
fd = fd[~fd["field_name"].isin(new_rows["field_name"])]
fd = pd.concat([fd, new_rows], ignore_index=True)
fd.to_csv(fdp, index=False)
print("field dictionary:", len(fd), "rows")

# ---- package manifest + active package ----------------------------------------------------
pm = pd.read_csv(OUT / "package_manifest.csv")
if not (pm["actual_file_in_this_package"] == "tl_yas_transcription.csv").any():
    pm = pd.concat([pm, pd.DataFrame([{
        "required_file": "yas transcription (provenance)",
        "actual_file_in_this_package": "tl_yas_transcription.csv",
        "notes": "15 YAS screens transcribed 2026-08-09: floors, BVAL prices, yields, DMs",
    }])], ignore_index=True)
    pm.to_csv(OUT / "package_manifest.csv", index=False)
print("package manifest rows:", len(pm))
