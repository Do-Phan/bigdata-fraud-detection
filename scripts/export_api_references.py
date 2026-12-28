"""Xuất tệp tham chiếu tĩnh cho FastAPI Prototype (KHÔNG huấn luyện ML cục bộ).

Tạo 2 tệp JSON nhỏ (~5-10 KB) để API có thể chạy Data Repair 5 bước và
phân tích ngưỡng chi phí trên cloud ngay cả khi exports/*.csv & data/ bị gitignore:
  1. prototype/api/repair_reference.json
  2. prototype/api/threshold_data.json
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
EXPORT_DIR = ROOT / "exports"
API_DIR = ROOT / "prototype" / "api"

NUM_COLS = [
    "card1", "card2", "card3", "card5", "addr1", "dist1",
    "C1", "C2", "C13", "C14", "D1", "D10", "D15",
]
CHECK_MISSING_COLS = [
    "card2", "card3", "card4", "card5", "card6", "addr1", "dist1",
    "P_emaildomain", "D1", "D10", "D15", "DeviceType", "id_30", "id_31",
]
MISSING_INDICATOR_COLS = [
    "is_miss_dist1", "is_miss_addr1", "is_miss_id30", "is_miss_card2", "is_miss_D15",
]


def _map_os(val: object) -> str:
    if pd.isna(val):
        return "unknown"
    s = str(val).strip().lower()
    if not s:
        return "unknown"
    if "windows" in s or "win" in s:
        return "Windows"
    if "ios" in s:
        return "iOS"
    if "android" in s:
        return "Android"
    if "mac" in s:
        return "macOS"
    return "Other"


def _map_browser(val: object) -> str:
    if pd.isna(val):
        return "unknown"
    s = str(val).strip().lower()
    if not s:
        return "unknown"
    if "chrome" in s or "chromium" in s:
        return "Chrome"
    if "safari" in s:
        return "Safari"
    if "firefox" in s:
        return "Firefox"
    if "edge" in s:
        return "Edge"
    return "Other"


def _smoothed_rates(df: pd.DataFrame, col: str, global_rate: float, prior: float = 25.0) -> dict[str, dict[str, Any]]:
    grp = df.groupby(col)["isFraud"].agg(["count", "sum"])
    out: dict[str, dict[str, Any]] = {}
    for key, row in grp.iterrows():
        cnt = int(row["count"])
        pos = int(row["sum"])
        rate = (pos + prior * global_rate) / (cnt + prior)
        out[str(key)] = {
            "count": cnt,
            "fraud_rate": round(float(rate), 6),
        }
    return out


def _missing_bucket(mc: int) -> str:
    if mc <= 2:
        return "0-2"
    if mc <= 5:
        return "3-5"
    if mc <= 8:
        return "6-8"
    return "9+"


def _amt_bucket(amt: float) -> str:
    if amt < 30.0:
        return "<30"
    if amt < 100.0:
        return "30-100"
    if amt < 300.0:
        return "100-300"
    if amt < 1000.0:
        return "300-1000"
    return ">=1000"


def build_repair_reference() -> dict[str, Any]:
    tx_df = pd.read_csv(DATA_DIR / "train_transaction.csv")
    id_df = pd.read_csv(DATA_DIR / "train_identity.csv")
    df = tx_df.merge(id_df, on="TransactionID", how="left")

    global_rate = float(df["isFraud"].mean())

    # Đếm missing_count trên đúng 14 cột kiểm định trước khi điền khuyết
    df["missing_count"] = df[CHECK_MISSING_COLS].isna().sum(axis=1).astype(int)
    df["ProductCD_clean"] = df["ProductCD"].fillna("missing").astype(str)
    df["card4_clean"] = df["card4"].fillna("missing").astype(str)
    df["card6_clean"] = df["card6"].fillna("missing").astype(str)
    df["DeviceType_clean"] = df["DeviceType"].fillna("missing").astype(str)
    df["os_family"] = df["id_30"].map(_map_os)
    df["browser_family"] = df["id_31"].map(_map_browser)

    # Sửa D* âm về 0 trước khi tính trung vị (khớp NB02/NB03)
    for dcol in ("D1", "D10", "D15"):
        df[dcol] = df[dcol].where(df[dcol].isna() | (df[dcol] >= 0), 0.0)

    valid_amt = df["TransactionAmt"].where(df["TransactionAmt"] > 0)
    df["_amt_valid"] = valid_amt

    # P99.9 theo ProductCD
    p999_by_prod = {
        str(k): round(float(v), 4)
        for k, v in df.groupby("ProductCD_clean")["_amt_valid"].quantile(0.999).dropna().items()
    }
    global_p999 = round(float(valid_amt.quantile(0.999)), 4)

    # Global medians
    global_medians: dict[str, float] = {
        "TransactionAmt": round(float(valid_amt.median()), 4),
    }
    for col in NUM_COLS:
        med = df[col].median()
        global_medians[col] = round(float(med), 4) if pd.notna(med) else 0.0

    # Group medians theo (ProductCD, card4)
    group_medians: dict[str, dict[str, float]] = {}
    agg_cols = ["_amt_valid"] + NUM_COLS
    for (prod, c4), grp in df.groupby(["ProductCD_clean", "card4_clean"]):
        key = f"{prod}|{c4}"
        med_map: dict[str, float] = {}
        for c in agg_cols:
            out_name = "TransactionAmt" if c == "_amt_valid" else c
            m = grp[c].median()
            if pd.notna(m):
                med_map[out_name] = round(float(m), 4)
        group_medians[key] = med_map

    # Tỷ lệ gian lận thực nghiệm làm nền tảng chấm điểm giải thích được trong Sandbox
    df["missing_bucket"] = df["missing_count"].map(_missing_bucket)
    df["amt_bucket"] = df["TransactionAmt"].fillna(global_medians["TransactionAmt"]).map(_amt_bucket)

    fraud_rates = {
        "ProductCD": _smoothed_rates(df, "ProductCD_clean", global_rate),
        "card4": _smoothed_rates(df, "card4_clean", global_rate),
        "card6": _smoothed_rates(df, "card6_clean", global_rate),
        "DeviceType": _smoothed_rates(df, "DeviceType_clean", global_rate),
        "os_family": _smoothed_rates(df, "os_family", global_rate),
        "browser_family": _smoothed_rates(df, "browser_family", global_rate),
        "missing_bucket": _smoothed_rates(df, "missing_bucket", global_rate),
        "amt_bucket": _smoothed_rates(df, "amt_bucket", global_rate),
    }

    return {
        "meta": {
            "source": "IEEE-CIS Fraud Detection (OpenML 46858)",
            "total_rows": int(len(df)),
            "global_fraud_rate": round(global_rate, 6),
            "numeric_cols": NUM_COLS,
            "check_missing_cols": CHECK_MISSING_COLS,
            "missing_indicator_cols": MISSING_INDICATOR_COLS,
        },
        "global_p999": global_p999,
        "p999_caps_by_product": p999_by_prod,
        "global_medians": global_medians,
        "group_medians": group_medians,
        "fraud_rates": fraud_rates,
    }


def build_threshold_data() -> dict[str, Any]:
    tc_path = EXPORT_DIR / "threshold_cost_analysis.csv"
    tc = pd.read_csv(tc_path)
    items = [
        {
            "threshold": round(float(r["threshold"]), 4),
            "precision": round(float(r["precision"]), 6),
            "recall": round(float(r["recall"]), 6),
            "f1": round(float(r["f1"]), 6),
            "total_cost": round(float(r["total_cost"]), 2),
            "normalized_cost": round(float(r["normalized_cost"]), 6),
        }
        for _, r in tc.iterrows()
    ]
    opt_cost_row = min(items, key=lambda x: x["total_cost"])
    best_f1_row = max(items, key=lambda x: x["f1"])
    default_row = min(items, key=lambda x: abs(x["threshold"] - 0.5))

    return {
        "model": "LightGBM (M5 Repaired)",
        "cost_fn": 150.0,
        "cost_fp": 5.0,
        "default_threshold": default_row["threshold"],
        "default_cost": default_row["total_cost"],
        "optimal_cost_threshold": opt_cost_row["threshold"],
        "optimal_cost": opt_cost_row["total_cost"],
        "cost_savings_pct": round(
            (default_row["total_cost"] - opt_cost_row["total_cost"]) / default_row["total_cost"] * 100.0,
            2,
        ),
        "best_f1_threshold": best_f1_row["threshold"],
        "best_f1": best_f1_row["f1"],
        "items": items,
    }


def main() -> None:
    API_DIR.mkdir(parents=True, exist_ok=True)
    ref = build_repair_reference()
    ref_path = API_DIR / "repair_reference.json"
    ref_path.write_text(json.dumps(ref, indent=2, ensure_ascii=False), encoding="utf-8")

    th = build_threshold_data()
    th_path = API_DIR / "threshold_data.json"
    th_path.write_text(json.dumps(th, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Wrote {ref_path.name}: {ref_path.stat().st_size:,} bytes | groups={len(ref['group_medians'])}")
    print(f"Wrote {th_path.name}: {th_path.stat().st_size:,} bytes | rows={len(th['items'])}")


if __name__ == "__main__":
    main()
