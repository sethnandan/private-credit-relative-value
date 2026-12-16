"""Package-level validator for the live student data packages (Week 8 feedback).

Seven checks:
1. all required files exist
2. all required columns exist
3. deal IDs reconcile across files
4. numeric fields parse correctly
5. missing values are explicitly flagged
6. estimated fields are labeled estimated_overlay
7. the live model is not using stale root pipeline files (manifest paths resolve inside the
   package; stale predecessors are quarantined)

Writes validation_report.md (+ .csv) into each package folder. Exit code 0 iff all pass.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
STALE_DIR = ROOT / "bloomberg_data" / "Pipeline" / "_stale_quarantined"

PKGS = {
    "live_student": {"prefix": "", "manifest": "manifest_live_student.json", "n_deals": 10},
    "live_student_hc": {"prefix": "health_care_", "manifest": "manifest_live_student_hc.json", "n_deals": 11},
    "live_student_tl": {"prefix": "tl_", "manifest": "manifest_live_student_tl.json", "n_deals": 15},
}

REQ_COLS = {
    "deal_terms": ["as_of_date", "deal_id", "issuer_id", "deal_name", "sector", "rating_bucket",
                    "benchmark_id", "market_spread_bps", "all_in_yield_pct", "price_pct", "doc_score",
                    "liquidity_score", "lien", "currency", "spread_floor_bps", "rating_bucket_method",
                    "rating_notes", "rating_bucket_source", "doc_score_source", "liquidity_score_source"],
    "issuer_fundamentals": ["as_of_date", "issuer_id", "revenue_usd_mm", "ebitda_usd_mm",
                             "debt_to_ebitda", "interest_coverage", "ebitda_margin_pct",
                             "sponsor_quality_score", "covenant_headroom_pct",
                             "free_cash_flow_margin_pct", "source_label", "estimation_rules"],
    "liquid_comparables": ["as_of_date", "comparable_id", "sector", "rating_bucket", "instrument_type",
                            "spread_bps", "yield_pct", "price_pct", "liquidity_score", "duration_years"],
    "benchmark_curves": ["as_of_date", "benchmark_id", "rating_bucket", "benchmark_name",
                          "benchmark_spread_bps", "benchmark_yield_pct"],
}
NUMERIC = {
    "deal_terms": ["market_spread_bps", "all_in_yield_pct", "price_pct", "doc_score", "liquidity_score"],
    "issuer_fundamentals": ["revenue_usd_mm", "ebitda_usd_mm", "debt_to_ebitda", "interest_coverage",
                             "sponsor_quality_score", "covenant_headroom_pct"],
    "liquid_comparables": ["spread_bps", "price_pct", "liquidity_score", "duration_years"],
    "benchmark_curves": ["benchmark_spread_bps", "benchmark_yield_pct"],
}
ALLOWED_MISSING = {  # (table, column) -> reason documented in field dictionary
    ("deal_terms", "spread_floor_bps"): "missing_not_used per field dictionary (blank on YAS / photos pending)",
    ("liquid_comparables", "yield_pct"): "documented per field dictionary (BVAL gap or damaged TL workbook)",
    ("liquid_comparables", "price_pct"): "TL only: damaged workbook, member-level values unresolved; re-export required",
    ("liquid_comparables", "liquidity_score"): "TL only: damaged workbook; documented in field dictionary",
    ("liquid_comparables", "duration_years"): "TL only: damaged workbook; documented in field dictionary",
}

def run(pkg: str, cfg: dict) -> bool:
    out = ROOT / pkg
    P = cfg["prefix"]
    results: list[tuple[str, str, str]] = []
    def rec(check, ok, detail):
        results.append((check, "PASS" if ok else "FAIL", detail))
        return ok

    ok_all = True
    # 1. files exist -----------------------------------------------------------------
    required = [f"{P}deal_terms.csv", f"{P}issuer_fundamentals.csv", f"{P}liquid_comparables.csv",
                f"{P}benchmark_curves.csv",
                (f"{P}field_dictionary.csv" if P else "field_dictionary.csv"),
                cfg["manifest"], "package_manifest.csv", "ACTIVE_PACKAGE.md"]
    missing = [f for f in required if not (out / f).exists()]
    ok_all &= rec("required_files_exist", not missing,
                  "all present" if not missing else f"missing: {missing}")
    if missing:
        write(out, results); return False

    tables = {t: pd.read_csv(out / f"{P}{t}.csv") for t in REQ_COLS}
    # 2. columns exist ---------------------------------------------------------------
    col_missing = {t: [c for c in cols if c not in tables[t].columns] for t, cols in REQ_COLS.items()}
    col_missing = {t: m for t, m in col_missing.items() if m}
    ok_all &= rec("required_columns_exist", not col_missing,
                  "all present" if not col_missing else str(col_missing))
    # 3. deal IDs reconcile ----------------------------------------------------------
    dt = tables["deal_terms"]; fu = tables["issuer_fundamentals"]
    dup = dt["deal_id"].duplicated().sum()
    iss_match = set(dt["issuer_id"].astype(str)) == set(fu["issuer_id"].astype(str))
    same_asof = set(dt["as_of_date"]) == set(fu["as_of_date"])
    bmk_ok = set(dt["benchmark_id"]).issubset(set(tables["benchmark_curves"]["benchmark_id"]))
    bucket_ok = set(dt["rating_bucket"]).issubset(set(tables["liquid_comparables"]["rating_bucket"]))
    ok3 = (dup == 0 and len(dt) == cfg["n_deals"] and iss_match and same_asof and bmk_ok and bucket_ok)
    ok_all &= rec("deal_ids_reconcile", ok3,
                  f"{len(dt)} deals, 0 duplicates; issuer_ids match fundamentals 1:1; as_of aligned; "
                  f"every benchmark_id and rating_bucket resolves" if ok3 else
                  f"dup={dup} n={len(dt)} issuers_match={iss_match} asof={same_asof} bmk={bmk_ok} bucket={bucket_ok}")
    # 4. numerics parse --------------------------------------------------------------
    bad = []
    for t, cols in NUMERIC.items():
        for c in cols:
            coerced = pd.to_numeric(tables[t][c], errors="coerce")
            n_bad = int((coerced.isna() & tables[t][c].notna()).sum())
            if n_bad: bad.append(f"{t}.{c}: {n_bad} unparseable")
    ok_all &= rec("numeric_fields_parse", not bad, "all numeric" if not bad else "; ".join(bad))
    # 5. missing values explicitly flagged -------------------------------------------
    unexplained = []
    for t in REQ_COLS:
        for c in REQ_COLS[t]:
            n = int(tables[t][c].isna().sum())
            if n and (t, c) not in ALLOWED_MISSING:
                unexplained.append(f"{t}.{c}: {n}")
    flagged = [f"{t}.{c}: {int(tables[t][c].isna().sum())} missing -> {why}"
               for (t, c), why in ALLOWED_MISSING.items() if c in tables[t].columns
               and int(tables[t][c].isna().sum()) > 0]
    ok_all &= rec("missing_values_flagged", not unexplained,
                  ("no unexplained missing; documented: " + ("; ".join(flagged) if flagged else "none"))
                  if not unexplained else "UNEXPLAINED: " + "; ".join(unexplained))
    # 6. estimated fields labeled ----------------------------------------------------
    fu_ok = (fu["source_label"] == "estimated_overlay").all()
    dt_ok = ((dt["doc_score_source"] == "estimated_overlay").all()
             and (dt["liquidity_score_source"] == "estimated_overlay").all()
             and dt["rating_bucket_source"].isin(["estimated_overlay", "agency_sp_coarsened"]).all())
    fd = pd.read_csv(out / (f"{P}field_dictionary.csv" if P else "field_dictionary.csv"))
    fd_ok = set(fd.columns) == {"field_name", "observed_or_estimated", "source_file", "source_system",
                                 "source_field_or_function", "as_of_date", "transformation",
                                 "estimation_rule", "missing_value_rule", "quality_flag"}
    est_rows = fd[fd["observed_or_estimated"].str.startswith("estimated")]
    rules_ok = est_rows["estimation_rule"].str.len().gt(10).all()
    ok6 = bool(fu_ok and dt_ok and fd_ok and rules_ok)
    ok_all &= rec("estimated_fields_labeled_estimated_overlay", ok6,
                  f"issuer_fundamentals: {len(fu)}/{len(fu)} rows source_label=estimated_overlay; "
                  f"deal_terms overlay columns labeled; field dictionary in required 10-column schema "
                  f"with an estimation_rule for all {len(est_rows)} estimated fields" if ok6 else
                  f"fu={fu_ok} dt={dt_ok} fd_schema={fd_ok} rules={rules_ok}")
    # 7. not using stale root pipeline files -----------------------------------------
    man = json.loads((out / cfg["manifest"]).read_text())
    paths = [(out / spec["path"]).resolve() for spec in man["tables"].values()]
    inside = all(str(p).startswith(str(out.resolve())) for p in paths)
    exist = all(p.exists() for p in paths)
    stale_gone = STALE_DIR.exists() and not any(
        (ROOT / "bloomberg_data" / "Pipeline" / f).exists()
        for f in ["deal_terms.csv", "liquid_comparables.csv", "benchmark_curves.csv"])
    ok7 = bool(inside and exist and stale_gone)
    ok_all &= rec("no_stale_root_pipeline_files", ok7,
                  "manifest resolves every table inside this package; stale root Pipeline CSVs are "
                  "quarantined in _stale_quarantined/" if ok7 else
                  f"inside={inside} exist={exist} stale_quarantined={stale_gone}")
    write(out, results)
    return bool(ok_all)


def write(out: Path, results):
    df = pd.DataFrame(results, columns=["check", "status", "detail"])
    df.to_csv(out / "validation_report.csv", index=False)
    n_pass = (df["status"] == "PASS").sum()
    lines = [f"# Validation Report — {out.name}", "",
             f"Result: **{'ALL CHECKS PASS' if n_pass == len(df) else 'FAILURES PRESENT'}** "
             f"({n_pass}/{len(df)})", "",
             "| # | Check | Status | Detail |", "| --- | --- | --- | --- |"]
    for i, (c, s, d) in enumerate(results, 1):
        lines.append(f"| {i} | {c} | {s} | {d} |")
    lines += ["", "Run by `validate_live_package.py`. If any check fails, fix the live package "
              "before changing the model.", ""]
    (out / "validation_report.md").write_text("\n".join(lines))


if __name__ == "__main__":
    ok = True
    for pkg, cfg in PKGS.items():
        r = run(pkg, cfg)
        print(f"{pkg}: {'ALL PASS' if r else 'FAIL'}")
        ok &= r
    sys.exit(0 if ok else 1)
