"""Động cơ Data Repair 5 bước (M1-M5), so sánh Raw/Repaired & chấm điểm Sandbox.

Dùng dữ liệu tham chiếu tĩnh xuất từ tập IEEE-CIS (`repair_reference.json` và
`threshold_data.json`), KHÔNG huấn luyện mô hình ML cục bộ.
"""

from __future__ import annotations

from functools import lru_cache
import json
import math
from pathlib import Path
from typing import Any

API_DIR = Path(__file__).resolve().parent
REF_PATH = API_DIR / "repair_reference.json"
THRESHOLD_PATH = API_DIR / "threshold_data.json"

NUM_COLS = [
    "card1", "card2", "card3", "card5", "addr1", "dist1",
    "C1", "C2", "C13", "C14", "D1", "D10", "D15",
]
CHECK_MISSING_COLS = [
    "card2", "card3", "card4", "card5", "card6", "addr1", "dist1",
    "P_emaildomain", "D1", "D10", "D15", "DeviceType", "id_30", "id_31",
]
DELTA_COLS = ("D1", "D10", "D15")


@lru_cache(maxsize=1)
def load_repair_reference() -> dict[str, Any]:
    return json.loads(REF_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_threshold_data() -> dict[str, Any]:
    return json.loads(THRESHOLD_PATH.read_text(encoding="utf-8"))


def _clean_str(val: Any) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    return s if s else None


def _clean_num(val: Any) -> float | None:
    if val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return None if (math.isnan(f) or math.isinf(f)) else f


def normalize_email(val: Any) -> str:
    s = _clean_str(val)
    if s is None:
        return "unknown"
    low = s.lower()
    return "gmail.com" if low == "googlemail.com" else low


def normalize_os(val: Any) -> str:
    s = _clean_str(val)
    if s is None:
        return "unknown"
    low = s.lower()
    if "windows" in low or "win" in low:
        return "Windows"
    if "ios" in low:
        return "iOS"
    if "android" in low:
        return "Android"
    if "mac" in low:
        return "macOS"
    return "Other"


def normalize_browser(val: Any) -> str:
    s = _clean_str(val)
    if s is None:
        return "unknown"
    low = s.lower()
    if "chrome" in low or "chromium" in low:
        return "Chrome"
    if "safari" in low:
        return "Safari"
    if "firefox" in low:
        return "Firefox"
    if "edge" in low:
        return "Edge"
    return "Other"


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


def _logit(p: float) -> float:
    p_c = min(max(p, 1e-4), 1.0 - 1e-4)
    return math.log(p_c / (1.0 - p_c))


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def _lookup_median(ref: dict[str, Any], prod: str, card4: str, col: str) -> float:
    grp = ref["group_medians"].get(f"{prod}|{card4}") or {}
    if col in grp:
        return float(grp[col])
    return float(ref["global_medians"].get(col, 0.0))


def classify_risk_level(score: float) -> str:
    if score >= 0.7:
        return "high"
    if score >= 0.3:
        return "medium"
    return "low"


def _estimate_empirical_risk(
    ref: dict[str, Any],
    repaired: dict[str, Any],
    missing_count: int,
    flags: list[str],
) -> float:
    """Chấm điểm rủi ro thực nghiệm theo Naive Bayes log-odds có hiệu chuẩn.

    Kết hợp tỷ lệ gian lận thực nghiệm từ IEEE-CIS (ProductCD, card4, card6,
    DeviceType, os_family, browser_family, missing_bucket, amt_bucket) và tín
    hiệu bất thường Data Repair (`fix_invalid_amt`, `clip_amt`, `fix_negative_delta`).
    """
    base_rate = float(ref["meta"]["global_fraud_rate"])
    base_logit = _logit(base_rate)
    rates = ref["fraud_rates"]

    feature_weights = [
        ("ProductCD", str(repaired["ProductCD"]), 1.0),
        ("card4", str(repaired["card4"]), 0.45),
        ("card6", str(repaired["card6"]), 0.65),
        ("DeviceType", str(repaired["DeviceType"]), 0.55),
        ("os_family", str(repaired["os_family"]), 0.45),
        ("browser_family", str(repaired["browser_family"]), 0.45),
        ("missing_bucket", _missing_bucket(missing_count), 0.50),
        ("amt_bucket", _amt_bucket(float(repaired["TransactionAmt"])), 0.45),
    ]

    # Log-odds tổng hợp với damping để tránh quá tự tin khi các thuộc tính tương quan
    log_odds = base_logit
    for grp_name, val, weight in feature_weights:
        grp_map = rates.get(grp_name, {})
        entry = grp_map.get(val)
        if entry is not None:
            feat_logit = _logit(float(entry["fraud_rate"]))
            log_odds += weight * (feat_logit - base_logit)

    # Tín hiệu bất thường từ các bước kiểm tra chất lượng dữ liệu
    if "fix_invalid_amt" in flags:
        log_odds += 1.25
    if "clip_amt" in flags:
        log_odds += 1.40
    if "fix_negative_delta" in flags:
        log_odds += 0.50

    prob = _sigmoid(log_odds)
    return round(min(max(prob, 0.01), 0.99), 4)


def run_sandbox_repair_and_score(raw_payload: dict[str, Any]) -> dict[str, Any]:
    """Chạy đầy đủ quy trình Data Repair M1-M5 trên 1 giao dịch đầu vào và chấm điểm."""
    ref = load_repair_reference()

    # Chuẩn hóa đầu vào gốc (chuỗi rỗng -> None, NaN -> None)
    raw_clean: dict[str, Any] = {}
    str_fields = {"ProductCD", "card4", "card6", "DeviceType", "P_emaildomain", "id_30", "id_31"}
    num_fields = {"TransactionAmt", *NUM_COLS}
    for k, v in raw_payload.items():
        if k in str_fields:
            raw_clean[k] = _clean_str(v)
        elif k in num_fields:
            raw_clean[k] = _clean_num(v)
        else:
            raw_clean[k] = v

    # Bước 0: Ghi nhận tín hiệu khuyết trước khi sửa (M4 + M5)
    missing_count = sum(1 for c in CHECK_MISSING_COLS if raw_clean.get(c) is None)
    missing_indicators = {
        "is_miss_dist1": int(raw_clean.get("dist1") is None),
        "is_miss_addr1": int(raw_clean.get("addr1") is None),
        "is_miss_id30": int(raw_clean.get("id_30") is None),
        "is_miss_card2": int(raw_clean.get("card2") is None),
        "is_miss_D15": int(raw_clean.get("D15") is None),
    }

    flags: list[str] = []
    diff: list[dict[str, Any]] = []

    def _record(field: str, raw_v: Any, rep_v: Any, rule: str) -> None:
        changed = raw_v != rep_v
        diff.append(
            {
                "field": field,
                "raw_value": raw_v,
                "repaired_value": rep_v,
                "changed": changed,
                "rule": rule if changed else "unchanged",
            }
        )

    # Bước 2: Chuẩn hóa chuỗi & phân loại (M1)
    prod = raw_clean.get("ProductCD") or "missing"
    card4 = raw_clean.get("card4") or "missing"
    card6 = raw_clean.get("card6") or "missing"
    device_type = raw_clean.get("DeviceType") or "missing"
    email_clean = normalize_email(raw_clean.get("P_emaildomain"))
    os_family = normalize_os(raw_clean.get("id_30"))
    browser_family = normalize_browser(raw_clean.get("id_31"))

    _record("ProductCD", raw_clean.get("ProductCD"), prod, "fill_categorical")
    _record("card4", raw_clean.get("card4"), card4, "fill_categorical")
    _record("card6", raw_clean.get("card6"), card6, "fill_categorical")
    _record("DeviceType", raw_clean.get("DeviceType"), device_type, "fill_categorical")
    _record("P_emaildomain", raw_clean.get("P_emaildomain"), email_clean, "canonicalize_email")
    _record("id_30 -> os_family", raw_clean.get("id_30"), os_family, "norm_os")
    _record("id_31 -> browser_family", raw_clean.get("id_31"), browser_family, "norm_browser")

    if os_family != "unknown":
        flags.append("norm_os")
    if browser_family != "unknown":
        flags.append("norm_browser")

    # Bước 3: Ngoại lệ miền giá trị TransactionAmt & D* âm (M2)
    raw_amt = raw_clean.get("TransactionAmt")
    p999_cap = float(ref["p999_caps_by_product"].get(prod, ref["global_p999"]))
    if raw_amt is None or raw_amt <= 0.0:
        rep_amt = round(_lookup_median(ref, prod, card4, "TransactionAmt"), 4)
        flags.append("fix_invalid_amt")
        amt_rule = "fix_invalid_amt"
    elif raw_amt > p999_cap:
        rep_amt = round(p999_cap, 4)
        flags.append("clip_amt")
        amt_rule = f"clip_amt (P99.9={p999_cap:.2f})"
    else:
        rep_amt = round(raw_amt, 4)
        amt_rule = "unchanged"
    _record("TransactionAmt", raw_amt, rep_amt, amt_rule)

    # Bước 4: Điền khuyết có điều kiện theo trung vị nhóm (ProductCD, card4) (M3)
    repaired_nums: dict[str, float] = {}
    neg_delta_fixed = False
    for col in NUM_COLS:
        raw_v = raw_clean.get(col)
        if col in DELTA_COLS and raw_v is not None and raw_v < 0.0:
            repaired_nums[col] = 0.0
            neg_delta_fixed = True
            _record(col, raw_v, 0.0, "fix_negative_delta")
        elif raw_v is None:
            med_v = round(_lookup_median(ref, prod, card4, col), 4)
            repaired_nums[col] = med_v
            _record(col, None, med_v, f"group_impute({prod}, {card4})")
        else:
            repaired_nums[col] = round(raw_v, 4)
            _record(col, raw_v, round(raw_v, 4), "unchanged")

    if neg_delta_fixed:
        flags.append("fix_negative_delta")
    if missing_count > 0:
        flags.append("group_impute")

    repaired_output: dict[str, Any] = {
        "ProductCD": prod,
        "TransactionAmt": rep_amt,
        "card4": card4,
        "card6": card6,
        "DeviceType": device_type,
        "P_emaildomain_clean": email_clean,
        "os_family": os_family,
        "browser_family": browser_family,
        "missing_count": missing_count,
        "repair_flags": flags,
        **repaired_nums,
        **missing_indicators,
    }

    score = _estimate_empirical_risk(ref, repaired_output, missing_count, flags)
    risk_level = classify_risk_level(score)

    threshold_decisions = [
        {
            "name": "cost_optimal",
            "threshold": 0.05,
            "decision": "FLAG_FRAUD" if score >= 0.05 else "ALLOW",
            "label": "Tối ưu chi phí vận hành (C_FN=150, C_FP=5)",
        },
        {
            "name": "best_f1",
            "threshold": 0.225,
            "decision": "FLAG_FRAUD" if score >= 0.225 else "ALLOW",
            "label": "Tối ưu cân bằng F1-score",
        },
        {
            "name": "default_050",
            "threshold": 0.50,
            "decision": "FLAG_FRAUD" if score >= 0.50 else "ALLOW",
            "label": "Ngưỡng phân loại mặc định (0.50)",
        },
    ]

    return {
        "raw_input": raw_clean,
        "repaired_output": repaired_output,
        "diff": diff,
        "changed_fields": [row["field"] for row in diff if row["changed"]],
        "repair_flags": flags,
        "missing_count": missing_count,
        "missing_indicators": missing_indicators,
        "estimated_risk_score": score,
        "risk_level": risk_level,
        "scoring_method": "calibrated_empirical_log_odds_v1",
        "threshold_decisions": threshold_decisions,
    }


def _flatten_raw_doc(raw_doc: dict[str, Any]) -> dict[str, Any]:
    card = raw_doc.get("card") or {}
    billing = raw_doc.get("billing") or {}
    email = raw_doc.get("email") or {}
    counts = raw_doc.get("counts") or {}
    deltas = raw_doc.get("deltas") or {}
    identity = raw_doc.get("identity") or {}
    return {
        "TransactionID": raw_doc.get("TransactionID"),
        "isFraud": raw_doc.get("isFraud"),
        "TransactionDT": raw_doc.get("TransactionDT"),
        "TransactionAmt": raw_doc.get("TransactionAmt"),
        "ProductCD": raw_doc.get("ProductCD"),
        "card1": card.get("card1"),
        "card2": card.get("card2"),
        "card3": card.get("card3"),
        "card4": card.get("card4"),
        "card5": card.get("card5"),
        "card6": card.get("card6"),
        "addr1": billing.get("addr1"),
        "dist1": billing.get("dist1"),
        "P_emaildomain": email.get("P_emaildomain"),
        "C1": counts.get("C1"),
        "C2": counts.get("C2"),
        "C13": counts.get("C13"),
        "C14": counts.get("C14"),
        "D1": deltas.get("D1"),
        "D10": deltas.get("D10"),
        "D15": deltas.get("D15"),
        "DeviceType": identity.get("DeviceType"),
        "DeviceInfo": identity.get("DeviceInfo"),
        "id_30": identity.get("id_30"),
        "id_31": identity.get("id_31"),
    }


def build_compare_response(
    raw_doc: dict[str, Any] | None,
    rep_doc: dict[str, Any],
) -> dict[str, Any]:
    """Tạo bảng đối chiếu Trước/Sau Data Repair giữa raw_transactions và repaired_transactions."""
    ref = load_repair_reference()
    clean_rep = {k: v for k, v in rep_doc.items() if k != "_id"}
    raw_flat = _flatten_raw_doc(raw_doc) if raw_doc else {}

    prod = str(clean_rep.get("ProductCD") or "missing")
    card4 = str(clean_rep.get("card4") or "missing")
    diff: list[dict[str, Any]] = []

    def _add(field: str, raw_v: Any, rep_v: Any, rule: str) -> None:
        changed = raw_v != rep_v
        diff.append(
            {
                "field": field,
                "raw_value": raw_v,
                "repaired_value": rep_v,
                "changed": changed,
                "rule": rule if changed else "unchanged",
            }
        )

    if raw_doc:
        raw_amt = _clean_num(raw_flat.get("TransactionAmt"))
        rep_amt = _clean_num(clean_rep.get("TransactionAmt"))
        amt_rule = "clip_amt" if (raw_amt is not None and rep_amt is not None and raw_amt > rep_amt) else "fix_invalid_amt"
        _add("TransactionAmt", raw_amt, rep_amt, amt_rule)
        _add("ProductCD", raw_flat.get("ProductCD"), clean_rep.get("ProductCD"), "fill_categorical")
        _add("card4", raw_flat.get("card4"), clean_rep.get("card4"), "fill_categorical")
        _add("card6", raw_flat.get("card6"), clean_rep.get("card6"), "fill_categorical")
        _add("DeviceType", raw_flat.get("DeviceType"), clean_rep.get("DeviceType"), "fill_categorical")
        _add("id_30 -> os_family", raw_flat.get("id_30"), clean_rep.get("os_family"), "norm_os")
        _add("id_31 -> browser_family", raw_flat.get("id_31"), clean_rep.get("browser_family"), "norm_browser")
        _add("P_emaildomain", raw_flat.get("P_emaildomain"), normalize_email(raw_flat.get("P_emaildomain")), "canonicalize_email")

        for col in ("card2", "addr1", "dist1", "D1", "D10", "D15"):
            rv = _clean_num(raw_flat.get(col))
            if col in DELTA_COLS and rv is not None and rv < 0.0:
                _add(col, rv, 0.0, "fix_negative_delta")
            elif rv is None:
                med_v = round(_lookup_median(ref, prod, card4, col), 4)
                _add(col, None, med_v, f"group_impute({prod}, {card4})")
            else:
                _add(col, rv, rv, "unchanged")

    return {
        "TransactionID": clean_rep["TransactionID"],
        "isFraud": clean_rep.get("isFraud"),
        "fraud_score": clean_rep.get("fraud_score"),
        "risk_level": clean_rep.get("risk_level"),
        "review_status": clean_rep.get("review_status", "pending"),
        "reviewer": clean_rep.get("reviewer"),
        "reviewed_at": clean_rep.get("reviewed_at"),
        "reviewer_note": clean_rep.get("reviewer_note"),
        "missing_count": clean_rep.get("missing_count", 0),
        "repair_flags": clean_rep.get("repair_flags") or [],
        "raw_found": raw_doc is not None,
        "raw": raw_flat,
        "repaired": clean_rep,
        "diff": diff,
        "changed_fields": [row["field"] for row in diff if row["changed"]],
    }
