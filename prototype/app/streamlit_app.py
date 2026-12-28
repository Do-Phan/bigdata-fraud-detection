"""Giao diện Streamlit Pro 5-Tab cho Hệ thống Phát hiện Gian lận & Làm sạch Dữ liệu Big Data."""

from __future__ import annotations

import html
import json
import os
from pathlib import Path
from typing import Any

import altair as alt
import pandas as pd
import requests
import streamlit as st
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[2]
FIG_DIR = ROOT_DIR / "report" / "figures"
HTTP_TIMEOUT = 45
DEFAULT_TX_ID = 3128430

load_dotenv(ROOT_DIR / ".env")
load_dotenv()


def _get_config(key: str, default: str = "") -> str:
    """Đọc cấu hình ưu tiên st.secrets (có try/except cho môi trường local), fallback env."""
    try:
        val = st.secrets.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    except Exception:
        pass
    return os.getenv(key, default).strip()


API_BASE_URL = _get_config("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
DEFAULT_REVIEW_API_KEY = _get_config("REVIEW_API_KEY", "")

GALLERY_GROUPS: dict[str, list[tuple[str, str]]] = {
    "EDA 590.540 GD": [
        (
            "fig_eda_missing_heatmap.png",
            "Phân bố tỷ lệ thiếu dữ liệu (Missingness) trên 48 trường lõi của tập 590.540 giao dịch IEEE-CIS.",
        ),
        (
            "fig_eda_hourly_fraud.png",
            "Biến động lưu lượng giao dịch và tỷ lệ gian lận theo khung giờ trong ngày.",
        ),
        (
            "fig_eda_card_device_fraud.png",
            "So sánh tỷ lệ gian lận theo mạng thẻ (card4), loại thẻ (card6) và nhóm thiết bị (DeviceType).",
        ),
    ],
    "Kiểm định R": [
        (
            "fig_missing_and_fraud_by_product.png",
            "Tỷ lệ gian lận và mức độ thiếu dữ liệu theo từng nhóm sản phẩm ProductCD (kiểm định Chi-square trong R).",
        ),
        (
            "fig_amt_distribution_repair.png",
            "Phân phối giá trị giao dịch TransactionAmt sau quy trình Data Repair (kiểm định Mann–Whitney U).",
        ),
        (
            "fig_spearman_heatmap.png",
            "Ma trận tương quan hạng Spearman giữa các thuộc tính giao dịch và nhãn gian lận.",
        ),
    ],
    "Ablation M0–M5 & 5 Mô hình": [
        (
            "fig_ablation_m0_m5.png",
            "Nghiên cứu cắt bỏ (Ablation M0–M5): Đóng góp của từng bước Data Repair lên PR-AUC và ROC-AUC.",
        ),
        (
            "fig_model_benchmark.png",
            "So sánh hiệu năng giữa các mô hình học máy trên cùng tập kiểm thử tách theo thời gian.",
        ),
        (
            "fig_roc_pr_5models.png",
            "Đường cong Precision–Recall của 5 mô hình phân lớp gian lận (LightGBM M5 đạt PR-AUC 0,4844).",
        ),
        (
            "fig_feature_importance.png",
            "Top 20 đặc trưng có mức độ đóng góp cao nhất trong mô hình LightGBM M5.",
        ),
        (
            "fig_threshold_cost.png",
            "Đường cong tối ưu hóa ngưỡng quyết định theo hàm chi phí nghiệp vụ (FN = 150 USD, FP = 5 USD).",
        ),
        (
            "fig_scalability_partitions.png",
            "Khả năng mở rộng xử lý song song của Apache PySpark theo số lượng phân vùng (partitions).",
        ),
    ],
}

FLAG_LABELS: dict[str, tuple[str, str]] = {
    "fix_invalid_amt": ("Sửa TransactionAmt ≤ 0", "#DC2626"),
    "fix_negative_delta": ("Sửa độ lệch thời gian D* âm", "#DC2626"),
    "clip_amt": ("Cắt biên P99.9 TransactionAmt", "#D97706"),
    "norm_os": ("Chuẩn hóa họ OS (id_30)", "#2563EB"),
    "norm_browser": ("Chuẩn hóa trình duyệt (id_31)", "#2563EB"),
    "group_impute": ("Điền khuyết trung vị theo nhóm", "#0D9488"),
}

SANDBOX_PRESETS: dict[str, dict[str, Any]] = {
    "dirty_neg": {
        "label": "Giao dịch bẩn âm tiền & D15 âm",
        "ProductCD": "W",
        "TransactionAmt": -120.5,
        "card4": "visa",
        "card6": "credit",
        "card2": "",
        "addr1": "",
        "dist1": "",
        "D15": "-5",
        "DeviceType": "desktop",
        "P_emaildomain": "googlemail.com",
        "id_30": "Windows 10",
        "id_31": "chrome 63.0",
    },
    "outlier_amt": {
        "label": "Giao dịch ngoại lệ Amt=25.000 thiếu địa chỉ",
        "ProductCD": "W",
        "TransactionAmt": 25000.0,
        "card4": "mastercard",
        "card6": "credit",
        "card2": "321",
        "addr1": "",
        "dist1": "",
        "D15": "12",
        "DeviceType": "missing",
        "P_emaildomain": "yahoo.com",
        "id_30": "",
        "id_31": "",
    },
    "mobile_c": {
        "label": "Giao dịch Mobile Android Chrome nhóm C",
        "ProductCD": "C",
        "TransactionAmt": 185.0,
        "card4": "visa",
        "card6": "debit",
        "card2": "545",
        "addr1": "",
        "dist1": "",
        "D15": "0",
        "DeviceType": "mobile",
        "P_emaildomain": "gmail.com",
        "id_30": "Android 7.0",
        "id_31": "chrome 62.0 for android",
    },
}

st.set_page_config(
    page_title="Big Data Fraud Detection & Data Repair",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
.block-container {
    padding-top: 3.0rem;
    padding-bottom: 2.5rem;
}
.hero-banner {
    background: linear-gradient(135deg, #0F172A 0%, #1E3A8A 62%, #1D4ED8 100%);
    color: #F8FAFC;
    padding: 1.35rem 1.65rem;
    border-radius: 14px;
    margin-bottom: 1.1rem;
    box-shadow: 0 10px 26px rgba(15, 23, 42, 0.14);
}
.hero-title {
    font-size: 1.55rem;
    font-weight: 700;
    margin: 0;
    letter-spacing: -0.015em;
}
.hero-sub {
    font-size: 0.92rem;
    color: #CBD5E1;
    margin: 0.35rem 0 0 0;
}
.kpi-card {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-top: 4px solid var(--accent, #1D4ED8);
    border-radius: 12px;
    padding: 1rem 1.15rem;
    box-shadow: 0 4px 14px rgba(15, 23, 42, 0.05);
    transition: transform 0.25s ease-out, box-shadow 0.25s ease-out;
}
.kpi-card:hover {
    transform: translateY(-2px);
    box-shadow: 0 8px 22px rgba(15, 23, 42, 0.09);
}
.kpi-label {
    font-size: 0.8rem;
    font-weight: 600;
    color: #475569;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    margin-bottom: 0.35rem;
}
.kpi-value {
    font-size: 1.75rem;
    font-weight: 700;
    color: #0F172A;
    line-height: 1.15;
}
.kpi-sub {
    font-size: 0.82rem;
    color: #64748B;
    margin-top: 0.3rem;
}
.badge {
    display: inline-block;
    padding: 0.2rem 0.62rem;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 600;
    margin: 0.15rem 0.28rem 0.15rem 0;
    line-height: 1.35;
}
.badge-high { background: #FEE2E2; color: #B91C1C; border: 1px solid #FCA5A5; }
.badge-medium { background: #FEF3C7; color: #B45309; border: 1px solid #FCD34D; }
.badge-low { background: #D1FAE5; color: #047857; border: 1px solid #6EE7B7; }
.badge-neutral { background: #E2E8F0; color: #334155; border: 1px solid #CBD5E1; }
.badge-flag { background: #EFF6FF; color: #1D4ED8; border: 1px solid #BFDBFE; }
.status-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.45rem;
    padding: 0.35rem 0.75rem;
    border-radius: 999px;
    font-size: 0.82rem;
    font-weight: 600;
    margin-bottom: 0.6rem;
}
.status-ok { background: #ECFDF5; color: #047857; border: 1px solid #A7F3D0; }
.status-err { background: #FEF2F2; color: #B91C1C; border: 1px solid #FECACA; }
.decision-card {
    background: #F8FAFC;
    border: 1px solid #E2E8F0;
    border-left: 4px solid var(--accent, #1D4ED8);
    border-radius: 10px;
    padding: 0.85rem 1rem;
}
@media (prefers-reduced-motion: reduce) {
    .kpi-card { transition: none; }
    .kpi-card:hover { transform: none; }
}
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# API helpers (cached reads + resilient timeouts)
# ---------------------------------------------------------------------------
@st.cache_data(ttl=60, show_spinner=False)
def fetch_health(api_base: str) -> dict[str, Any]:
    r = requests.get(f"{api_base}/health", timeout=HTTP_TIMEOUT)
    r.raise_for_status()
    return r.json()


@st.cache_data(ttl=60, show_spinner=False)
def fetch_overview(api_base: str) -> dict[str, Any]:
    r = requests.get(f"{api_base}/api/v1/stats/overview", timeout=HTTP_TIMEOUT)
    r.raise_for_status()
    return r.json()


@st.cache_data(ttl=60, show_spinner=False)
def fetch_by_product(api_base: str) -> list[dict[str, Any]]:
    r = requests.get(f"{api_base}/api/v1/stats/by-product", timeout=HTTP_TIMEOUT)
    r.raise_for_status()
    return r.json().get("items", [])


@st.cache_data(ttl=60, show_spinner=False)
def fetch_thresholds(api_base: str) -> list[dict[str, Any]]:
    r = requests.get(f"{api_base}/api/v1/analytics/thresholds", timeout=HTTP_TIMEOUT)
    r.raise_for_status()
    payload = r.json()
    return payload.get("items", payload) if isinstance(payload, dict) else payload


@st.cache_data(ttl=30, show_spinner=False)
def fetch_transactions(
    api_base: str,
    min_risk: float,
    product_cd: str,
    review_status: str,
    sort_by: str,
    sort_dir: str,
    tx_id: int | None,
    limit: int,
    skip: int,
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "min_risk": min_risk,
        "product_cd": product_cd,
        "review_status": review_status,
        "sort_by": sort_by,
        "sort_dir": sort_dir,
        "limit": limit,
        "skip": skip,
    }
    if tx_id is not None:
        params["tx_id"] = tx_id
    r = requests.get(f"{api_base}/api/v1/transactions", params=params, timeout=HTTP_TIMEOUT)
    r.raise_for_status()
    return r.json()


@st.cache_data(ttl=30, show_spinner=False)
def fetch_audit_logs(api_base: str, limit: int = 100) -> dict[str, Any]:
    r = requests.get(
        f"{api_base}/api/v1/audit-logs",
        params={"limit": limit},
        timeout=HTTP_TIMEOUT,
    )
    r.raise_for_status()
    return r.json()


def fetch_transaction_compare(api_base: str, tx_id: int) -> tuple[dict[str, Any] | None, str]:
    """Gọi /compare, fallback nhẹ sang /transactions/{id} nếu backend chưa có endpoint mới."""
    r = requests.get(f"{api_base}/api/v1/transactions/{tx_id}/compare", timeout=HTTP_TIMEOUT)
    if r.status_code == 200:
        return r.json(), "compare"
    if r.status_code == 404:
        r_fb = requests.get(f"{api_base}/api/v1/transactions/{tx_id}", timeout=HTTP_TIMEOUT)
        if r_fb.status_code == 404:
            return None, "not_found"
        r_fb.raise_for_status()
        return r_fb.json(), "detail"
    r.raise_for_status()
    return r.json(), "compare"


# ---------------------------------------------------------------------------
# UI rendering helpers
# ---------------------------------------------------------------------------
def render_kpi_card(label: str, value: str, sub: str = "", accent: str = "#1D4ED8") -> str:
    return (
        f'<div class="kpi-card" style="--accent: {html.escape(accent)};">'
        f'<div class="kpi-label">{html.escape(label)}</div>'
        f'<div class="kpi-value">{html.escape(value)}</div>'
        f'<div class="kpi-sub">{html.escape(sub)}</div>'
        f"</div>"
    )


def risk_badge_html(level: str | None) -> str:
    lv = (level or "unknown").lower()
    cls = {
        "high": "badge-high",
        "medium": "badge-medium",
        "low": "badge-low",
    }.get(lv, "badge-neutral")
    label_vi = {
        "high": "HIGH RISK",
        "medium": "MEDIUM RISK",
        "low": "LOW RISK",
    }.get(lv, lv.upper())
    return f'<span class="badge {cls}">{html.escape(label_vi)}</span>'


def status_badge_html(status: str | None) -> str:
    st_val = (status or "pending").lower()
    cls = {
        "confirmed_fraud": "badge-high",
        "needs_review": "badge-medium",
        "false_positive": "badge-low",
        "pending": "badge-neutral",
    }.get(st_val, "badge-neutral")
    return f'<span class="badge {cls}">{html.escape(st_val)}</span>'


def flags_badges_html(flags: list[str] | None) -> str:
    if not flags:
        return '<span class="badge badge-neutral">Không kích hoạt cờ sửa lỗi</span>'
    parts: list[str] = []
    for flag in flags:
        desc, _ = FLAG_LABELS.get(str(flag), (str(flag), "#1D4ED8"))
        parts.append(
            f'<span class="badge badge-flag" title="{html.escape(desc)}">'
            f"{html.escape(str(flag))}</span>"
        )
    return "".join(parts)


def _fmt_val(val: Any) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return "NULL"
    if isinstance(val, list):
        return ", ".join(str(x) for x in val) if val else "[]"
    if isinstance(val, float):
        return f"{val:,.4f}".rstrip("0").rstrip(".")
    return str(val)


def _parse_optional_float(raw: str) -> float | None:
    text = (raw or "").strip()
    if not text:
        return None
    return float(text)


def build_product_charts(df_prod: pd.DataFrame) -> tuple[alt.Chart, alt.Chart]:
    """Tạo 2 biểu đồ Altair tương tác cho thống kê ProductCD."""
    df = df_prod.copy()
    df["normal_or_med"] = (df["count"] - df["high_risk_count"]).clip(lower=0)
    melted = df.melt(
        id_vars=["ProductCD", "count", "avg_fraud_score"],
        value_vars=["high_risk_count", "normal_or_med"],
        var_name="nhom",
        value_name="so_luong",
    )
    melted["Phân loại"] = melted["nhom"].map({
        "high_risk_count": "Rủi ro cao (High)",
        "normal_or_med": "Trung bình / Thấp",
    })
    melted["stack_order"] = melted["nhom"].map({
        "high_risk_count": 0,
        "normal_or_med": 1,
    })

    chart_vol = (
        alt.Chart(melted)
        .mark_bar()
        .encode(
            x=alt.X(
                "ProductCD:N",
                title="Nhóm sản phẩm (ProductCD)",
                sort=alt.EncodingSortField(field="count", op="max", order="descending"),
            ),
            y=alt.Y("sum(so_luong):Q", stack="zero", title="Số lượng giao dịch"),
            color=alt.Color(
                "Phân loại:N",
                scale=alt.Scale(
                    domain=["Rủi ro cao (High)", "Trung bình / Thấp"],
                    range=["#DC2626", "#93C5FD"],
                ),
                legend=alt.Legend(orient="top", title=None),
            ),
            order=alt.Order("stack_order:Q", sort="ascending"),
            tooltip=[
                alt.Tooltip("ProductCD:N", title="ProductCD"),
                alt.Tooltip("Phân loại:N", title="Mức rủi ro"),
                alt.Tooltip("sum(so_luong):Q", title="Số giao dịch", format=","),
                alt.Tooltip("max(count):Q", title="Tổng nhóm", format=","),
                alt.Tooltip("max(avg_fraud_score):Q", title="Điểm gian lận TB", format=".4f"),
            ],
        )
        .properties(height=310, title="Sản lượng & Giao dịch Rủi ro cao theo ProductCD")
    )

    chart_score = (
        alt.Chart(df)
        .mark_bar(cornerRadiusTopRight=5, cornerRadiusBottomRight=5)
        .encode(
            y=alt.Y("ProductCD:N", title="ProductCD", sort="-x"),
            x=alt.X("avg_fraud_score:Q", title="Điểm gian lận trung bình", scale=alt.Scale(domain=[0, 1])),
            color=alt.Color(
                "avg_fraud_score:Q",
                scale=alt.Scale(scheme="reds", domain=[0, 0.85]),
                legend=None,
            ),
            tooltip=[
                alt.Tooltip("ProductCD:N", title="ProductCD"),
                alt.Tooltip("avg_fraud_score:Q", title="Điểm gian lận TB", format=".4f"),
                alt.Tooltip("avg_missing_count:Q", title="Số trường thiếu TB", format=".2f"),
                alt.Tooltip("high_risk_count:Q", title="Số GD High Risk", format=","),
            ],
        )
        .properties(height=310, title="Điểm rủi ro trung bình (avg_fraud_score) theo ProductCD")
    )
    return chart_vol, chart_score


def build_threshold_charts(df_th: pd.DataFrame, selected_t: float) -> tuple[alt.Chart, alt.Chart]:
    """Tạo 2 biểu đồ Altair tương tác cho Cost-Threshold Simulator."""
    rule_df = pd.DataFrame({"threshold": [selected_t]})
    ref_df = pd.DataFrame([
        {"threshold": 0.05, "label": "Tối ưu chi phí (0.05)"},
        {"threshold": 0.225, "label": "Best-F1 (0.225)"},
        {"threshold": 0.50, "label": "Mặc định (0.50)"},
    ])

    base_cost = (
        alt.Chart(df_th)
        .mark_area(
            line={"color": "#1D4ED8", "strokeWidth": 2.5},
            color=alt.Gradient(
                gradient="linear",
                stops=[
                    alt.GradientStop(color="rgba(29, 78, 216, 0.28)", offset=0),
                    alt.GradientStop(color="rgba(29, 78, 216, 0.02)", offset=1),
                ],
                x1=1,
                x2=1,
                y1=0,
                y2=1,
            ),
        )
        .encode(
            x=alt.X("threshold:Q", title="Ngưỡng quyết định (Threshold)"),
            y=alt.Y("total_cost:Q", title="Tổng chi phí nghiệp vụ (USD)"),
            tooltip=[
                alt.Tooltip("threshold:Q", title="Ngưỡng", format=".3f"),
                alt.Tooltip("total_cost:Q", title="Tổng chi phí ($)", format=",.0f"),
                alt.Tooltip("precision:Q", title="Precision", format=".4f"),
                alt.Tooltip("recall:Q", title="Recall", format=".4f"),
                alt.Tooltip("f1:Q", title="F1-Score", format=".4f"),
            ],
        )
    )
    sel_rule = (
        alt.Chart(rule_df)
        .mark_rule(color="#DC2626", strokeDash=[5, 4], strokeWidth=2)
        .encode(x="threshold:Q")
    )
    ref_pts = (
        alt.Chart(df_th.merge(ref_df, on="threshold", how="inner"))
        .mark_point(size=90, filled=True, color="#0F172A")
        .encode(
            x="threshold:Q",
            y="total_cost:Q",
            tooltip=[
                alt.Tooltip("label:N", title="Mốc vận hành"),
                alt.Tooltip("total_cost:Q", title="Tổng chi phí ($)", format=",.0f"),
            ],
        )
    )
    chart_cost = (base_cost + ref_pts + sel_rule).properties(
        height=300,
        title="Tổng chi phí nghiệp vụ theo Ngưỡng (FN = 150$, FP = 5$)",
    )

    melted = df_th.melt(
        id_vars=["threshold"],
        value_vars=["precision", "recall", "f1"],
        var_name="metric",
        value_name="score",
    )
    melted["Chỉ số"] = melted["metric"].map({
        "precision": "Precision",
        "recall": "Recall",
        "f1": "F1-Score",
    })
    prf_lines = (
        alt.Chart(melted)
        .mark_line(strokeWidth=2.3)
        .encode(
            x=alt.X("threshold:Q", title="Ngưỡng quyết định (Threshold)"),
            y=alt.Y("score:Q", title="Giá trị chỉ số", scale=alt.Scale(domain=[0, 1])),
            color=alt.Color(
                "Chỉ số:N",
                scale=alt.Scale(
                    domain=["Precision", "Recall", "F1-Score"],
                    range=["#1D4ED8", "#DC2626", "#059669"],
                ),
                legend=alt.Legend(orient="top", title=None),
            ),
            tooltip=[
                alt.Tooltip("threshold:Q", title="Ngưỡng", format=".3f"),
                alt.Tooltip("Chỉ số:N", title="Chỉ số"),
                alt.Tooltip("score:Q", title="Giá trị", format=".4f"),
            ],
        )
    )
    chart_prf = (prf_lines + sel_rule).properties(
        height=300,
        title="Đánh đổi Precision / Recall / F1 theo Ngưỡng quyết định",
    )
    return chart_cost, chart_prf


def build_diff_dataframe(compare_payload: dict[str, Any]) -> tuple[pd.DataFrame, list[str]]:
    """Chuẩn hóa dữ liệu so sánh Trước/Sau Repair từ phản hồi /compare hoặc /sandbox."""
    changed_fields = list(compare_payload.get("changed_fields") or [])

    if isinstance(compare_payload.get("diff"), list) and compare_payload["diff"]:
        rows = []
        for entry in compare_payload["diff"]:
            field = entry.get("field") or entry.get("column") or ""
            before = entry.get("raw_value", entry.get("raw", entry.get("before")))
            after = entry.get("repaired_value", entry.get("repaired", entry.get("after")))
            is_changed = bool(entry.get("changed", field in changed_fields or before != after))
            rule = str(entry.get("rule") or ("unchanged" if not is_changed else "repaired"))
            rows.append({
                "Trường dữ liệu": field,
                "Trước Repair (Raw)": _fmt_val(before),
                "Sau Repair (Repaired)": _fmt_val(after),
                "Quy tắc Repair": rule,
                "Trạng thái": "Đã sửa" if is_changed else "Giữ nguyên",
                "_changed": is_changed,
            })
        return pd.DataFrame(rows), changed_fields

    raw_doc = compare_payload.get("raw") or compare_payload.get("raw_input") or {}
    rep_doc = compare_payload.get("repaired") or compare_payload.get("repaired_output") or {}

    def _flatten(d: dict[str, Any]) -> dict[str, Any]:
        flat: dict[str, Any] = {}
        for k, v in d.items():
            if k in {"_id"}:
                continue
            if isinstance(v, dict):
                for sk, sv in v.items():
                    flat[sk] = sv
            else:
                flat[k] = v
        return flat

    raw_flat = _flatten(raw_doc)
    rep_flat = _flatten(rep_doc)
    skip_meta = {"review_status", "reviewed_at", "reviewer_note", "reviewer", "fraud_score", "risk_level"}
    keys = [k for k in dict.fromkeys([*raw_flat.keys(), *rep_flat.keys()]) if k not in skip_meta]

    rows = []
    for k in keys:
        b_val = raw_flat.get(k)
        a_val = rep_flat.get(k)
        is_changed = (k in changed_fields) or (_fmt_val(b_val) != _fmt_val(a_val))
        rows.append({
            "Trường dữ liệu": k,
            "Trước Repair (Raw)": _fmt_val(b_val),
            "Sau Repair (Repaired)": _fmt_val(a_val),
            "Quy tắc Repair": "repaired" if is_changed else "unchanged",
            "Trạng thái": "Đã sửa" if is_changed else "Giữ nguyên",
            "_changed": is_changed,
        })
    return pd.DataFrame(rows), changed_fields


# ---------------------------------------------------------------------------
# Session state initialization
# ---------------------------------------------------------------------------
def _init_session_state() -> None:
    defaults: dict[str, Any] = {
        "selected_tx_id": DEFAULT_TX_ID,
        "tab3_tx_input": DEFAULT_TX_ID,
        "tx_min_risk": 0.50,
        "tx_product_cd": "ALL",
        "tx_review_status": "ALL",
        "tx_sort_by": "fraud_score",
        "tx_sort_dir": "desc",
        "tx_id_search": "",
        "tx_page_size": 25,
        "tx_page": 0,
        "tx_last_filter_sig": None,
        "sandbox_result": None,
        "sandbox_autorun_done": False,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

    preset = SANDBOX_PRESETS["dirty_neg"]
    for field in [
        "ProductCD",
        "TransactionAmt",
        "card4",
        "card6",
        "card2",
        "addr1",
        "dist1",
        "D15",
        "DeviceType",
        "P_emaildomain",
        "id_30",
        "id_31",
    ]:
        key = f"sb_{field}"
        if key not in st.session_state:
            st.session_state[key] = preset[field]


def _apply_sandbox_preset(preset_key: str) -> None:
    preset = SANDBOX_PRESETS[preset_key]
    for field, val in preset.items():
        if field != "label":
            st.session_state[f"sb_{field}"] = val
    st.session_state["sandbox_trigger_run"] = True


def _select_tx_for_tab3(tx_id: int) -> None:
    st.session_state["selected_tx_id"] = int(tx_id)
    st.session_state["tab3_tx_input"] = int(tx_id)


def _reset_tx_filters() -> None:
    st.session_state["tx_min_risk"] = 0.50
    st.session_state["tx_product_cd"] = "ALL"
    st.session_state["tx_review_status"] = "ALL"
    st.session_state["tx_sort_by"] = "fraud_score"
    st.session_state["tx_sort_dir"] = "desc"
    st.session_state["tx_id_search"] = ""
    st.session_state["tx_page"] = 0


_init_session_state()


# ---------------------------------------------------------------------------
# Sidebar — Live API status, cache refresh, optional X-API-Key
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown("### 🛡️ Điều khiển Hệ thống")
    try:
        health_data = fetch_health(API_BASE_URL)
        db_name = html.escape(str(health_data.get("database", "bigdata_fraud")))
        st.markdown(
            f'<div class="status-pill status-ok">● API Online · {db_name}</div>',
            unsafe_allow_html=True,
        )
    except Exception:
        st.markdown(
            '<div class="status-pill status-err">● API Offline / Cold Start</div>',
            unsafe_allow_html=True,
        )
        st.caption(f"Endpoint: `{API_BASE_URL}` (timeout {HTTP_TIMEOUT}s)")

    if st.button("🔄 Làm mới dữ liệu", width="stretch", type="primary"):
        st.cache_data.clear()
        st.rerun()

    st.divider()
    st.markdown("#### 🔐 Xác thực Kiểm duyệt (Tùy chọn)")
    user_api_key = st.text_input(
        "X-API-Key cho thao tác PATCH /review",
        value="",
        type="password",
        placeholder="Để trống nếu không yêu cầu khóa",
        help="Nếu backend bật biến môi trường REVIEW_API_KEY, nhập khóa tại đây để gửi header X-API-Key.",
    )
    effective_api_key = user_api_key.strip() or DEFAULT_REVIEW_API_KEY
    if DEFAULT_REVIEW_API_KEY and not user_api_key.strip():
        st.caption("Đã nạp sẵn khóa kiểm duyệt từ cấu hình môi trường.")

    st.divider()
    st.markdown("#### 📊 Thông tin Đề tài")
    st.caption(
        "**HUFLIT · IT252BIDA_10_2026**\n\n"
        "- Tập dữ liệu: **590.540** giao dịch (IEEE-CIS)\n"
        "- Dữ liệu Atlas: **30.000** bản ghi rủi ro cao\n"
        "- Mô hình tốt nhất: **LightGBM M5** (PR-AUC **0,4844**)\n"
        "- Ngưỡng tối ưu chi phí: **0,05** (giảm **43,02%** chi phí)"
    )


# ---------------------------------------------------------------------------
# Hero Header & 5 Main Tabs
# ---------------------------------------------------------------------------
st.markdown(
    """
    <div class="hero-banner">
        <p class="hero-title">Hệ thống Phát hiện Gian lận &amp; Làm sạch Dữ liệu Giao dịch (Big Data)</p>
        <p class="hero-sub">
            PySpark 5-Step Data Repair · MongoDB Atlas · FastAPI REST Backend · Live Cost-Threshold &amp; Sandbox Simulator
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "1. Tổng quan & Biểu đồ",
    "2. Tra cứu Giao dịch",
    "3. So sánh Repair & Kiểm duyệt",
    "4. Sandbox & Tối ưu Chi phí",
    "5. ProductCD & Nhật ký",
])


# ===========================================================================
# TAB 1: Tổng quan & Thư viện Biểu đồ
# ===========================================================================
with tab1:
    try:
        stats = fetch_overview(API_BASE_URL)
        total_tx = int(stats.get("total_transactions", 0))
        repaired_tx = int(stats.get("repaired_transactions", 0))
        high_risk = int(stats.get("high_risk_count", 0))
        med_risk = int(stats.get("medium_risk_count", 0))
        low_risk = int(stats.get("low_risk_count", 0))
        reviewed = int(stats.get("reviewed_count", 0))
        avg_score = float(stats.get("avg_fraud_score", 0.0) or 0.0)
        rep_pct = (repaired_tx / total_tx * 100) if total_tx else 0.0
        hr_pct = (high_risk / total_tx * 100) if total_tx else 0.0

        k1, k2, k3, k4 = st.columns(4)
        k1.markdown(
            render_kpi_card("Tổng giao dịch (Atlas)", f"{total_tx:,}", f"Điểm rủi ro TB: {avg_score:.4f}", "#1D4ED8"),
            unsafe_allow_html=True,
        )
        k2.markdown(
            render_kpi_card("Bản ghi đã Repair", f"{repaired_tx:,}", f"{rep_pct:.1f}% có cờ làm sạch", "#0D9488"),
            unsafe_allow_html=True,
        )
        k3.markdown(
            render_kpi_card("Rủi ro cao (High)", f"{high_risk:,}", f"{hr_pct:.1f}% · Med {med_risk:,} · Low {low_risk:,}", "#DC2626"),
            unsafe_allow_html=True,
        )
        k4.markdown(
            render_kpi_card("Đã kiểm duyệt", f"{reviewed:,}", "Ghi nhận trên review_audit_logs", "#D97706"),
            unsafe_allow_html=True,
        )
    except Exception as exc:
        st.warning(f"Chưa tải được chỉ số tổng quan từ FastAPI ({API_BASE_URL}): {exc}")

    st.markdown("#### Biểu đồ tương tác theo Nhóm sản phẩm (ProductCD)")
    try:
        prod_items = fetch_by_product(API_BASE_URL)
        if prod_items:
            df_prod = pd.DataFrame(prod_items)
            c_vol, c_score = build_product_charts(df_prod)
            col_l, col_r = st.columns(2)
            col_l.altair_chart(c_vol, width="stretch")
            col_r.altair_chart(c_score, width="stretch")
        else:
            st.info("Chưa có dữ liệu thống kê theo ProductCD.")
    except Exception as exc:
        st.warning(f"Chưa tải được biểu đồ ProductCD từ API: {exc}")

    st.divider()
    st.markdown("#### Thư viện Biểu đồ Thực nghiệm (EDA · Kiểm định R · Ablation M0–M5)")
    sub_eda, sub_r, sub_ml = st.tabs(list(GALLERY_GROUPS.keys()))

    for sub_tab, group_name in zip((sub_eda, sub_r, sub_ml), GALLERY_GROUPS.keys()):
        with sub_tab:
            items = [
                (FIG_DIR / fname, caption)
                for fname, caption in GALLERY_GROUPS[group_name]
                if fname.startswith("fig_")
                and not fname.startswith("fig_ui_")
                and fname != "huflit_logo.png"
                and (FIG_DIR / fname).exists()
            ]
            if not items:
                st.info(f"Không tìm thấy biểu đồ thuộc nhóm '{group_name}' trong report/figures/.")
            else:
                cols = st.columns(2)
                for idx, (img_path, caption) in enumerate(items):
                    cols[idx % 2].image(str(img_path), caption=caption, width="stretch")


# ===========================================================================
# TAB 2: Tra cứu & Lọc Giao dịch Nghi ngờ
# ===========================================================================
with tab2:
    st.markdown("#### Bộ lọc tra cứu trên MongoDB Atlas (`repaired_transactions`)")
    f1, f2, f3, f4 = st.columns([1.3, 0.9, 1.1, 1.1])
    min_risk = f1.slider(
        "Ngưỡng fraud_score tối thiểu",
        0.0,
        1.0,
        step=0.05,
        key="tx_min_risk",
    )
    product_cd = f2.selectbox(
        "ProductCD",
        ["ALL", "W", "H", "C", "S", "R"],
        key="tx_product_cd",
    )
    review_status = f3.selectbox(
        "Trạng thái kiểm duyệt",
        ["ALL", "pending", "confirmed_fraud", "false_positive", "needs_review"],
        key="tx_review_status",
    )
    tx_id_raw = f4.text_input(
        "Tìm chính xác TransactionID",
        key="tx_id_search",
        placeholder="VD: 3128430",
    )

    s1, s2, s3, s4 = st.columns([1.2, 0.9, 0.9, 1.0])
    sort_by = s1.selectbox(
        "Sắp xếp theo",
        ["fraud_score", "TransactionAmt", "missing_count", "TransactionDT"],
        key="tx_sort_by",
    )
    sort_dir = s2.selectbox(
        "Thứ tự",
        ["desc", "asc"],
        format_func=lambda x: "Giảm dần (DESC)" if x == "desc" else "Tăng dần (ASC)",
        key="tx_sort_dir",
    )
    page_size = s3.selectbox(
        "Số dòng / trang",
        [25, 50],
        key="tx_page_size",
    )
    s4.markdown("<div style='height: 1.75rem;'></div>", unsafe_allow_html=True)
    s4.button("Đặt lại bộ lọc", width="stretch", on_click=_reset_tx_filters)

    tx_id_filter: int | None = None
    tx_id_error = False
    if tx_id_raw.strip():
        if tx_id_raw.strip().isdigit():
            tx_id_filter = int(tx_id_raw.strip())
        else:
            st.error("TransactionID phải là số nguyên dương (ví dụ: 3128430).")
            tx_id_error = True

    filter_sig = (min_risk, product_cd, review_status, sort_by, sort_dir, tx_id_filter, page_size)
    if st.session_state["tx_last_filter_sig"] != filter_sig:
        st.session_state["tx_page"] = 0
        st.session_state["tx_last_filter_sig"] = filter_sig

    if not tx_id_error:
        skip = int(st.session_state["tx_page"]) * int(page_size)
        try:
            payload = fetch_transactions(
                API_BASE_URL,
                min_risk=min_risk,
                product_cd=product_cd,
                review_status=review_status,
                sort_by=sort_by,
                sort_dir=sort_dir,
                tx_id=tx_id_filter,
                limit=int(page_size),
                skip=skip,
            )
            total_found = int(payload.get("total", 0))
            items = payload.get("items", [])
            total_pages = max(1, (total_found + int(page_size) - 1) // int(page_size))
            cur_page = min(int(st.session_state["tx_page"]), total_pages - 1)

            start_row = skip + 1 if items else 0
            end_row = skip + len(items)
            st.success(
                f"Tìm thấy **{total_found:,}** giao dịch phù hợp — "
                f"Đang hiển thị **{start_row:,}–{end_row:,}** (Trang **{cur_page + 1}/{total_pages}**)."
            )

            if items:
                df_tx = pd.DataFrame(items)
                preferred_cols = [
                    "TransactionID",
                    "ProductCD",
                    "TransactionAmt",
                    "fraud_score",
                    "risk_level",
                    "missing_count",
                    "repair_flags",
                    "review_status",
                    "TransactionDT",
                    "isFraud",
                ]
                ordered_cols = [c for c in preferred_cols if c in df_tx.columns] + [
                    c for c in df_tx.columns if c not in preferred_cols
                ]
                df_tx = df_tx[ordered_cols]

                st.dataframe(df_tx, width="stretch", hide_index=True)

                # Pagination + Downloads row
                p_prev, p_info, p_next, d_csv, d_json = st.columns([0.9, 1.1, 0.9, 1.1, 1.1])
                if p_prev.button("⬅️ Trang trước", disabled=(cur_page <= 0), width="stretch"):
                    st.session_state["tx_page"] = max(0, cur_page - 1)
                    st.rerun()
                p_info.markdown(
                    f"<div style='text-align:center; padding-top:0.45rem; font-weight:600;'>"
                    f"Trang {cur_page + 1} / {total_pages}</div>",
                    unsafe_allow_html=True,
                )
                if p_next.button("Trang sau ➡️", disabled=(cur_page + 1 >= total_pages), width="stretch"):
                    st.session_state["tx_page"] = min(total_pages - 1, cur_page + 1)
                    st.rerun()

                csv_bytes = df_tx.to_csv(index=False).encode("utf-8-sig")
                json_bytes = json.dumps(items, ensure_ascii=False, indent=2).encode("utf-8")
                d_csv.download_button(
                    "📥 Tải CSV (trang này)",
                    data=csv_bytes,
                    file_name=f"fraud_transactions_p{cur_page + 1}.csv",
                    mime="text/csv",
                    width="stretch",
                )
                d_json.download_button(
                    "📥 Tải JSON (trang này)",
                    data=json_bytes,
                    file_name=f"fraud_transactions_p{cur_page + 1}.json",
                    mime="application/json",
                    width="stretch",
                )

                # Quick-select handoff to Tab 3
                st.divider()
                st.markdown("##### Chuyển nhanh sang Tab 3 (So sánh Trước/Sau Data Repair & Kiểm duyệt)")
                tx_options = [int(row["TransactionID"]) for row in items if "TransactionID" in row]
                tx_labels = {
                    int(r["TransactionID"]): (
                        f"#{r['TransactionID']} · {r.get('ProductCD', '?')} · "
                        f"Amt={_fmt_val(r.get('TransactionAmt'))} · "
                        f"score={float(r.get('fraud_score', 0)):.4f} ({r.get('risk_level', '?')})"
                    )
                    for r in items
                    if "TransactionID" in r
                }
                q1, q2 = st.columns([2.4, 1.0])
                chosen_id = q1.selectbox(
                    "Chọn giao dịch từ trang hiện tại",
                    options=tx_options,
                    format_func=lambda x: tx_labels.get(x, str(x)),
                    label_visibility="collapsed",
                )
                if q2.button(
                    "🔍 Nạp vào Tab 3",
                    type="primary",
                    width="stretch",
                    on_click=_select_tx_for_tab3,
                    args=(chosen_id,),
                ):
                    st.toast(f"Đã nạp TransactionID={chosen_id} sang Tab 3!", icon="✅")
                    st.info(
                        f"Đã chọn **TransactionID = {chosen_id}**. "
                        "Chuyển sang **Tab 3 (So sánh Data Repair & Kiểm duyệt)** để xem bảng đối chiếu chi tiết."
                    )
            else:
                st.info("Không có giao dịch nào khớp điều kiện lọc hiện tại.")
        except Exception as exc:
            st.error(f"Lỗi truy vấn danh sách giao dịch: {exc}")


# ===========================================================================
# TAB 3: So sánh Trước/Sau Data Repair & Kiểm duyệt
# ===========================================================================
with tab3:
    st.markdown("#### Đối chiếu `raw_transactions` vs `repaired_transactions` & Kiểm duyệt")
    t3_c1, t3_c2, t3_c3 = st.columns([1.4, 1.0, 1.6])
    tx_id_input = t3_c1.number_input(
        "TransactionID cần đối chiếu",
        min_value=1,
        step=1,
        key="tab3_tx_input",
    )
    t3_c2.markdown("<div style='height: 1.75rem;'></div>", unsafe_allow_html=True)
    if t3_c2.button("🔎 Tải đối chiếu", type="primary", width="stretch"):
        st.cache_data.clear()
    st.session_state["selected_tx_id"] = int(tx_id_input)

    only_changed = t3_c3.checkbox("Chỉ hiển thị các trường đã thay đổi sau Data Repair", value=False)
    active_tx_id = int(st.session_state["selected_tx_id"])

    compare_data: dict[str, Any] | None = None
    compare_mode = "none"
    try:
        compare_data, compare_mode = fetch_transaction_compare(API_BASE_URL, active_tx_id)
    except Exception as exc:
        st.error(f"Lỗi gọi API đối chiếu cho TransactionID={active_tx_id}: {exc}")

    if compare_mode == "not_found" or compare_data is None:
        st.warning(f"Không tìm thấy TransactionID={active_tx_id} trên MongoDB Atlas.")
    else:
        rep_meta = compare_data.get("repaired") if isinstance(compare_data.get("repaired"), dict) else compare_data
        score_val = float(compare_data.get("fraud_score", rep_meta.get("fraud_score", 0.0)) or 0.0)
        risk_lv = str(compare_data.get("risk_level", rep_meta.get("risk_level", "unknown")))
        miss_cnt = int(compare_data.get("missing_count", rep_meta.get("missing_count", 0)) or 0)
        rev_status = str(compare_data.get("review_status", rep_meta.get("review_status", "pending")))
        flags = compare_data.get("repair_flags", rep_meta.get("repair_flags")) or []
        is_fraud_gt = compare_data.get("isFraud", rep_meta.get("isFraud"))
        reviewer_prev = compare_data.get("reviewer") or rep_meta.get("reviewer")
        gt_badge = (
            '<span class="badge badge-high">Nhãn gốc: Fraud (1)</span>'
            if is_fraud_gt == 1
            else ('<span class="badge badge-low">Nhãn gốc: Hợp lệ (0)</span>' if is_fraud_gt == 0 else "")
        )
        reviewer_info = (
            f' &nbsp; <span class="badge badge-neutral">Người duyệt: {html.escape(str(reviewer_prev))}</span>'
            if reviewer_prev
            else ""
        )

        m1, m2, m3, m4 = st.columns(4)
        m1.markdown(
            render_kpi_card("TransactionID", f"#{active_tx_id}", f"ProductCD: {rep_meta.get('ProductCD', 'N/A')}", "#1D4ED8"),
            unsafe_allow_html=True,
        )
        m2.markdown(
            render_kpi_card("Điểm gian lận (fraud_score)", f"{score_val:.4f}", "Ngưỡng tối ưu 0,05 · Best-F1 0,225", "#DC2626" if score_val >= 0.5 else "#D97706"),
            unsafe_allow_html=True,
        )
        m3.markdown(
            render_kpi_card("Số trường thiếu (missing)", f"{miss_cnt}", "Đã điền khuyết / chuẩn hóa", "#0D9488"),
            unsafe_allow_html=True,
        )
        m4.markdown(
            render_kpi_card("Số cờ Repair kích hoạt", f"{len(flags)}", f"Trạng thái: {rev_status}", "#475569"),
            unsafe_allow_html=True,
        )

        st.markdown(
            f"<div style='margin: 0.75rem 0 0.5rem 0;'>"
            f"<strong>Mức rủi ro:</strong> {risk_badge_html(risk_lv)} &nbsp; "
            f"<strong>Trạng thái kiểm duyệt:</strong> {status_badge_html(rev_status)} "
            f"{gt_badge}{reviewer_info}<br>"
            f"<strong>Cờ Data Repair:</strong> {flags_badges_html(flags)}"
            f"</div>",
            unsafe_allow_html=True,
        )

        col_diff, col_form = st.columns([1.95, 1.0])
        with col_diff:
            st.markdown("##### Bảng so sánh Trước Repair (`raw_transactions`) vs Sau Repair (`repaired_transactions`)")
            if compare_mode == "compare":
                df_diff, changed_list = build_diff_dataframe(compare_data)
                if not df_diff.empty:
                    if only_changed:
                        df_show = df_diff[df_diff["_changed"]].drop(columns=["_changed"])
                    else:
                        df_show = df_diff.drop(columns=["_changed"])
                    st.caption(
                        f"Tổng số trường đối chiếu: **{len(df_diff)}** · "
                        f"Số trường thay đổi: **{int(df_diff['_changed'].sum())}**"
                        + (f" ({', '.join(changed_list[:8])})" if changed_list else "")
                    )
                    st.dataframe(df_show, width="stretch", hide_index=True, height=380)
                else:
                    st.info("Không có chênh lệch trường dữ liệu để hiển thị.")
            else:
                st.info("Backend hiện chỉ trả về `/transactions/{id}` (chưa có `/compare`). Hiển thị bản ghi đã sửa:")
                df_single = pd.DataFrame([
                    {"Trường": k, "Giá trị (Repaired)": _fmt_val(v)}
                    for k, v in compare_data.items()
                ])
                st.dataframe(df_single, width="stretch", hide_index=True, height=380)

        with col_form:
            st.markdown("##### Cập nhật Kiểm duyệt & Ghi Nhật ký")
            with st.form("review_submit_form"):
                new_status = st.selectbox(
                    "Trạng thái kiểm duyệt mới",
                    ["confirmed_fraud", "false_positive", "needs_review"],
                )
                reviewer = st.text_input("Chuyên viên kiểm duyệt", value="analyst_01", max_chars=64)
                note = st.text_area(
                    "Ghi chú xử lý ngoại lệ",
                    value="",
                    max_chars=500,
                    placeholder="Nhập nhận định nghiệp vụ (ví dụ: Xác nhận giao dịch bất thường theo cờ clip_amt)...",
                )
                submitted = st.form_submit_button("💾 Lưu kết quả kiểm duyệt", type="primary", width="stretch")

            if submitted:
                headers = {"X-API-Key": effective_api_key} if effective_api_key else {}
                try:
                    r_patch = requests.patch(
                        f"{API_BASE_URL}/api/v1/transactions/{active_tx_id}/review",
                        json={"new_status": new_status, "reviewer": reviewer.strip() or "analyst_01", "note": note.strip()},
                        headers=headers,
                        timeout=HTTP_TIMEOUT,
                    )
                    if r_patch.status_code == 401:
                        st.error(
                            "Backend yêu cầu xác thực `X-API-Key` (HTTP 401). "
                            "Vui lòng nhập `REVIEW_API_KEY` ở thanh bên trái."
                        )
                    elif r_patch.status_code in (404, 422):
                        st.error(f"Từ chối cập nhật ({r_patch.status_code}): {r_patch.text}")
                    else:
                        r_patch.raise_for_status()
                        res = r_patch.json()
                        st.cache_data.clear()
                        st.success(
                            f"Đã cập nhật `TransactionID={active_tx_id}`: "
                            f"`{res.get('previous_status')}` → `{res.get('new_status')}` và ghi `review_audit_logs`!"
                        )
                except Exception as exc:
                    st.error(f"Lỗi gửi kết quả kiểm duyệt: {exc}")


# ===========================================================================
# TAB 4: Mô phỏng Live Data Repair & Tối ưu Chi phí (Sandbox)
# ===========================================================================
with tab4:
    st.markdown("#### A. Sandbox Mô phỏng Live 5-Step Data Repair & Đánh giá Rủi ro")
    st.caption("Chọn nhanh 1 kịch bản giao dịch bẩn bên dưới hoặc tự chỉnh thông số để quan sát pipeline làm sạch và chấm điểm tức thì.")

    pb1, pb2, pb3 = st.columns(3)
    pb1.button(
        "🧪 " + SANDBOX_PRESETS["dirty_neg"]["label"],
        width="stretch",
        on_click=_apply_sandbox_preset,
        args=("dirty_neg",),
    )
    pb2.button(
        "⚡ " + SANDBOX_PRESETS["outlier_amt"]["label"],
        width="stretch",
        on_click=_apply_sandbox_preset,
        args=("outlier_amt",),
    )
    pb3.button(
        "📱 " + SANDBOX_PRESETS["mobile_c"]["label"],
        width="stretch",
        on_click=_apply_sandbox_preset,
        args=("mobile_c",),
    )

    with st.form("sandbox_repair_form"):
        r1c1, r1c2, r1c3, r1c4 = st.columns(4)
        sb_product = r1c1.selectbox("ProductCD", ["W", "H", "C", "S", "R"], key="sb_ProductCD")
        sb_amt = r1c2.number_input("TransactionAmt (USD)", step=10.0, format="%.2f", key="sb_TransactionAmt")
        sb_card4 = r1c3.selectbox(
            "Mạng thẻ (card4)",
            ["visa", "mastercard", "discover", "american express", "missing"],
            key="sb_card4",
        )
        sb_card6 = r1c4.selectbox(
            "Loại thẻ (card6)",
            ["debit", "credit", "debit or credit", "charge card", "missing"],
            key="sb_card6",
        )

        r2c1, r2c2, r2c3, r2c4 = st.columns(4)
        sb_card2 = r2c1.text_input("card2 (để trống = NULL)", key="sb_card2")
        sb_addr1 = r2c2.text_input("addr1 (để trống = NULL)", key="sb_addr1")
        sb_dist1 = r2c3.text_input("dist1 (để trống = NULL)", key="sb_dist1")
        sb_d15 = r2c4.text_input("D15 (để trống = NULL)", key="sb_D15")

        r3c1, r3c2, r3c3, r3c4 = st.columns(4)
        sb_dev = r3c1.selectbox("DeviceType", ["desktop", "mobile", "missing"], key="sb_DeviceType")
        sb_email = r3c2.text_input("P_emaildomain", key="sb_P_emaildomain", placeholder="VD: googlemail.com")
        sb_id30 = r3c3.text_input("id_30 (Hệ điều hành thô)", key="sb_id_30", placeholder="VD: Android 7.0, Windows 10")
        sb_id31 = r3c4.text_input("id_31 (Trình duyệt thô)", key="sb_id_31", placeholder="VD: chrome 62.0 for android")

        run_sandbox = st.form_submit_button("🚀 Chạy Live Data Repair & Chấm điểm", type="primary", width="stretch")

    should_run_sb = (
        run_sandbox
        or st.session_state.pop("sandbox_trigger_run", False)
        or not st.session_state["sandbox_autorun_done"]
    )
    if should_run_sb:
        st.session_state["sandbox_autorun_done"] = True
        try:
            sb_payload: dict[str, Any] = {
                "ProductCD": sb_product,
                "TransactionAmt": float(sb_amt),
                "card4": None if sb_card4 == "missing" else sb_card4,
                "card6": None if sb_card6 == "missing" else sb_card6,
                "card2": _parse_optional_float(sb_card2),
                "addr1": _parse_optional_float(sb_addr1),
                "dist1": _parse_optional_float(sb_dist1),
                "D15": _parse_optional_float(sb_d15),
                "DeviceType": None if sb_dev == "missing" else sb_dev,
                "P_emaildomain": sb_email.strip() or None,
                "id_30": sb_id30.strip() or None,
                "id_31": sb_id31.strip() or None,
            }
            r_sb = requests.post(
                f"{API_BASE_URL}/api/v1/sandbox/repair-and-score",
                json=sb_payload,
                timeout=HTTP_TIMEOUT,
            )
            r_sb.raise_for_status()
            st.session_state["sandbox_result"] = r_sb.json()
        except ValueError:
            st.error("Các trường số (card2, addr1, dist1, D15) phải là số hợp lệ hoặc để trống.")
        except Exception as exc:
            st.warning(f"Chưa gọi được endpoint Sandbox ({API_BASE_URL}/api/v1/sandbox/repair-and-score): {exc}")

    sb_res = st.session_state.get("sandbox_result")
    if isinstance(sb_res, dict):
        est_score = float(sb_res.get("estimated_risk_score", 0.0) or 0.0)
        sb_risk = str(sb_res.get("risk_level", "low"))
        sb_flags = sb_res.get("repair_flags") or []
        sb_miss = int(sb_res.get("missing_count", 0) or 0)

        sk1, sk2, sk3 = st.columns(3)
        sk1.markdown(
            render_kpi_card("Điểm rủi ro ước lượng", f"{est_score:.4f}", f"Phân mức: {sb_risk.upper()}", "#DC2626" if est_score >= 0.5 else ("#D97706" if est_score >= 0.2 else "#059669")),
            unsafe_allow_html=True,
        )
        sk2.markdown(
            render_kpi_card("Số trường thiếu phát hiện", f"{sb_miss}", "Tự động điền khuyết trung vị theo nhóm", "#0D9488"),
            unsafe_allow_html=True,
        )
        sk3.markdown(
            render_kpi_card("Số quy tắc Repair kích hoạt", f"{len(sb_flags)}", "5-Step Data Repair Engine", "#1D4ED8"),
            unsafe_allow_html=True,
        )

        st.markdown(
            f"<div style='margin: 0.7rem 0;'>"
            f"<strong>Mức rủi ro:</strong> {risk_badge_html(sb_risk)} &nbsp; "
            f"<strong>Cờ Repair kích hoạt:</strong> {flags_badges_html(sb_flags)}"
            f"</div>",
            unsafe_allow_html=True,
        )

        # Decisions at 3 operating thresholds
        st.markdown("##### Quyết định tại 3 Ngưỡng Vận hành (0,05 · 0,225 · 0,50)")
        th_decisions = sb_res.get("threshold_decisions") or []
        if isinstance(th_decisions, list) and len(th_decisions) == 3:
            dc_cols = st.columns(3)
            for col, item in zip(dc_cols, th_decisions):
                thr = float(item.get("threshold", 0.5))
                decision = str(item.get("decision", "ALLOW")).upper()
                flagged = decision != "ALLOW"
                accent = "#DC2626" if flagged else "#059669"
                verdict = "🚨 CẢNH BÁO / CHẶN (FLAG_FRAUD)" if flagged else "✅ CHO QUA (ALLOW)"
                label_txt = str(item.get("label", f"Ngưỡng {thr}"))
                col.markdown(
                    f'<div class="decision-card" style="--accent: {accent};">'
                    f'<div style="font-size:0.82rem; color:#475569; font-weight:600;">Ngưỡng τ = {thr:.3f}</div>'
                    f'<div style="font-size:1.0rem; font-weight:700; color:{accent}; margin:0.25rem 0;">{verdict}</div>'
                    f'<div style="font-size:0.78rem; color:#64748B;">{html.escape(label_txt)}</div>'
                    f"</div>",
                    unsafe_allow_html=True,
                )
        else:
            default_thresholds = [
                ("Ngưỡng tối ưu chi phí (0,05)", 0.05, "Tối ưu chi phí vận hành (FN=150$, FP=5$)"),
                ("Ngưỡng tối ưu F1 (0,225)", 0.225, "Cân bằng Precision/Recall (Best-F1 = 0,5004)"),
                ("Ngưỡng mặc định (0,50)", 0.50, "Ngưỡng phân loại mặc định (0,50)"),
            ]
            dc1, dc2, dc3 = st.columns(3)
            for col, (title_th, thr, desc_th) in zip((dc1, dc2, dc3), default_thresholds):
                flagged = est_score >= thr
                accent = "#DC2626" if flagged else "#059669"
                verdict = "🚨 CẢNH BÁO / CHẶN (FLAG_FRAUD)" if flagged else "✅ CHO QUA (ALLOW)"
                col.markdown(
                    f'<div class="decision-card" style="--accent: {accent};">'
                    f'<div style="font-size:0.82rem; color:#475569; font-weight:600;">{html.escape(title_th)}</div>'
                    f'<div style="font-size:1.0rem; font-weight:700; color:{accent}; margin:0.25rem 0;">{verdict}</div>'
                    f'<div style="font-size:0.78rem; color:#64748B;">{html.escape(desc_th)}</div>'
                    f"</div>",
                    unsafe_allow_html=True,
                )

        sb_left, sb_right = st.columns([1.15, 1.15])
        with sb_left:
            st.markdown("##### Bảng Trước vs Sau Data Repair")
            df_sb_diff, _ = build_diff_dataframe(sb_res)
            if not df_sb_diff.empty:
                st.dataframe(df_sb_diff.drop(columns=["_changed"]), width="stretch", hide_index=True, height=320)
        with sb_right:
            st.markdown("##### Top giao dịch thực tương đồng trên MongoDB Atlas")
            sim_tx = sb_res.get("similar_transactions") or []
            if sim_tx:
                st.dataframe(pd.DataFrame(sim_tx), width="stretch", hide_index=True, height=320)
            else:
                st.info("Không tìm thấy giao dịch tương đồng trên Atlas cho tổ hợp này.")

    # Section B: Interactive Cost-Threshold Simulator
    st.divider()
    st.markdown("#### B. Trình mô phỏng Tối ưu Ngưỡng Chi phí (Cost-Threshold Simulator)")
    try:
        th_rows = fetch_thresholds(API_BASE_URL)
        df_th = pd.DataFrame(th_rows)
        if not df_th.empty and "threshold" in df_th.columns:
            df_th = df_th.sort_values("threshold").reset_index(drop=True)
            th_values = [round(float(x), 3) for x in df_th["threshold"].tolist()]
            selected_t = st.select_slider(
                "Kéo thanh trượt để mô phỏng ngưỡng quyết định (Threshold τ)",
                options=th_values,
                value=0.05 if 0.05 in th_values else th_values[0],
                format_func=lambda v: f"{v:.3f}",
            )

            row_sel = df_th.iloc[(df_th["threshold"] - selected_t).abs().argsort()[:1]].iloc[0]
            row_base = df_th.iloc[(df_th["threshold"] - 0.50).abs().argsort()[:1]].iloc[0]
            cost_sel = float(row_sel["total_cost"])
            cost_base = float(row_base["total_cost"])
            savings_pct = ((cost_base - cost_sel) / cost_base * 100.0) if cost_base > 0 else 0.0

            tc1, tc2, tc3, tc4, tc5 = st.columns(5)
            tc1.markdown(
                render_kpi_card("Precision", f"{float(row_sel['precision']):.4f}", f"Tại ngưỡng τ = {selected_t:.3f}", "#1D4ED8"),
                unsafe_allow_html=True,
            )
            tc2.markdown(
                render_kpi_card("Recall", f"{float(row_sel['recall']):.4f}", "Tỷ lệ bắt đúng gian lận", "#DC2626"),
                unsafe_allow_html=True,
            )
            tc3.markdown(
                render_kpi_card("F1-Score", f"{float(row_sel['f1']):.4f}", "Best-F1 = 0,5004 @ 0,225", "#059669"),
                unsafe_allow_html=True,
            )
            tc4.markdown(
                render_kpi_card("Tổng chi phí", f"${cost_sel:,.0f}", "FN = $150 · FP = $5", "#0F172A"),
                unsafe_allow_html=True,
            )
            tc5.markdown(
                render_kpi_card(
                    "Tiết kiệm vs τ=0,50",
                    f"{savings_pct:+.2f}%",
                    f"Mốc 0,50: ${cost_base:,.0f}",
                    "#059669" if savings_pct >= 0 else "#DC2626",
                ),
                unsafe_allow_html=True,
            )

            st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)
            chart_cost, chart_prf = build_threshold_charts(df_th, selected_t)
            ch_l, ch_r = st.columns(2)
            ch_l.altair_chart(chart_cost, width="stretch")
            ch_r.altair_chart(chart_prf, width="stretch")
        else:
            st.info("Chưa có dữ liệu bảng ngưỡng chi phí từ API.")
    except Exception as exc:
        st.warning(f"Chưa tải được dữ liệu tối ưu ngưỡng (/api/v1/analytics/thresholds): {exc}")


# ===========================================================================
# TAB 5: Phân tích ProductCD & Nhật ký Kiểm toán
# ===========================================================================
with tab5:
    st.markdown("#### Phân tích Rủi ro & Thiếu dữ liệu theo ProductCD")
    try:
        prod_items = fetch_by_product(API_BASE_URL)
        if prod_items:
            df_prod = pd.DataFrame(prod_items)
            if "high_risk_rate" in df_prod.columns:
                df_prod["high_risk_rate_pct"] = (df_prod["high_risk_rate"].astype(float) * 100.0).round(2)
            else:
                df_prod["high_risk_rate_pct"] = (
                    df_prod["high_risk_count"] / df_prod["count"].replace(0, 1) * 100.0
                ).round(2)
            display_cols = [
                c
                for c in [
                    "ProductCD",
                    "count",
                    "high_risk_count",
                    "high_risk_rate_pct",
                    "avg_fraud_score",
                    "avg_missing_count",
                ]
                if c in df_prod.columns
            ]

            chart_missing = (
                alt.Chart(df_prod)
                .mark_circle(size=240, opacity=0.88)
                .encode(
                    x=alt.X("avg_missing_count:Q", title="Số trường thiếu trung bình (avg_missing_count)"),
                    y=alt.Y("avg_fraud_score:Q", title="Điểm gian lận trung bình (avg_fraud_score)"),
                    size=alt.Size("count:Q", title="Tổng giao dịch", scale=alt.Scale(range=[120, 950])),
                    color=alt.Color("ProductCD:N", title="ProductCD"),
                    tooltip=[
                        alt.Tooltip("ProductCD:N", title="ProductCD"),
                        alt.Tooltip("count:Q", title="Tổng GD", format=","),
                        alt.Tooltip("high_risk_count:Q", title="GD High Risk", format=","),
                        alt.Tooltip("high_risk_rate_pct:Q", title="Tỷ lệ High Risk (%)", format=".2f"),
                        alt.Tooltip("avg_fraud_score:Q", title="Điểm gian lận TB", format=".4f"),
                        alt.Tooltip("avg_missing_count:Q", title="Số trường thiếu TB", format=".2f"),
                    ],
                )
                .properties(height=300, title="Tương quan giữa Mức độ thiếu dữ liệu & Điểm gian lận theo ProductCD")
            )
            a_left, a_right = st.columns([1.25, 1.0])
            a_left.altair_chart(chart_missing, width="stretch")
            a_right.dataframe(
                df_prod[display_cols].rename(columns={
                    "ProductCD": "ProductCD",
                    "count": "Tổng GD",
                    "high_risk_count": "GD Rủi ro cao",
                    "high_risk_rate_pct": "Tỷ lệ High (%)",
                    "avg_fraud_score": "Điểm gian lận TB",
                    "avg_missing_count": "Trường thiếu TB",
                }),
                width="stretch",
                hide_index=True,
                height=300,
            )
        else:
            st.info("Chưa có dữ liệu thống kê theo ProductCD.")
    except Exception as exc:
        st.warning(f"Chưa tải được thống kê ProductCD: {exc}")

    st.divider()
    st.markdown("#### Nhật ký Kiểm duyệt (`review_audit_logs`)")
    try:
        logs_payload = fetch_audit_logs(API_BASE_URL, limit=100)
        total_logs = int(logs_payload.get("total", 0))
        log_items = logs_payload.get("items", [])

        h_col1, h_col2 = st.columns([2.5, 1.0])
        h_col1.caption(f"Tổng số lượt kiểm duyệt đã ghi nhận trên MongoDB Atlas: **{total_logs:,}**")

        if log_items:
            df_logs = pd.DataFrame(log_items)
            h_col2.download_button(
                "📥 Tải CSV Nhật ký kiểm toán",
                data=df_logs.to_csv(index=False).encode("utf-8-sig"),
                file_name="review_audit_logs.csv",
                mime="text/csv",
                width="stretch",
            )
            st.dataframe(df_logs, width="stretch", hide_index=True)
        else:
            st.info("Chưa có thao tác kiểm duyệt nào trong review_audit_logs.")
    except Exception as exc:
        st.warning(f"Chưa tải được nhật ký kiểm toán: {exc}")
