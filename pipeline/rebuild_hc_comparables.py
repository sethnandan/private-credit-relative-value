"""Rebuild health_care_liquid_comparables.csv from comparables_table.xlsx (observed margins).

Upgrade over the prior build (which used Comparables_RV.xlsx yields):
- spread_bps is now the OBSERVED contractual margin (FIW 'Curr. Margin') — rule R-HCSPR-1
  (derive margin from coupon) is retired for rows covered here.
- adds observed payment rank and covenant-lite flags; restricts to 1st-lien comps to match deals.
- maturity/duration joined from Comparables_RV.xlsx (same 1,824-row FIW export, row-aligned).
Field dictionary rows updated accordingly; everything else (R-OUT-1, R-HCLIQ-1, bucket
coarsening) unchanged.
"""
from __future__ import annotations
import numpy as np
import openpyxl
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "live_student_hc"
AS_OF = "2026-07-21"


def load(sheetfile):
    wb = openpyxl.load_workbook(ROOT / "bloomberg_data" / "Health Care Facilities" / "Comparables" / sheetfile,
                                data_only=True)
    ws = wb["FIW Data"]
    hdr = [c.value for c in ws[1]]
    return pd.DataFrame([dict(zip(hdr, r)) for r in ws.iter_rows(min_row=2, values_only=True)])


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return np.nan


def moody_bucket(r: str) -> str | None:
    r = (r or "").strip()
    if not r or r in ("N.A.", "#N/A", "None", "nan", "WR", "NR"):
        return None
    for pre, b in [("Caa", "CCC"), ("Ca", "CCC"), ("Baa", "BBB"), ("Ba", "BB"),
                   ("Aaa", "IG"), ("Aa", "IG"), ("B", "B"), ("A", "IG"), ("C", "CCC")]:
        if r.startswith(pre):
            return b
    return None


tbl = load("comparables_table.xlsx")
rv = load("Comparables_RV.xlsx")
assert len(tbl) == len(rv), "row counts differ"
# join maturity/S&P by Security ID (maturity is a property of the security, so
# first-occurrence dedupe is safe even though the FIW grouping repeats some IDs)
rv_by_id = (rv[rv["Security ID"].notna()]
            .drop_duplicates("Security ID")
            .set_index("Security ID")[["Maturity Date", "S&P Rating"]])

m = tbl[tbl["Security ID"].notna()].copy()
m["spread_bps"] = m["Curr. Margin"].map(num)
m["price_pct"] = m["Price"].map(num)
m["yield_pct"] = m["Yield"].map(num)
m["dm_3yr_bid_bps"] = m["3-Yr Bid DM"].map(num).round(1)
def sp_bucket(r):
    r = (str(r) or "").strip().rstrip("+-").replace("*", "").strip()
    if not r or r in ("N.A.", "#N/A", "None", "nan", "NR"):
        return None
    for pre, b in [("CCC", "CCC"), ("CC", "CCC"), ("BBB", "BBB"), ("BB", "BB"),
                   ("AAA", "IG"), ("AA", "IG"), ("B", "B"), ("A", "IG"), ("C", "CCC")]:
        if r.startswith(pre):
            return b
    return None

m["sp_raw_join"] = m["Security ID"].map(rv_by_id["S&P Rating"])
m["bucket"] = [moody_bucket(str(mo)) or sp_bucket(sp)
               for mo, sp in zip(m["Moody's Rating"], m["sp_raw_join"])]
m["payment_rank"] = m["Normalized Pmt Rank"].astype(str)
m["covenant_lite"] = m["Covenant Lite"].astype(str)
mat = pd.to_datetime(m["Security ID"].map(rv_by_id["Maturity Date"]), errors="coerce")
m["duration_years"] = ((mat - pd.Timestamp(AS_OF)).dt.days / 365.25).round(3)
m["sp_rating_raw"] = m["Security ID"].map(rv_by_id["S&P Rating"])
m["security"] = m["Security"]

first_lien = m["payment_rank"].str.contains("1st", na=False)
comps = pd.DataFrame({
    "as_of_date": AS_OF,
    "comparable_id": m["Security ID"],
    "sector": "Health Care",
    "rating_bucket": m["bucket"],
    "instrument_type": "Term Loan",
    "spread_bps": m["spread_bps"],
    "yield_pct": m["yield_pct"].round(4),
    "price_pct": m["price_pct"],
    "liquidity_score": m["price_pct"].clip(60, 98).sub(60).div(38).mul(100).round(1),  # R-HCLIQ-1
    "duration_years": m["duration_years"],
    "dm_3yr_bid_bps": m["dm_3yr_bid_bps"],
    "payment_rank": m["payment_rank"],
    "covenant_lite": m["covenant_lite"],
    "sector_raw": "Healthcare (FIW comparables_table.xlsx, BCLASS Level 4)",
    "moody_rating_raw": m["Moody's Rating"],
    "sp_rating_raw": m["sp_rating_raw"],
    "security": m["security"],
    "spread_basis": "observed Curr. Margin (FIW); replaces derived R-HCSPR-1 basis",
})
missing = comps["spread_bps"].isna() | comps["price_pct"].isna() | comps["rating_bucket"].isna()
outlier = (comps["yield_pct"] > 30) | (comps["price_pct"] < 70)
not_first_lien = ~first_lien
comps["outlier_flag"] = outlier
reason = np.select(
    [missing, not_first_lien.values & ~missing, outlier & ~missing & ~not_first_lien.values],
    ["missing field", "not 1st lien (deals are 1L)", "outlier R-OUT-1"], default="")
excl_mask = missing | outlier | not_first_lien.values
comps.assign(exclusion_reason=reason)[excl_mask].to_csv(OUT / "health_care_comparables_excluded.csv", index=False)
kept = comps[~excl_mask]
kept.to_csv(OUT / "health_care_liquid_comparables.csv", index=False)
print(f"kept {len(kept)} of {len(comps)} | buckets: {kept['rating_bucket'].value_counts().to_dict()}")
print("B median spread:", kept[kept.rating_bucket == 'B'].spread_bps.median(),
      "| CCC median:", kept[kept.rating_bucket == 'CCC'].spread_bps.median(),
      "| BB median:", kept[kept.rating_bucket == 'BB'].spread_bps.median())

# ---- field dictionary updates ----
fdp = OUT / "health_care_field_dictionary.csv"
fd = pd.read_csv(fdp, keep_default_na=False)
i = fd["field_name"] == "comparables: spread_bps/yield_pct/price_pct"
fd.loc[i, "observed_or_estimated"] = "observed"
fd.loc[i, "source_file"] = "Health Care Facilities/Comparables/comparables_table.xlsx (+ Comparables_RV.xlsx for maturity)"
fd.loc[i, "source_field_or_function"] = "FIW <GO> — Curr. Margin (observed contractual margin); Price; Yield"
fd.loc[i, "transformation"] = ("normalized to canonical columns; spread is the observed margin (prior derived "
                                 "R-HCSPR-1 basis retired); restricted to 1st-lien comps; outliers excluded via R-OUT-1")
new_rows = pd.DataFrame([
    {"field_name": "comparables: payment_rank / covenant_lite / dm_3yr_bid_bps", "observed_or_estimated": "observed",
     "source_file": "Health Care Facilities/Comparables/comparables_table.xlsx", "source_system": "Bloomberg Terminal",
     "source_field_or_function": "FIW <GO> — Normalized Pmt Rank; Covenant Lite; 3-Yr Bid DM", "as_of_date": AS_OF,
     "transformation": "verbatim extra columns; non-1st-lien rows excluded to match 1L deals",
     "estimation_rule": "n/a", "missing_value_rule": "rows without payment rank excluded", "quality_flag": "ok"},
])
fd = pd.concat([fd, new_rows], ignore_index=True)
fd.to_csv(fdp, index=False)
print("field dictionary updated:", len(fd), "rows")
