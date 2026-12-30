"""Giao diện Streamlit 5-Tab cho Hệ thống Phát hiện Gian lận & Làm sạch Dữ liệu Big Data."""

from __future__ import annotations

import html
import json
import math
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
    """Đọc cấu hình ưu tiên st.secrets (bọc try/except cho môi trường local), fallback env."""
    try:
        val = st.secrets.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    except Exception:
        pass
    return os.getenv(key, default).strip()


API_BASE_URL = _get_config("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
DEFAULT_REVIEW_API_KEY = _get_config("REVIEW_API_KEY", "")


# ---------------------------------------------------------------------------
# Human-readable Vietnamese domain dictionaries
# ---------------------------------------------------------------------------
PRODUCT_CD_LABELS: dict[str, str] = {
    "ALL": "Tất cả nhóm sản phẩm",
    "W": "W — Hàng hóa bán lẻ (Web/Retail)",
    "C": "C — Thanh toán trực tuyến không thẻ",
    "H": "H — Khách sạn / Lưu trú",
    "R": "R — Dịch vụ số / Giải trí",
    "S": "S — Dịch vụ đăng ký định kỳ",
}

REVIEW_STATUS_LABELS: dict[str, str] = {
    "ALL": "Tất cả trạng thái",
    "pending": "Chờ duyệt (pending)",
    "confirmed_fraud": "Xác nhận gian lận (confirmed_fraud)",
    "false_positive": "Cảnh báo nhầm (false_positive)",
    "needs_review": "Cần xác minh (needs_review)",
}

REVIEW_STATUS_SHORT: dict[str, str] = {
    "pending": "Chờ duyệt",
    "confirmed_fraud": "Xác nhận gian lận",
    "false_positive": "Cảnh báo nhầm",
    "needs_review": "Cần xác minh",
}

RISK_LEVEL_SHORT: dict[str, str] = {
    "high": "Cao (High)",
    "medium": "Trung bình (Medium)",
    "low": "Thấp (Low)",
}

DIFF_FIELD_LABELS: dict[str, str] = {
    "TransactionAmt": "TransactionAmt (Giá trị USD)",
    "ProductCD": "ProductCD (Nhóm sản phẩm)",
    "card1": "card1 (Mã thẻ chính)",
    "card2": "card2 (Mã ngân hàng)",
    "card3": "card3 (Mã quốc gia thẻ)",
    "card4": "card4 (Mạng thẻ)",
    "card5": "card5 (Mã phụ thẻ)",
    "card6": "card6 (Loại thẻ)",
    "addr1": "addr1 (Vùng địa chỉ)",
    "dist1": "dist1 (Khoảng cách địa lý)",
    "P_emaildomain": "P_emaildomain (Email người mua)",
    "DeviceType": "DeviceType (Loại thiết bị)",
    "id_30 -> os_family": "id_30 -> os_family (Hệ điều hành)",
    "id_31 -> browser_family": "id_31 -> browser_family (Trình duyệt)",
    "D1": "D1 (Độ lệch thời gian D1)",
    "D10": "D10 (Độ lệch thời gian D10)",
    "D15": "D15 (Ngày từ GD trước)",
}

SORT_FIELD_LABELS: dict[str, str] = {
    "fraud_score": "Điểm nghi ngờ gian lận (fraud_score)",
    "TransactionAmt": "Giá trị giao dịch USD (TransactionAmt)",
    "missing_count": "Số trường khuyết dữ liệu (missing_count)",
    "TransactionDT": "Mốc thời gian giao dịch (TransactionDT)",
}

CARD4_LABELS: dict[str, str] = {
    "visa": "Visa",
    "mastercard": "Mastercard",
    "discover": "Discover",
    "american express": "American Express",
    "missing": "Không có thông tin (NULL)",
}

CARD6_LABELS: dict[str, str] = {
    "debit": "Debit (Thẻ ghi nợ)",
    "credit": "Credit (Thẻ tín dụng)",
    "debit or credit": "Debit hoặc Credit",
    "charge card": "Charge Card (Thẻ thanh toán)",
    "missing": "Không có thông tin (NULL)",
}

DEVICE_TYPE_LABELS: dict[str, str] = {
    "desktop": "Máy tính (Desktop)",
    "mobile": "Di động (Mobile)",
    "missing": "Không có thông tin (NULL)",
}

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
            "Phân phối giá trị giao dịch TransactionAmt trước và sau quy trình Data Repair (kiểm định Mann–Whitney U).",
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
    "fix_invalid_amt": ("Sửa số tiền <= 0", "Bước M2: Sửa TransactionAmt <= 0 về trung vị nhóm"),
    "fix_negative_delta": ("Sửa D* âm về 0", "Bước M2: Sửa độ lệch thời gian D* âm về 0"),
    "clip_amt": ("Cắt trần P99.9", "Bước M2: Cắt biên phân vị P99.9 cho giá trị giao dịch ngoại lệ"),
    "norm_os": ("Chuẩn hóa hệ điều hành", "Bước M1: Gom họ hệ điều hành từ id_30"),
    "norm_browser": ("Chuẩn hóa trình duyệt", "Bước M1: Gom họ trình duyệt từ id_31"),
    "group_impute": ("Điền trung vị theo nhóm", "Bước M3: Điền khuyết trung vị theo nhóm (ProductCD, card4)"),
}

SANDBOX_PRESETS: dict[str, dict[str, Any]] = {
    "dirty_neg": {
        "button_label": "Kịch bản 1: Tiền âm & D15 âm",
        "title": "Kịch bản 1 — Giao dịch bẩn chứa giá trị âm & thiếu địa lý",
        "summary": (
            "Bơm giá trị âm (-120,50 USD), D15 âm (-5 ngày), khuyết 3 trường ngân hàng/địa lý "
            "(card2, addr1, dist1) và bí danh googlemail.com để kiểm chứng đồng thời bước M1 (chuẩn hóa chuỗi), "
            "M2 (sửa miền giá trị âm) và M3 (điền khuyết trung vị nhóm)."
        ),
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
        "button_label": "Kịch bản 2: Ngoại lệ 25.000 USD & thiếu địa chỉ",
        "title": "Kịch bản 2 — Giá trị ngoại lệ cực lớn & khuyết thông tin thiết bị",
        "summary": (
            "Bơm TransactionAmt = 25.000 USD vượt ngưỡng phân vị P99.9 của nhóm W, đồng thời để trống "
            "địa chỉ thanh toán (addr1), khoảng cách (dist1) và toàn bộ định danh thiết bị/OS/trình duyệt "
            "để kiểm chứng cắt biên P99.9 (clip_amt) và điền khuyết có điều kiện."
        ),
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
        "button_label": "Kịch bản 3: Mobile Android Chrome nhóm C",
        "title": "Kịch bản 3 — Thanh toán trực tuyến nhóm C trên thiết bị di động",
        "summary": (
            "Mô phỏng giao dịch nhóm sản phẩm C (tỷ lệ gian lận nền cao nhất 11,52%) từ thiết bị Mobile "
            "Android 7.0 / Chrome 62 for Android, D15 = 0 (giao dịch dồn dập) và khuyết addr1/dist1 "
            "để quan sát chuẩn hóa chuỗi thiết bị (norm_os, norm_browser) và điểm rủi ro cao."
        ),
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
    page_title="Hệ thống Giám sát Gian lận & Data Repair",
    page_icon=None,
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
:root {
    --bg-canvas: #F1F5F9;
    --bg-surface: #FFFFFF;
    --bg-subtle: #F8FAFC;
    --border-card: #CBD5E1;
    --border-input: #94A3B8;
    --ink-primary: #0F172A;
    --ink-secondary: #475569;
    --accent-navy: #1E3A8A;
    --accent-navy-hover: #1E40AF;
    --danger-ink: #B91C1C;
    --danger-bg: #FEE2E2;
    --danger-border: #FCA5A5;
    --warn-ink: #92400E;
    --warn-bg: #FEF3C7;
    --warn-border: #FCD34D;
    --ok-ink: #065F46;
    --ok-bg: #D1FAE5;
    --ok-border: #6EE7B7;
    --radius-card: 10px;
    --radius-ctrl: 8px;
}

.stApp {
    background-color: var(--bg-canvas);
    color: var(--ink-primary);
}
.block-container {
    padding-top: 3.0rem;
    padding-bottom: 2.5rem;
    max-width: 1400px;
}

/* Sidebar */
section[data-testid="stSidebar"] {
    background-color: var(--bg-surface);
    border-right: 1px solid var(--border-card);
}
section[data-testid="stSidebar"] .block-container {
    padding-top: 1.5rem;
}

/* Editorial Top Header (flat authoritative slate, zero flashy gradients) */
.ops-header {
    background-color: #0F172A;
    border: 1px solid #1E293B;
    border-radius: var(--radius-card);
    padding: 1.25rem 1.5rem;
    margin-bottom: 1.25rem;
    box-shadow: 0 2px 6px rgba(15, 23, 42, 0.12);
    color: #F8FAFC;
}
.ops-kicker {
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #93C5FD;
    margin-bottom: 0.35rem;
}
.ops-title {
    font-size: 1.5rem;
    font-weight: 700;
    line-height: 1.25;
    color: #FFFFFF;
    margin: 0;
    letter-spacing: -0.015em;
}
.ops-sub {
    font-size: 0.9rem;
    color: #CBD5E1;
    margin: 0.35rem 0 0.85rem 0;
}
.ops-meta-row {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
}
.ops-meta-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    padding: 0.25rem 0.65rem;
    border-radius: 6px;
    background-color: #1E293B;
    border: 1px solid #334155;
    color: #E2E8F0;
    font-size: 0.78rem;
    font-weight: 600;
}

/* Section kickers & subsection headers */
.section-kicker {
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.07em;
    text-transform: uppercase;
    color: var(--accent-navy);
    margin: 0.25rem 0 0.2rem 0;
}
.section-heading {
    font-size: 1.15rem;
    font-weight: 700;
    color: var(--ink-primary);
    margin: 0 0 0.25rem 0;
}
.section-desc {
    font-size: 0.88rem;
    color: var(--ink-secondary);
    margin: 0 0 0.85rem 0;
}
.form-group-header {
    border-bottom: 1px solid #E2E8F0;
    padding-bottom: 0.4rem;
    margin: 0.75rem 0 0.65rem 0;
}
.form-group-header:first-child {
    margin-top: 0;
}
.form-group-title {
    font-size: 0.92rem;
    font-weight: 700;
    color: var(--ink-primary);
    margin: 0;
}
.form-group-hint {
    font-size: 0.8rem;
    color: var(--ink-secondary);
    margin: 0.15rem 0 0 0;
}

/* Scenario summary callout */
.scenario-banner {
    background-color: var(--bg-surface);
    border: 1px solid var(--border-card);
    border-left: 4px solid var(--accent-navy);
    border-radius: var(--radius-card);
    padding: 0.85rem 1rem;
    margin: 0.5rem 0 0.85rem 0;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
}
.scenario-title {
    font-size: 0.88rem;
    font-weight: 700;
    color: var(--accent-navy);
    margin: 0 0 0.2rem 0;
}
.scenario-body {
    font-size: 0.85rem;
    color: var(--ink-primary);
    line-height: 1.45;
    margin: 0;
}

/* Elevated surfaces (Forms & bordered containers) */
div[data-testid="stForm"],
div[data-testid="stVerticalBlockBorderWrapper"] {
    background-color: var(--bg-surface);
    border: 1px solid var(--border-card) !important;
    border-radius: var(--radius-card) !important;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06);
}
div[data-testid="stForm"] {
    padding: 1.25rem 1.25rem 1rem 1.25rem;
}

/* High-contrast input fields */
div[data-baseweb="input"] > div,
div[data-baseweb="base-input"],
div[data-baseweb="select"] > div,
div[data-baseweb="textarea"] > div,
textarea {
    background-color: #FFFFFF !important;
    border: 1px solid var(--border-input) !important;
    border-radius: var(--radius-ctrl) !important;
    color: var(--ink-primary) !important;
}
div[data-baseweb="input"] > div:focus-within,
div[data-baseweb="select"] > div:focus-within,
div[data-baseweb="textarea"] > div:focus-within {
    border-color: var(--accent-navy-hover) !important;
    box-shadow: 0 0 0 2px rgba(30, 64, 175, 0.18) !important;
}
div[data-testid="stWidgetLabel"] label,
div[data-testid="stWidgetLabel"] p {
    font-size: 0.84rem !important;
    font-weight: 600 !important;
    color: var(--ink-primary) !important;
}

/* Crisp buttons (secondary & primary across Streamlit 1.38–1.68+) */
button[kind="secondary"],
button[data-testid="stBaseButton-secondary"] {
    background-color: #FFFFFF !important;
    border: 1px solid #94A3B8 !important;
    border-radius: var(--radius-ctrl) !important;
    color: var(--ink-primary) !important;
    font-weight: 600 !important;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.06) !important;
    transition: border-color 0.2s ease-out, background-color 0.2s ease-out, color 0.2s ease-out;
}
button[kind="secondary"]:hover,
button[data-testid="stBaseButton-secondary"]:hover {
    background-color: #EFF6FF !important;
    border-color: var(--accent-navy) !important;
    color: var(--accent-navy) !important;
}
button[kind="secondary"]:focus-visible,
button[data-testid="stBaseButton-secondary"]:focus-visible {
    outline: 2px solid #1E40AF !important;
    outline-offset: 2px !important;
}
button[kind="primary"],
button[data-testid="stBaseButton-primary"] {
    background-color: var(--accent-navy) !important;
    border: 1px solid var(--accent-navy) !important;
    border-radius: var(--radius-ctrl) !important;
    color: #FFFFFF !important;
    font-weight: 600 !important;
    box-shadow: 0 2px 5px rgba(30, 58, 138, 0.2) !important;
    transition: background-color 0.2s ease-out;
}
button[kind="primary"]:hover,
button[data-testid="stBaseButton-primary"]:hover {
    background-color: var(--accent-navy-hover) !important;
    border-color: var(--accent-navy-hover) !important;
}
button[kind="primary"]:focus-visible,
button[data-testid="stBaseButton-primary"]:focus-visible {
    outline: 2px solid #1E40AF !important;
    outline-offset: 2px !important;
}

/* Segmented pill button tray for ALL st.tabs (Streamlit 1.68+ div[role="tab"] & BaseWeb button[data-baseweb="tab"]) */
div[data-testid="stTabs"] [data-baseweb="tab-list"],
div[data-testid="stTabs"] [role="tablist"] {
    background-color: #FFFFFF !important;
    border: 1px solid #CBD5E1 !important;
    border-radius: 12px !important;
    padding: 0.4rem 0.45rem !important;
    gap: 0.45rem !important;
    flex-wrap: wrap !important;
    align-items: center !important;
    margin-bottom: 1rem !important;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06) !important;
    overflow: visible !important;
}
div[data-testid="stTabs"] [data-baseweb="tab"],
div[data-testid="stTabs"] [role="tab"] {
    background-color: #F8FAFC !important;
    border: 1px solid #CBD5E1 !important;
    border-bottom: 1px solid #CBD5E1 !important;
    border-radius: 8px !important;
    padding: 0.45rem 0.72rem !important;
    min-height: 2.3rem !important;
    height: auto !important;
    margin: 0 !important;
    color: #334155 !important;
    font-size: 0.85rem !important;
    font-weight: 600 !important;
    white-space: nowrap !important;
    cursor: pointer !important;
    box-shadow: 0 1px 1px rgba(15, 23, 42, 0.04) !important;
    transition: background-color 0.2s ease-out, border-color 0.2s ease-out, color 0.2s ease-out, box-shadow 0.2s ease-out;
}
div[data-testid="stTabs"] [data-baseweb="tab"]::before,
div[data-testid="stTabs"] [data-baseweb="tab"]::after,
div[data-testid="stTabs"] [role="tab"]::before,
div[data-testid="stTabs"] [role="tab"]::after {
    display: none !important;
    content: none !important;
}
div[data-testid="stTabs"] [data-baseweb="tab"] p,
div[data-testid="stTabs"] [data-baseweb="tab"] span,
div[data-testid="stTabs"] [data-baseweb="tab"] div,
div[data-testid="stTabs"] [role="tab"] p,
div[data-testid="stTabs"] [role="tab"] span,
div[data-testid="stTabs"] [role="tab"] div {
    color: #334155 !important;
    font-weight: 600 !important;
    font-size: 0.85rem !important;
    margin: 0 !important;
}
div[data-testid="stTabs"] [data-baseweb="tab"]:hover,
div[data-testid="stTabs"] [role="tab"]:hover {
    background-color: #EFF6FF !important;
    border-color: #93C5FD !important;
    border-bottom-color: #93C5FD !important;
    color: #1E3A8A !important;
}
div[data-testid="stTabs"] [data-baseweb="tab"]:hover p,
div[data-testid="stTabs"] [data-baseweb="tab"]:hover span,
div[data-testid="stTabs"] [data-baseweb="tab"]:hover div,
div[data-testid="stTabs"] [role="tab"]:hover p,
div[data-testid="stTabs"] [role="tab"]:hover span,
div[data-testid="stTabs"] [role="tab"]:hover div {
    color: #1E3A8A !important;
}
div[data-testid="stTabs"] [data-baseweb="tab"]:focus-visible,
div[data-testid="stTabs"] [role="tab"]:focus-visible {
    outline: 2px solid #1E40AF !important;
    outline-offset: 2px !important;
}
div[data-testid="stTabs"] [data-baseweb="tab"][aria-selected="true"],
div[data-testid="stTabs"] [role="tab"][aria-selected="true"] {
    background-color: #1E3A8A !important;
    border: 1px solid #1E3A8A !important;
    border-bottom: 1px solid #1E3A8A !important;
    color: #FFFFFF !important;
    box-shadow: 0 2px 6px rgba(30, 58, 138, 0.22) !important;
}
div[data-testid="stTabs"] [data-baseweb="tab"][aria-selected="true"] p,
div[data-testid="stTabs"] [data-baseweb="tab"][aria-selected="true"] span,
div[data-testid="stTabs"] [data-baseweb="tab"][aria-selected="true"] div,
div[data-testid="stTabs"] [role="tab"][aria-selected="true"] p,
div[data-testid="stTabs"] [role="tab"][aria-selected="true"] span,
div[data-testid="stTabs"] [role="tab"][aria-selected="true"] div {
    color: #FFFFFF !important;
}
div[data-testid="stTabs"] [data-baseweb="tab-highlight"],
div[data-testid="stTabs"] [data-baseweb="tab-border"],
div[data-testid="stTabs"] [role="tablist"] > [aria-hidden="true"] {
    display: none !important;
}

/* KPI cards */
.kpi-card {
    background-color: var(--bg-surface);
    border: 1px solid var(--border-card);
    border-top: 3px solid var(--accent, #1E3A8A);
    border-radius: var(--radius-card);
    padding: 0.95rem 1.1rem;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06);
    margin-bottom: 0.5rem;
    transition: border-color 0.2s ease-out, box-shadow 0.2s ease-out;
}
.kpi-card:hover {
    box-shadow: 0 4px 10px rgba(15, 23, 42, 0.09);
}
.kpi-label {
    font-size: 0.74rem;
    font-weight: 700;
    color: var(--ink-secondary);
    text-transform: uppercase;
    letter-spacing: 0.05em;
    margin-bottom: 0.3rem;
}
.kpi-value {
    font-size: 1.65rem;
    font-weight: 700;
    color: var(--ink-primary);
    line-height: 1.15;
    font-variant-numeric: tabular-nums;
}
.kpi-sub {
    font-size: 0.8rem;
    color: var(--ink-secondary);
    margin-top: 0.3rem;
}

/* Badges & status pills */
.badge {
    display: inline-block;
    padding: 0.2rem 0.6rem;
    border-radius: 6px;
    font-size: 0.76rem;
    font-weight: 700;
    margin: 0.15rem 0.25rem 0.15rem 0;
    line-height: 1.35;
    letter-spacing: 0.01em;
}
.badge-high { background: var(--danger-bg); color: var(--danger-ink); border: 1px solid var(--danger-border); }
.badge-medium { background: var(--warn-bg); color: var(--warn-ink); border: 1px solid var(--warn-border); }
.badge-low { background: var(--ok-bg); color: var(--ok-ink); border: 1px solid var(--ok-border); }
.badge-neutral { background: #E2E8F0; color: #334155; border: 1px solid #CBD5E1; }
.badge-flag { background: #EFF6FF; color: #1E3A8A; border: 1px solid #BFDBFE; }

.status-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.45rem;
    padding: 0.35rem 0.75rem;
    border-radius: 6px;
    font-size: 0.8rem;
    font-weight: 700;
    margin-bottom: 0.6rem;
}
.status-ok { background: #ECFDF5; color: #065F46; border: 1px solid #A7F3D0; }
.status-err { background: #FEF2F2; color: #B91C1C; border: 1px solid #FECACA; }
.status-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    display: inline-block;
}
.dot-ok { background-color: #059669; }
.dot-err { background-color: #DC2626; }

.decision-card {
    background-color: var(--bg-surface);
    border: 1px solid var(--border-card);
    border-left: 4px solid var(--accent, #1E3A8A);
    border-radius: var(--radius-card);
    padding: 0.85rem 1rem;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.05);
}
.verdict-pill {
    display: inline-block;
    padding: 0.22rem 0.6rem;
    border-radius: 6px;
    font-size: 0.82rem;
    font-weight: 700;
    margin: 0.3rem 0;
}
.verdict-flag { background: var(--danger-bg); color: var(--danger-ink); border: 1px solid var(--danger-border); }
.verdict-allow { background: var(--ok-bg); color: var(--ok-ink); border: 1px solid var(--ok-border); }

.badge-panel {
    background-color: var(--bg-surface);
    border: 1px solid var(--border-card);
    border-radius: var(--radius-card);
    padding: 0.75rem 1rem;
    margin: 0.5rem 0 0.9rem 0;
    line-height: 1.85;
}

@media (prefers-reduced-motion: reduce) {
    .kpi-card,
    button[kind="secondary"],
    button[data-testid="stBaseButton-secondary"],
    button[kind="primary"],
    button[data-testid="stBaseButton-primary"],
    div[data-testid="stTabs"] [data-baseweb="tab"],
    div[data-testid="stTabs"] [role="tab"] {
        transition: none !important;
    }
}
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# API helpers (cached reads + resilient 45s timeouts)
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
def render_section_header(kicker: str, title: str, desc: str = "") -> None:
    desc_html = f'<p class="section-desc">{html.escape(desc)}</p>' if desc else ""
    st.markdown(
        f'<div class="section-kicker">{html.escape(kicker)}</div>'
        f'<h3 class="section-heading">{html.escape(title)}</h3>'
        f"{desc_html}",
        unsafe_allow_html=True,
    )


def render_form_group_header(title: str, hint: str) -> None:
    st.markdown(
        f'<div class="form-group-header">'
        f'<p class="form-group-title">{html.escape(title)}</p>'
        f'<p class="form-group-hint">{html.escape(hint)}</p>'
        f"</div>",
        unsafe_allow_html=True,
    )


def render_kpi_card(label: str, value: str, sub: str = "", accent: str = "#1E3A8A") -> str:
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
        "high": "RỦI RO CAO (HIGH)",
        "medium": "RỦI RO TRUNG BÌNH (MEDIUM)",
        "low": "RỦI RO THẤP (LOW)",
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
    label = REVIEW_STATUS_LABELS.get(st_val, st_val)
    return f'<span class="badge {cls}">{html.escape(label)}</span>'


def flags_badges_html(flags: list[str] | None) -> str:
    if not flags:
        return '<span class="badge badge-neutral">Không kích hoạt cờ sửa lỗi</span>'
    parts: list[str] = []
    for flag in flags:
        code = str(flag)
        short_vi, desc = FLAG_LABELS.get(code, (code, code))
        label = f"{short_vi} ({code})" if short_vi != code else code
        parts.append(
            f'<span class="badge badge-flag" title="{html.escape(desc)}">'
            f"{html.escape(label)}</span>"
        )
    return "".join(parts)


def translate_repair_rule(rule: str) -> str:
    """Dịch mã quy tắc Data Repair từ backend sang giải thích tiếng Việt dễ hiểu."""
    raw = (rule or "").strip()
    if not raw or raw == "unchanged":
        return "Giữ nguyên"
    if raw == "group_impute(global)":
        return "Điền trung vị toàn cục (fallback)"
    if raw.startswith("group_impute"):
        suffix = raw[len("group_impute"):].strip()
        return f"Điền trung vị theo nhóm {suffix}".strip()
    if raw.startswith("clip_amt"):
        suffix = raw[len("clip_amt"):].strip()
        return f"Cắt trần ngoại lệ P99.9 {suffix}".strip()
    exact_map = {
        "norm_os": "Chuẩn hóa họ hệ điều hành",
        "norm_browser": "Chuẩn hóa họ trình duyệt",
        "canonicalize_email": "Chuẩn hóa tên miền email",
        "norm_email": "Chuẩn hóa tên miền email",
        "fix_invalid_amt": "Sửa số tiền <= 0 về trung vị",
        "fix_negative_delta": "Sửa độ lệch âm về 0",
        "fill_categorical": "Gán nhãn missing",
        "missing_label": "Gán nhãn missing",
        "repaired": "Đã làm sạch dữ liệu",
    }
    return exact_map.get(raw, raw)


def _format_api_error(exc: Exception) -> str:
    if isinstance(exc, (requests.exceptions.ReadTimeout, requests.exceptions.ConnectTimeout, requests.exceptions.ConnectionError)):
        return (
            "Máy chủ API đang khởi động lại (cold start 30–60 giây trên Render Free) "
            "hoặc tạm thời chưa phản hồi. Vui lòng nhấn 'Làm mới dữ liệu' ở thanh bên trái sau ít giây."
        )
    return str(exc)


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
    val = float(text)
    if not math.isfinite(val):
        raise ValueError("Non-finite number")
    return val


def style_diff_dataframe(df_show: pd.DataFrame) -> Any:
    """Tô nền xanh nhạt #EFF6FF & chữ đậm #1E3A8A cho các dòng đã sửa dữ liệu."""
    if df_show.empty or "Trạng thái" not in df_show.columns:
        return df_show
    try:
        def _highlight_row(row: pd.Series) -> list[str]:
            if row.get("Trạng thái") == "Đã sửa":
                return ["background-color: #EFF6FF; color: #1E3A8A; font-weight: 600"] * len(row)
            return [""] * len(row)

        return df_show.style.apply(_highlight_row, axis=1)
    except Exception:
        return df_show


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
            line={"color": "#1E3A8A", "strokeWidth": 2.5},
            color=alt.Gradient(
                gradient="linear",
                stops=[
                    alt.GradientStop(color="rgba(30, 58, 138, 0.24)", offset=0),
                    alt.GradientStop(color="rgba(30, 58, 138, 0.02)", offset=1),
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
        .mark_rule(color="#B91C1C", strokeDash=[5, 4], strokeWidth=2)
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
                    range=["#1E3A8A", "#DC2626", "#059669"],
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
            rule_raw = str(entry.get("rule") or ("unchanged" if not is_changed else "repaired"))
            rows.append({
                "Trường dữ liệu": DIFF_FIELD_LABELS.get(field, field),
                "Trước Repair (Raw)": _fmt_val(before),
                "Sau Repair (Repaired)": _fmt_val(after),
                "Quy tắc Repair": translate_repair_rule(rule_raw),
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
            "Trường dữ liệu": DIFF_FIELD_LABELS.get(k, k),
            "Trước Repair (Raw)": _fmt_val(b_val),
            "Sau Repair (Repaired)": _fmt_val(a_val),
            "Quy tắc Repair": translate_repair_rule("repaired" if is_changed else "unchanged"),
            "Trạng thái": "Đã sửa" if is_changed else "Giữ nguyên",
            "_changed": is_changed,
        })
    return pd.DataFrame(rows), changed_fields


# ---------------------------------------------------------------------------
# Session state initialization & callbacks
# ---------------------------------------------------------------------------
SANDBOX_FIELD_KEYS = [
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
]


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
        "sandbox_active_preset": "dirty_neg",
        "sandbox_result": None,
        "sandbox_autorun_done": False,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

    preset = SANDBOX_PRESETS["dirty_neg"]
    for field in SANDBOX_FIELD_KEYS:
        key = f"sb_{field}"
        if key not in st.session_state:
            st.session_state[key] = preset[field]


def _apply_sandbox_preset(preset_key: str) -> None:
    preset = SANDBOX_PRESETS[preset_key]
    for field in SANDBOX_FIELD_KEYS:
        st.session_state[f"sb_{field}"] = preset[field]
    st.session_state["sandbox_active_preset"] = preset_key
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
api_online = False
api_db_label = "bigdata_fraud"
try:
    health_data = fetch_health(API_BASE_URL)
    api_online = True
    api_db_label = str(health_data.get("database", "bigdata_fraud"))
except Exception:
    api_online = False

with st.sidebar:
    st.markdown('<div class="section-kicker">TRẠNG THÁI KẾT NỐI</div>', unsafe_allow_html=True)
    if api_online:
        st.markdown(
            f'<div class="status-pill status-ok">'
            f'<span class="status-dot dot-ok"></span>API Trực tuyến · {html.escape(api_db_label)}'
            f"</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div class="status-pill status-err">'
            '<span class="status-dot dot-err"></span>API Ngoại tuyến / Đang khởi động'
            "</div>",
            unsafe_allow_html=True,
        )
        st.caption(f"Endpoint: `{API_BASE_URL}` (timeout {HTTP_TIMEOUT}s)")

    if st.button("Làm mới dữ liệu", width="stretch", type="primary"):
        st.cache_data.clear()
        st.rerun()

    st.divider()
    st.markdown('<div class="section-kicker">XÁC THỰC KIỂM DUYỆT (TÙY CHỌN)</div>', unsafe_allow_html=True)
    user_api_key = st.text_input(
        "Khóa X-API-Key cho thao tác cập nhật",
        value="",
        type="password",
        placeholder="Bỏ trống nếu API không bật khóa",
        help="Nếu máy chủ FastAPI bật biến môi trường REVIEW_API_KEY, nhập khóa tại đây để gửi kèm header X-API-Key khi lưu kết quả kiểm duyệt.",
    )
    effective_api_key = user_api_key.strip() or DEFAULT_REVIEW_API_KEY
    if DEFAULT_REVIEW_API_KEY and not user_api_key.strip():
        st.caption("Đã nạp sẵn khóa kiểm duyệt từ cấu hình môi trường.")

    st.divider()
    st.markdown('<div class="section-kicker">THÔNG SỐ ĐỀ TÀI</div>', unsafe_allow_html=True)
    st.caption(
        "**HUFLIT · IT252BIDA_10_2026**\n\n"
        "- Tập dữ liệu gốc: **590.540** giao dịch (IEEE-CIS)\n"
        "- Mẫu giám sát Atlas: **30.000** bản ghi\n"
        "- Mô hình tốt nhất: **LightGBM M5** (PR-AUC **0,4844**)\n"
        "- Ngưỡng tối ưu chi phí: **0,050** (tiết kiệm **43,02%**)"
    )


# ---------------------------------------------------------------------------
# Editorial Header & 5 Main Tabs
# ---------------------------------------------------------------------------
header_status_dot = "dot-ok" if api_online else "dot-err"
header_status_txt = f"API Trực tuyến ({api_db_label})" if api_online else "API Đang kết nối"

st.markdown(
    f"""
    <div class="ops-header">
        <div class="ops-kicker">HỆ THỐNG GIÁM SÁT RỦI RO &amp; LÀM SẠCH DỮ LIỆU GIAO DỊCH · HUFLIT IT252BIDA</div>
        <h1 class="ops-title">Phát hiện Gian lận Tài chính &amp; Automated Data Repair (Big Data)</h1>
        <p class="ops-sub">
            Quy trình PySpark 5 bước (M1–M5) · Lưu trữ MongoDB Atlas · FastAPI REST v2.0 · Mô phỏng ngưỡng chi phí thực nghiệm
        </p>
        <div class="ops-meta-row">
            <span class="ops-meta-pill"><span class="status-dot {header_status_dot}"></span>{html.escape(header_status_txt)}</span>
            <span class="ops-meta-pill">590.540 GD IEEE-CIS</span>
            <span class="ops-meta-pill">30.000 Mẫu giám sát Atlas</span>
            <span class="ops-meta-pill">LightGBM M5 · PR-AUC 0,4844</span>
        </div>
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
# TAB 1: Tổng quan & Biểu đồ
# ===========================================================================
with tab1:
    render_section_header(
        "CHỈ SỐ GIÁM SÁT THỜI GIAN THỰC",
        "Tổng quan Tập giao dịch trên MongoDB Atlas",
        "Dữ liệu tổng hợp trực tiếp từ collection repaired_transactions và review_audit_logs thông qua FastAPI.",
    )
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
            render_kpi_card("Tổng giao dịch (Atlas)", f"{total_tx:,}", f"Điểm rủi ro trung bình: {avg_score:.4f}", "#1E3A8A"),
            unsafe_allow_html=True,
        )
        k2.markdown(
            render_kpi_card("Bản ghi đã Repair", f"{repaired_tx:,}", f"{rep_pct:.1f}% có cờ làm sạch dữ liệu", "#0F766E"),
            unsafe_allow_html=True,
        )
        k3.markdown(
            render_kpi_card("Rủi ro cao (High)", f"{high_risk:,}", f"{hr_pct:.1f}% · Med {med_risk:,} · Low {low_risk:,}", "#B91C1C"),
            unsafe_allow_html=True,
        )
        k4.markdown(
            render_kpi_card("Đã kiểm duyệt", f"{reviewed:,}", "Ghi nhận trên review_audit_logs", "#B45309"),
            unsafe_allow_html=True,
        )
    except Exception as exc:
        st.warning(f"Chưa tải được chỉ số tổng quan từ FastAPI: {_format_api_error(exc)}")

    st.markdown("<div style='height:0.6rem;'></div>", unsafe_allow_html=True)
    render_section_header(
        "PHÂN BỐ THEO NHÓM SẢN PHẨM",
        "Biểu đồ tương tác Sản lượng & Mức độ Rủi ro theo ProductCD",
        "Di chuột lên từng cột để xem tổng giao dịch, số giao dịch rủi ro cao, điểm gian lận trung bình và số trường khuyết.",
    )
    try:
        prod_items = fetch_by_product(API_BASE_URL)
        if prod_items:
            df_prod = pd.DataFrame(prod_items)
            c_vol, c_score = build_product_charts(df_prod)
            col_l, col_r = st.columns(2)
            with col_l.container(border=True):
                st.altair_chart(c_vol, width="stretch")
            with col_r.container(border=True):
                st.altair_chart(c_score, width="stretch")
        else:
            st.info("Chưa có dữ liệu thống kê theo ProductCD.")
    except Exception as exc:
        st.warning(f"Chưa tải được biểu đồ ProductCD từ API: {_format_api_error(exc)}")

    st.divider()
    render_section_header(
        "THƯ VIỆN BIỂU ĐỒ THỰC NGHIỆM",
        "Kết quả EDA 590.540 giao dịch, Kiểm định thống kê R và Đánh giá 5 Mô hình",
        "Chọn nhóm biểu đồ bên dưới để xem chi tiết từng giai đoạn nghiên cứu.",
    )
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
                    with cols[idx % 2].container(border=True):
                        st.image(str(img_path), caption=caption, width="stretch")


# ===========================================================================
# TAB 2: Tra cứu Giao dịch
# ===========================================================================
with tab2:
    render_section_header(
        "TRA CỨU & LỌC DỮ LIỆU ATLAS",
        "Danh sách Giao dịch Nghi ngờ (repaired_transactions)",
        "Lọc theo ngưỡng điểm rủi ro, nhóm sản phẩm, trạng thái kiểm duyệt hoặc tìm chính xác theo mã TransactionID.",
    )
    with st.container(border=True):
        f1, f2, f3, f4 = st.columns([1.3, 1.15, 1.15, 1.0])
        min_risk = f1.slider(
            "Ngưỡng điểm nghi ngờ tối thiểu (fraud_score)",
            0.0,
            1.0,
            step=0.05,
            key="tx_min_risk",
            help="Chỉ hiển thị các giao dịch có điểm gian lận lớn hơn hoặc bằng ngưỡng đã chọn.",
        )
        product_cd = f2.selectbox(
            "Nhóm sản phẩm (ProductCD)",
            ["ALL", "W", "H", "C", "S", "R"],
            format_func=lambda x: PRODUCT_CD_LABELS.get(x, x),
            key="tx_product_cd",
            help="Lọc giao dịch theo loại hình sản phẩm thanh toán.",
        )
        review_status = f3.selectbox(
            "Trạng thái kiểm duyệt",
            ["ALL", "pending", "confirmed_fraud", "false_positive", "needs_review"],
            format_func=lambda x: REVIEW_STATUS_LABELS.get(x, x),
            key="tx_review_status",
            help="Lọc theo trạng thái xử lý của chuyên viên kiểm duyệt.",
        )
        tx_id_raw = f4.text_input(
            "Tìm chính xác mã TransactionID",
            key="tx_id_search",
            placeholder="VD: 3128430",
            help="Nhập mã giao dịch nguyên dương để tra cứu chính xác (bỏ qua các bộ lọc khác).",
        )

        s1, s2, s3, s4 = st.columns([1.35, 0.95, 0.85, 0.95])
        sort_by = s1.selectbox(
            "Sắp xếp kết quả theo",
            ["fraud_score", "TransactionAmt", "missing_count", "TransactionDT"],
            format_func=lambda x: SORT_FIELD_LABELS.get(x, x),
            key="tx_sort_by",
        )
        sort_dir = s2.selectbox(
            "Thứ tự sắp xếp",
            ["desc", "asc"],
            format_func=lambda x: "Giảm dần (Cao -> Thấp)" if x == "desc" else "Tăng dần (Thấp -> Cao)",
            key="tx_sort_dir",
        )
        page_size = s3.selectbox(
            "Số dòng mỗi trang",
            [25, 50],
            key="tx_page_size",
        )
        s4.markdown("<div style='height: 1.75rem;'></div>", unsafe_allow_html=True)
        s4.button("Đặt lại bộ lọc", width="stretch", on_click=_reset_tx_filters)

    tx_id_filter: int | None = None
    tx_id_error = False
    if tx_id_raw.strip():
        if tx_id_raw.strip().isdigit() and int(tx_id_raw.strip()) >= 1:
            tx_id_filter = int(tx_id_raw.strip())
        else:
            st.error("Mã TransactionID phải là số nguyên dương >= 1 (ví dụ: 3128430).")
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
            st.session_state["tx_page"] = cur_page

            start_row = skip + 1 if items else 0
            end_row = skip + len(items)
            st.info(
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

                df_display = df_tx.copy()
                if "review_status" in df_display.columns:
                    df_display["review_status"] = df_display["review_status"].map(
                        lambda x: REVIEW_STATUS_SHORT.get(str(x), str(x))
                    )
                if "risk_level" in df_display.columns:
                    df_display["risk_level"] = df_display["risk_level"].map(
                        lambda x: RISK_LEVEL_SHORT.get(str(x).lower(), str(x))
                    )
                if "isFraud" in df_display.columns:
                    df_display["isFraud"] = df_display["isFraud"].map(
                        lambda x: "Gian lận (1)" if x == 1 else ("Hợp lệ (0)" if x == 0 else _fmt_val(x))
                    )
                if "repair_flags" in df_display.columns:
                    df_display["repair_flags"] = df_display["repair_flags"].map(
                        lambda fl: ", ".join(FLAG_LABELS.get(str(f), (str(f), ""))[0] for f in fl)
                        if isinstance(fl, list) and fl
                        else "Không có"
                    )

                tx_rename_map = {
                    "TransactionID": "Mã GD",
                    "ProductCD": "Nhóm SP",
                    "TransactionAmt": "Giá trị (USD)",
                    "fraud_score": "Điểm gian lận",
                    "risk_level": "Mức rủi ro",
                    "missing_count": "Số trường thiếu",
                    "repair_flags": "Cờ sửa dữ liệu",
                    "review_status": "Trạng thái duyệt",
                    "TransactionDT": "Mốc thời gian",
                    "isFraud": "Nhãn gốc",
                }
                with st.container(border=True):
                    st.dataframe(df_display.rename(columns=tx_rename_map), width="stretch", hide_index=True)

                p_prev, p_info, p_next, d_csv, d_json = st.columns([0.9, 1.1, 0.9, 1.1, 1.1])
                if p_prev.button("Trang trước", disabled=(cur_page <= 0), width="stretch"):
                    st.session_state["tx_page"] = max(0, cur_page - 1)
                    st.rerun()
                p_info.markdown(
                    f"<div style='text-align:center; padding-top:0.5rem; font-weight:700; color:#0F172A;'>"
                    f"Trang {cur_page + 1} / {total_pages}</div>",
                    unsafe_allow_html=True,
                )
                if p_next.button("Trang sau", disabled=(cur_page + 1 >= total_pages), width="stretch"):
                    st.session_state["tx_page"] = min(total_pages - 1, cur_page + 1)
                    st.rerun()

                csv_bytes = df_tx.to_csv(index=False).encode("utf-8-sig")
                json_bytes = json.dumps(items, ensure_ascii=False, indent=2).encode("utf-8")
                d_csv.download_button(
                    "Tải CSV (trang này)",
                    data=csv_bytes,
                    file_name=f"fraud_transactions_p{cur_page + 1}.csv",
                    mime="text/csv",
                    width="stretch",
                )
                d_json.download_button(
                    "Tải JSON (trang này)",
                    data=json_bytes,
                    file_name=f"fraud_transactions_p{cur_page + 1}.json",
                    mime="application/json",
                    width="stretch",
                )

                with st.container(border=True):
                    st.markdown(
                        '<div class="section-kicker">CHUYỂN NHANH SANG KIỂM DUYỆT</div>'
                        '<p class="form-group-title" style="margin-bottom:0.5rem;">'
                        "Chọn giao dịch để mở bảng đối chiếu Trước/Sau Data Repair ở Tab 3</p>",
                        unsafe_allow_html=True,
                    )
                    tx_options = [int(row["TransactionID"]) for row in items if "TransactionID" in row]
                    tx_labels = {
                        int(r["TransactionID"]): (
                            f"#{r['TransactionID']} · Nhóm {r.get('ProductCD', '?')} · "
                            f"{_fmt_val(r.get('TransactionAmt'))} USD · "
                            f"Điểm gian lận = {float(r.get('fraud_score', 0)):.4f} "
                            f"({RISK_LEVEL_SHORT.get(str(r.get('risk_level', '')).lower(), str(r.get('risk_level', '?')))})"
                        )
                        for r in items
                        if "TransactionID" in r
                    }
                    q1, q2 = st.columns([2.5, 1.0])
                    chosen_id = q1.selectbox(
                        "Chọn giao dịch từ trang hiện tại",
                        options=tx_options,
                        format_func=lambda x: tx_labels.get(x, str(x)),
                        label_visibility="collapsed",
                    )
                    if q2.button(
                        "Nạp vào Tab 3",
                        type="primary",
                        width="stretch",
                        on_click=_select_tx_for_tab3,
                        args=(chosen_id,),
                    ):
                        st.toast(f"Đã nạp TransactionID={chosen_id} sang Tab 3.")
                        st.success(
                            f"Đã chọn **TransactionID = {chosen_id}**. "
                            "Chuyển sang **Tab 3 (So sánh Repair & Kiểm duyệt)** để xem đối chiếu chi tiết."
                        )
            else:
                st.info("Không có giao dịch nào khớp điều kiện lọc hiện tại.")
        except Exception as exc:
            st.error(f"Lỗi truy vấn danh sách giao dịch: {_format_api_error(exc)}")


# ===========================================================================
# TAB 3: So sánh Repair & Kiểm duyệt
# ===========================================================================
with tab3:
    render_section_header(
        "ĐỐI CHIẾU & XỬ LÝ NGOẠI LỆ",
        "So sánh Trước Repair (raw_transactions) và Sau Repair (repaired_transactions)",
        "Kiểm tra chi tiết các trường dữ liệu đã được làm sạch theo quy tắc M1–M5 và ghi nhận quyết định kiểm duyệt vào nhật ký bất biến.",
    )
    with st.container(border=True):
        t3_c1, t3_c2, t3_c3 = st.columns([1.4, 0.9, 1.7])
        tx_id_input = t3_c1.number_input(
            "Mã giao dịch cần đối chiếu (TransactionID)",
            min_value=1,
            step=1,
            key="tab3_tx_input",
            help="Nhập mã giao dịch có trong collection repaired_transactions (mặc định mẫu minh họa #3128430).",
        )
        t3_c2.markdown("<div style='height: 1.75rem;'></div>", unsafe_allow_html=True)
        if t3_c2.button("Tải đối chiếu", type="primary", width="stretch"):
            st.cache_data.clear()
        st.session_state["selected_tx_id"] = int(tx_id_input)

        t3_c3.markdown("<div style='height: 1.9rem;'></div>", unsafe_allow_html=True)
        only_changed = t3_c3.checkbox(
            "Chỉ hiển thị các trường đã thay đổi sau Data Repair",
            value=False,
        )

    active_tx_id = int(st.session_state["selected_tx_id"])

    compare_data: dict[str, Any] | None = None
    compare_mode = "none"
    try:
        compare_data, compare_mode = fetch_transaction_compare(API_BASE_URL, active_tx_id)
    except Exception as exc:
        st.error(f"Lỗi gọi API đối chiếu cho TransactionID={active_tx_id}: {_format_api_error(exc)}")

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
        prod_code = str(rep_meta.get("ProductCD", "N/A"))

        gt_badge = (
            '<span class="badge badge-high">Nhãn gốc: Gian lận (1)</span>'
            if is_fraud_gt == 1
            else ('<span class="badge badge-low">Nhãn gốc: Hợp lệ (0)</span>' if is_fraud_gt == 0 else "")
        )
        reviewer_info = (
            f' <span class="badge badge-neutral">Người duyệt: {html.escape(str(reviewer_prev))}</span>'
            if reviewer_prev
            else ""
        )

        m1, m2, m3, m4 = st.columns(4)
        m1.markdown(
            render_kpi_card("Mã giao dịch", f"#{active_tx_id}", PRODUCT_CD_LABELS.get(prod_code, f"ProductCD: {prod_code}"), "#1E3A8A"),
            unsafe_allow_html=True,
        )
        m2.markdown(
            render_kpi_card("Điểm rủi ro (fraud_score)", f"{score_val:.4f}", "Ngưỡng tối ưu 0,050 · Best-F1 0,225", "#B91C1C" if score_val >= 0.5 else "#B45309"),
            unsafe_allow_html=True,
        )
        m3.markdown(
            render_kpi_card("Trường khuyết phát hiện", f"{miss_cnt}", "Đã điền khuyết trung vị theo nhóm", "#0F766E"),
            unsafe_allow_html=True,
        )
        m4.markdown(
            render_kpi_card(
                "Cờ Repair kích hoạt",
                f"{len(flags)}",
                f"Trạng thái: {REVIEW_STATUS_SHORT.get(rev_status, rev_status)}",
                "#475569",
            ),
            unsafe_allow_html=True,
        )

        st.markdown(
            f'<div class="badge-panel">'
            f"<strong>Mức rủi ro:</strong> {risk_badge_html(risk_lv)} &nbsp; "
            f"<strong>Trạng thái kiểm duyệt:</strong> {status_badge_html(rev_status)} "
            f"{gt_badge}{reviewer_info}<br>"
            f"<strong>Cờ Data Repair:</strong> {flags_badges_html(flags)}"
            f"</div>",
            unsafe_allow_html=True,
        )

        col_diff, col_form = st.columns([1.95, 1.0])
        with col_diff:
            with st.container(border=True):
                st.markdown(
                    '<div class="section-kicker">BẢNG ĐỐI CHIẾU TRƯỜNG DỮ LIỆU</div>'
                    '<p class="form-group-title">Trước Repair (raw_transactions) vs Sau Repair (repaired_transactions)</p>',
                    unsafe_allow_html=True,
                )
                if compare_mode == "compare":
                    df_diff, changed_list = build_diff_dataframe(compare_data)
                    if not df_diff.empty:
                        if only_changed:
                            df_show = df_diff[df_diff["_changed"]].drop(columns=["_changed"])
                        else:
                            df_show = df_diff.drop(columns=["_changed"])
                        st.caption(
                            f"Tổng số trường đối chiếu: **{len(df_diff)}** · "
                            f"Số trường đã sửa (tô nền xanh): **{int(df_diff['_changed'].sum())}**"
                            + (f" — {', '.join(changed_list[:8])}" if changed_list else "")
                        )
                        st.dataframe(style_diff_dataframe(df_show), width="stretch", hide_index=True, height=390)
                    else:
                        st.info("Không có chênh lệch trường dữ liệu để hiển thị.")
                else:
                    st.info("Backend hiện chỉ trả về `/transactions/{id}`. Hiển thị bản ghi đã sửa:")
                    df_single = pd.DataFrame([
                        {"Trường dữ liệu": k, "Giá trị sau Repair": _fmt_val(v)}
                        for k, v in compare_data.items()
                    ])
                    st.dataframe(df_single, width="stretch", hide_index=True, height=390)

        with col_form:
            with st.form("review_submit_form"):
                st.markdown(
                    '<div class="section-kicker">CẬP NHẬT KIỂM DUYỆT</div>'
                    '<p class="form-group-title" style="margin-bottom:0.65rem;">Ghi nhận quyết định vào review_audit_logs</p>',
                    unsafe_allow_html=True,
                )
                new_status = st.selectbox(
                    "Quyết định kiểm duyệt mới",
                    ["confirmed_fraud", "false_positive", "needs_review"],
                    format_func=lambda x: REVIEW_STATUS_LABELS.get(x, x),
                    help="Chọn kết luận sau khi đối chiếu dữ liệu gốc và điểm rủi ro.",
                )
                reviewer = st.text_input(
                    "Tên chuyên viên kiểm duyệt",
                    value="analyst_01",
                    max_chars=64,
                    help="Định danh người thực hiện thao tác kiểm duyệt (lưu vào nhật ký kiểm toán).",
                )
                note = st.text_area(
                    "Ghi chú nghiệp vụ",
                    value="",
                    max_chars=500,
                    placeholder="Nhập lý do xác nhận gian lận hoặc cảnh báo nhầm...",
                    help="Mô tả ngắn căn cứ nghiệp vụ để phục vụ truy vết kiểm toán sau này.",
                )
                submitted = st.form_submit_button("Lưu kết quả kiểm duyệt", type="primary", width="stretch")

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
                            "Backend yêu cầu xác thực X-API-Key (HTTP 401). "
                            "Vui lòng nhập khóa REVIEW_API_KEY ở thanh bên trái."
                        )
                    elif r_patch.status_code in (404, 422):
                        st.error(f"Từ chối cập nhật ({r_patch.status_code}): {r_patch.text}")
                    else:
                        r_patch.raise_for_status()
                        res = r_patch.json()
                        st.cache_data.clear()
                        prev_vi = REVIEW_STATUS_SHORT.get(str(res.get("previous_status")), str(res.get("previous_status")))
                        new_vi = REVIEW_STATUS_SHORT.get(str(res.get("new_status")), str(res.get("new_status")))
                        st.success(
                            f"Đã cập nhật TransactionID={active_tx_id}: "
                            f"{prev_vi} -> {new_vi} và ghi vào review_audit_logs."
                        )
                except Exception as exc:
                    st.error(f"Lỗi gửi kết quả kiểm duyệt: {_format_api_error(exc)}")


# ===========================================================================
# TAB 4: Sandbox & Tối ưu Chi phí
# ===========================================================================
with tab4:
    render_section_header(
        "BƯỚC 1 · SANDBOX DATA REPAIR 5 BƯỚC (M1–M5)",
        "Mô phỏng Làm sạch Dữ liệu Bẩn & Chấm điểm Rủi ro Tức thì",
        "Chọn 1 kịch bản giao dịch có sẵn bên dưới hoặc tự điều chỉnh từng nhóm thông số để xem hệ thống tự động sửa lỗi và quyết định chặn theo 3 ngưỡng.",
    )

    active_preset_key = st.session_state.get("sandbox_active_preset", "dirty_neg")
    pb1, pb2, pb3 = st.columns(3)
    for col, pkey in zip((pb1, pb2, pb3), ("dirty_neg", "outlier_amt", "mobile_c")):
        col.button(
            SANDBOX_PRESETS[pkey]["button_label"],
            width="stretch",
            type="primary" if active_preset_key == pkey else "secondary",
            on_click=_apply_sandbox_preset,
            args=(pkey,),
        )

    active_preset = SANDBOX_PRESETS.get(active_preset_key, SANDBOX_PRESETS["dirty_neg"])
    st.markdown(
        f'<div class="scenario-banner">'
        f'<p class="scenario-title">{html.escape(active_preset["title"])}</p>'
        f'<p class="scenario-body">{html.escape(active_preset["summary"])}</p>'
        f"</div>",
        unsafe_allow_html=True,
    )

    with st.form("sandbox_repair_form"):
        render_form_group_header(
            "Nhóm 1: Thông tin giao dịch & thẻ thanh toán",
            "Xác định nhóm sản phẩm, giá trị thanh toán (kiểm tra lỗi âm / cắt biên P99.9 bước M2) và loại thẻ.",
        )
        r1c1, r1c2, r1c3, r1c4 = st.columns(4)
        sb_product = r1c1.selectbox(
            "Nhóm sản phẩm (ProductCD)",
            ["W", "C", "H", "R", "S"],
            format_func=lambda x: PRODUCT_CD_LABELS.get(x, x),
            key="sb_ProductCD",
            help="Loại hình giao dịch theo chuẩn IEEE-CIS; dùng làm khóa gom nhóm trung vị và ngưỡng P99.9.",
        )
        sb_amt = r1c2.number_input(
            "Giá trị giao dịch (USD)",
            step=10.0,
            format="%.2f",
            key="sb_TransactionAmt",
            help="Nhập số âm như -120.5 hoặc cực lớn như 25000 để kích hoạt bước sửa ngoại lệ M2.",
        )
        sb_card4 = r1c3.selectbox(
            "Mạng phát hành thẻ",
            ["visa", "mastercard", "discover", "american express", "missing"],
            format_func=lambda x: CARD4_LABELS.get(x, x),
            key="sb_card4",
            help="Tổ chức phát hành thẻ (card4), kết hợp với ProductCD để điền khuyết trung vị theo nhóm ở bước M3.",
        )
        sb_card6 = r1c4.selectbox(
            "Loại thẻ thanh toán",
            ["debit", "credit", "debit or credit", "charge card", "missing"],
            format_func=lambda x: CARD6_LABELS.get(x, x),
            key="sb_card6",
            help="Phân loại thẻ ghi nợ hoặc tín dụng (card6).",
        )

        render_form_group_header(
            "Nhóm 2: Định danh ngân hàng & địa lý (để trống = NULL để thử điền khuyết bước M3)",
            "Các ô để trống sẽ tự động tăng bộ đếm missing_count và được điền khuyết theo trung vị nhóm (ProductCD, card4).",
        )
        r2c1, r2c2, r2c3, r2c4 = st.columns(4)
        sb_card2 = r2c1.text_input(
            "Mã ngân hàng phát hành (card2)",
            key="sb_card2",
            placeholder="VD: 321 — bỏ trống để điền trung vị",
            help="Mã định danh ngân hàng phát hành thẻ (100–600). Bỏ trống = NULL để kích hoạt điền trung vị theo nhóm.",
        )
        sb_addr1 = r2c2.text_input(
            "Mã vùng địa chỉ thanh toán (addr1)",
            key="sb_addr1",
            placeholder="VD: 299 — bỏ trống = NULL",
            help="Mã khu vực địa chỉ thanh toán (100–540). Bỏ trống sẽ được điền khuyết theo nhóm.",
        )
        sb_dist1 = r2c3.text_input(
            "Khoảng cách giao dịch (dist1)",
            key="sb_dist1",
            placeholder="VD: 19 — bỏ trống = NULL",
            help="Khoảng cách địa lý ước tính giữa địa chỉ thanh toán và điểm giao dịch. Bỏ trống = NULL.",
        )
        sb_d15 = r2c4.text_input(
            "Số ngày từ giao dịch trước (D15)",
            key="sb_D15",
            placeholder="VD: -5 (lỗi âm) hoặc 12",
            help="Độ lệch thời gian (ngày) kể từ giao dịch trước. Số âm như -5 là lỗi dữ liệu và sẽ được sửa về 0 ở bước M2.",
        )

        render_form_group_header(
            "Nhóm 3: Môi trường thiết bị & email (chuẩn hóa chuỗi thô bước M1)",
            "Kiểm tra khả năng chuẩn hóa bí danh email, gom họ hệ điều hành (id_30) và gom họ trình duyệt (id_31).",
        )
        r3c1, r3c2, r3c3, r3c4 = st.columns(4)
        sb_dev = r3c1.selectbox(
            "Loại thiết bị",
            ["desktop", "mobile", "missing"],
            format_func=lambda x: DEVICE_TYPE_LABELS.get(x, x),
            key="sb_DeviceType",
            help="Thiết bị thực hiện thanh toán (DeviceType).",
        )
        sb_email = r3c2.text_input(
            "Tên miền email người mua",
            key="sb_P_emaildomain",
            placeholder="VD: googlemail.com -> gmail.com",
            help="Trường P_emaildomain. Bí danh như googlemail.com hoặc chữ hoa sẽ được chuẩn hóa về gmail.com.",
        )
        sb_id30 = r3c3.text_input(
            "Hệ điều hành gốc (chưa chuẩn hóa)",
            key="sb_id_30",
            placeholder="VD: Windows 10, Android 7.0",
            help="Trường id_30 thô; hệ thống gom về họ chuẩn (Windows, iOS, Android, macOS, Other).",
        )
        sb_id31 = r3c4.text_input(
            "Trình duyệt gốc (chưa chuẩn hóa)",
            key="sb_id_31",
            placeholder="VD: chrome 63.0, safari 11.0",
            help="Trường id_31 thô; hệ thống gom về họ chuẩn (Chrome, Safari, Firefox, Edge, Other).",
        )

        st.markdown("<div style='height:0.35rem;'></div>", unsafe_allow_html=True)
        run_sandbox = st.form_submit_button("Chạy Data Repair & Chấm điểm rủi ro", type="primary", width="stretch")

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
            st.error("Các ô số (card2, addr1, dist1, D15) phải là số thực hữu hạn hợp lệ hoặc để trống.")
        except Exception as exc:
            st.warning(f"Chưa gọi được endpoint Sandbox: {_format_api_error(exc)}")

    sb_res = st.session_state.get("sandbox_result")
    if isinstance(sb_res, dict):
        est_score = float(sb_res.get("estimated_risk_score", 0.0) or 0.0)
        sb_risk = str(sb_res.get("risk_level", "low"))
        sb_flags = sb_res.get("repair_flags") or []
        sb_miss = int(sb_res.get("missing_count", 0) or 0)

        st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)
        render_section_header(
            "KẾT QUẢ LÀM SẠCH & CHẤM ĐIỂM",
            "Đầu ra Pipeline Data Repair & Quyết định Vận hành",
        )

        sk1, sk2, sk3 = st.columns(3)
        sk1.markdown(
            render_kpi_card(
                "Điểm rủi ro ước lượng",
                f"{est_score:.4f}",
                f"Phân mức: {RISK_LEVEL_SHORT.get(sb_risk.lower(), sb_risk.upper())}",
                "#B91C1C" if est_score >= 0.5 else ("#B45309" if est_score >= 0.2 else "#065F46"),
            ),
            unsafe_allow_html=True,
        )
        sk2.markdown(
            render_kpi_card("Số trường khuyết phát hiện", f"{sb_miss}", "Tự động điền khuyết trung vị theo nhóm", "#0F766E"),
            unsafe_allow_html=True,
        )
        sk3.markdown(
            render_kpi_card("Quy tắc Repair kích hoạt", f"{len(sb_flags)}", "Động cơ làm sạch 5 bước M1–M5", "#1E3A8A"),
            unsafe_allow_html=True,
        )

        st.markdown(
            f'<div class="badge-panel">'
            f"<strong>Mức rủi ro tổng hợp:</strong> {risk_badge_html(sb_risk)} &nbsp; "
            f"<strong>Cờ Repair kích hoạt:</strong> {flags_badges_html(sb_flags)}"
            f"</div>",
            unsafe_allow_html=True,
        )

        st.markdown('<div class="section-kicker">QUYẾT ĐỊNH TẠI 3 NGƯỠNG VẬN HÀNH</div>', unsafe_allow_html=True)
        th_decisions = sb_res.get("threshold_decisions") or []
        if isinstance(th_decisions, list) and len(th_decisions) == 3:
            dc_cols = st.columns(3)
            for col, item in zip(dc_cols, th_decisions):
                thr = float(item.get("threshold", 0.5))
                decision = str(item.get("decision", "ALLOW")).upper()
                flagged = decision != "ALLOW"
                accent = "#B91C1C" if flagged else "#065F46"
                pill_cls = "verdict-flag" if flagged else "verdict-allow"
                verdict = "CẢNH BÁO / CHẶN (FLAG_FRAUD)" if flagged else "CHO QUA (ALLOW)"
                label_txt = str(item.get("label", f"Ngưỡng {thr}"))
                col.markdown(
                    f'<div class="decision-card" style="--accent: {accent};">'
                    f'<div style="font-size:0.78rem; color:#475569; font-weight:700; text-transform:uppercase;">Ngưỡng quyết định τ = {thr:.3f}</div>'
                    f'<div><span class="verdict-pill {pill_cls}">{verdict}</span></div>'
                    f'<div style="font-size:0.8rem; color:#475569;">{html.escape(label_txt)}</div>'
                    f"</div>",
                    unsafe_allow_html=True,
                )
        else:
            default_thresholds = [
                ("Ngưỡng tối ưu chi phí (0,050)", 0.05, "Tối ưu chi phí vận hành (FN=150$, FP=5$)"),
                ("Ngưỡng tối ưu F1 (0,225)", 0.225, "Cân bằng Precision/Recall (Best-F1 = 0,5004)"),
                ("Ngưỡng mặc định (0,500)", 0.50, "Ngưỡng phân loại mặc định (0,50)"),
            ]
            dc1, dc2, dc3 = st.columns(3)
            for col, (title_th, thr, desc_th) in zip((dc1, dc2, dc3), default_thresholds):
                flagged = est_score >= thr
                accent = "#B91C1C" if flagged else "#065F46"
                pill_cls = "verdict-flag" if flagged else "verdict-allow"
                verdict = "CẢNH BÁO / CHẶN (FLAG_FRAUD)" if flagged else "CHO QUA (ALLOW)"
                col.markdown(
                    f'<div class="decision-card" style="--accent: {accent};">'
                    f'<div style="font-size:0.78rem; color:#475569; font-weight:700; text-transform:uppercase;">{html.escape(title_th)}</div>'
                    f'<div><span class="verdict-pill {pill_cls}">{verdict}</span></div>'
                    f'<div style="font-size:0.8rem; color:#475569;">{html.escape(desc_th)}</div>'
                    f"</div>",
                    unsafe_allow_html=True,
                )

        st.markdown("<div style='height:0.75rem;'></div>", unsafe_allow_html=True)
        sb_left, sb_right = st.columns([1.25, 1.0])
        with sb_left.container(border=True):
            st.markdown(
                '<div class="section-kicker">CHI TIẾT BIẾN ĐỔI DỮ LIỆU</div>'
                '<p class="form-group-title" style="margin-bottom:0.4rem;">Bảng Trước vs Sau Data Repair (tô xanh các trường đã sửa)</p>',
                unsafe_allow_html=True,
            )
            df_sb_diff, _ = build_diff_dataframe(sb_res)
            if not df_sb_diff.empty:
                st.dataframe(
                    style_diff_dataframe(df_sb_diff.drop(columns=["_changed"])),
                    width="stretch",
                    hide_index=True,
                    height=330,
                )
        with sb_right.container(border=True):
            st.markdown(
                '<div class="section-kicker">ĐỐI CHIẾU DỮ LIỆU THỰC</div>'
                '<p class="form-group-title" style="margin-bottom:0.4rem;">Top 5 giao dịch tương đồng trên MongoDB Atlas</p>',
                unsafe_allow_html=True,
            )
            sim_tx = sb_res.get("similar_transactions") or []
            if sim_tx:
                df_sim = pd.DataFrame(sim_tx).copy()
                if "risk_level" in df_sim.columns:
                    df_sim["risk_level"] = df_sim["risk_level"].map(
                        lambda x: RISK_LEVEL_SHORT.get(str(x).lower(), str(x))
                    )
                if "review_status" in df_sim.columns:
                    df_sim["review_status"] = df_sim["review_status"].map(
                        lambda x: REVIEW_STATUS_SHORT.get(str(x), str(x))
                    )
                if "DeviceType" in df_sim.columns:
                    df_sim["DeviceType"] = df_sim["DeviceType"].map(
                        lambda x: DEVICE_TYPE_LABELS.get(str(x), str(x))
                    )
                sim_rename = {
                    "TransactionID": "Mã GD",
                    "ProductCD": "Nhóm SP",
                    "TransactionAmt": "Giá trị (USD)",
                    "DeviceType": "Thiết bị",
                    "os_family": "Họ OS",
                    "missing_count": "Số trường thiếu",
                    "fraud_score": "Điểm gian lận",
                    "risk_level": "Mức rủi ro",
                    "review_status": "Trạng thái duyệt",
                }
                st.dataframe(
                    df_sim.rename(columns=sim_rename),
                    width="stretch",
                    hide_index=True,
                    height=330,
                )
            else:
                st.info("Không tìm thấy giao dịch tương đồng trên Atlas cho tổ hợp này.")

    # Section B: Interactive Cost-Threshold Simulator
    st.divider()
    render_section_header(
        "BƯỚC 2 · MÔ PHỎNG NGƯỠNG CHI PHÍ NGHIỆP VỤ",
        "Trình tối ưu Ngưỡng Quyết định (Cost-Threshold Simulator)",
        "Kéo thanh trượt để so sánh Precision, Recall, F1 và tổng chi phí vận hành (bỏ lọt gian lận FN = 150 USD, cảnh báo nhầm FP = 5 USD).",
    )
    try:
        th_rows = fetch_thresholds(API_BASE_URL)
        df_th = pd.DataFrame(th_rows)
        if not df_th.empty and "threshold" in df_th.columns:
            df_th = df_th.sort_values("threshold").reset_index(drop=True)
            th_values = [round(float(x), 3) for x in df_th["threshold"].tolist()]
            with st.container(border=True):
                selected_t = st.select_slider(
                    "Chọn ngưỡng quyết định (Threshold τ)",
                    options=th_values,
                    value=0.05 if 0.05 in th_values else th_values[0],
                    format_func=lambda v: f"{v:.3f}",
                    help="Giao dịch có xác suất dự đoán >= τ sẽ bị gắn cờ cảnh báo gian lận.",
                )

            row_sel = df_th.iloc[(df_th["threshold"] - selected_t).abs().argsort()[:1]].iloc[0]
            row_base = df_th.iloc[(df_th["threshold"] - 0.50).abs().argsort()[:1]].iloc[0]
            cost_sel = float(row_sel["total_cost"])
            cost_base = float(row_base["total_cost"])
            savings_pct = ((cost_base - cost_sel) / cost_base * 100.0) if cost_base > 0 else 0.0

            tc1, tc2, tc3, tc4, tc5 = st.columns(5)
            tc1.markdown(
                render_kpi_card("Precision", f"{float(row_sel['precision']):.4f}", f"Tại ngưỡng τ = {selected_t:.3f}", "#1E3A8A"),
                unsafe_allow_html=True,
            )
            tc2.markdown(
                render_kpi_card("Recall", f"{float(row_sel['recall']):.4f}", "Tỷ lệ bắt đúng gian lận", "#B91C1C"),
                unsafe_allow_html=True,
            )
            tc3.markdown(
                render_kpi_card("F1-Score", f"{float(row_sel['f1']):.4f}", "Best-F1 = 0,5004 @ 0,225", "#065F46"),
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
                    "#065F46" if savings_pct >= 0 else "#B91C1C",
                ),
                unsafe_allow_html=True,
            )

            st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)
            chart_cost, chart_prf = build_threshold_charts(df_th, selected_t)
            ch_l, ch_r = st.columns(2)
            with ch_l.container(border=True):
                st.altair_chart(chart_cost, width="stretch")
            with ch_r.container(border=True):
                st.altair_chart(chart_prf, width="stretch")
        else:
            st.info("Chưa có dữ liệu bảng ngưỡng chi phí từ API.")
    except Exception as exc:
        st.warning(f"Chưa tải được dữ liệu tối ưu ngưỡng (/api/v1/analytics/thresholds): {_format_api_error(exc)}")


# ===========================================================================
# TAB 5: ProductCD & Nhật ký
# ===========================================================================
with tab5:
    render_section_header(
        "PHÂN TÍCH PHÂN KHÚC SẢN PHẨM",
        "Tương quan Mức độ Khuyết dữ liệu & Rủi ro theo ProductCD",
        "Tổng hợp từ 30.000 bản ghi giám sát trên MongoDB Atlas theo từng nhóm sản phẩm thanh toán.",
    )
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
            df_prod["product_label"] = df_prod["ProductCD"].map(
                lambda x: PRODUCT_CD_LABELS.get(str(x), str(x))
            )

            chart_missing = (
                alt.Chart(df_prod)
                .mark_circle(size=240, opacity=0.88)
                .encode(
                    x=alt.X("avg_missing_count:Q", title="Số trường thiếu trung bình (avg_missing_count)"),
                    y=alt.Y("avg_fraud_score:Q", title="Điểm gian lận trung bình (avg_fraud_score)"),
                    size=alt.Size("count:Q", title="Tổng giao dịch", scale=alt.Scale(range=[120, 950])),
                    color=alt.Color("ProductCD:N", title="Nhóm SP"),
                    tooltip=[
                        alt.Tooltip("product_label:N", title="Nhóm sản phẩm"),
                        alt.Tooltip("count:Q", title="Tổng GD", format=","),
                        alt.Tooltip("high_risk_count:Q", title="GD High Risk", format=","),
                        alt.Tooltip("high_risk_rate_pct:Q", title="Tỷ lệ High Risk (%)", format=".2f"),
                        alt.Tooltip("avg_fraud_score:Q", title="Điểm gian lận TB", format=".4f"),
                        alt.Tooltip("avg_missing_count:Q", title="Số trường thiếu TB", format=".2f"),
                    ],
                )
                .properties(height=300, title="Tương quan Mức độ thiếu dữ liệu & Điểm gian lận theo ProductCD")
            )
            a_left, a_right = st.columns([1.15, 1.1])
            with a_left.container(border=True):
                st.altair_chart(chart_missing, width="stretch")
            with a_right.container(border=True):
                prod_table_cols = [
                    c
                    for c in [
                        "product_label",
                        "count",
                        "high_risk_count",
                        "high_risk_rate_pct",
                        "avg_fraud_score",
                        "avg_missing_count",
                    ]
                    if c in df_prod.columns
                ]
                st.dataframe(
                    df_prod[prod_table_cols].rename(columns={
                        "product_label": "Nhóm sản phẩm",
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
        st.warning(f"Chưa tải được thống kê ProductCD: {_format_api_error(exc)}")

    st.divider()
    render_section_header(
        "TRUY VẾT KIỂM TOÁN BẤT BIẾN",
        "Nhật ký Kiểm duyệt Chuyên viên (review_audit_logs)",
        "Mọi thao tác xác nhận gian lận hoặc cảnh báo nhầm từ Tab 3 đều được ghi vết kèm thời điểm và người thực hiện.",
    )
    try:
        logs_payload = fetch_audit_logs(API_BASE_URL, limit=100)
        total_logs = int(logs_payload.get("total", 0))
        log_items = logs_payload.get("items", [])

        h_col1, h_col2 = st.columns([2.5, 1.0])
        h_col1.caption(f"Tổng số lượt kiểm duyệt đã ghi nhận trên MongoDB Atlas: **{total_logs:,}**")

        if log_items:
            df_logs = pd.DataFrame(log_items)
            h_col2.download_button(
                "Tải CSV Nhật ký kiểm toán",
                data=df_logs.to_csv(index=False).encode("utf-8-sig"),
                file_name="review_audit_logs.csv",
                mime="text/csv",
                width="stretch",
            )
            df_logs_display = df_logs.copy()
            for st_col in ("previous_status", "new_status"):
                if st_col in df_logs_display.columns:
                    df_logs_display[st_col] = df_logs_display[st_col].map(
                        lambda x: REVIEW_STATUS_SHORT.get(str(x), str(x))
                    )
            log_rename = {
                "TransactionID": "Mã GD",
                "previous_status": "Trạng thái cũ",
                "new_status": "Trạng thái mới",
                "reviewer": "Người duyệt",
                "note": "Ghi chú",
                "updated_at": "Thời điểm (UTC)",
            }
            with st.container(border=True):
                st.dataframe(df_logs_display.rename(columns=log_rename), width="stretch", hide_index=True)
        else:
            st.info("Chưa có thao tác kiểm duyệt nào trong review_audit_logs.")
    except Exception as exc:
        st.warning(f"Chưa tải được nhật ký kiểm toán: {_format_api_error(exc)}")
