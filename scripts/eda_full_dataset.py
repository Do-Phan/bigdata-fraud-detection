"""Phân tích khám phá toàn tập IEEE-CIS (590.540 dòng) & sinh 3 biểu đồ EDA 300 DPI."""

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
EXPORT_DIR = ROOT / "exports"
FIG_DIR = ROOT / "report" / "figures"
EXPORT_DIR.mkdir(parents=True, exist_ok=True)
FIG_DIR.mkdir(parents=True, exist_ok=True)


def _map_os(val: object) -> str:
    if pd.isna(val):
        return "unknown"
    s = str(val).lower()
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
    s = str(val).lower()
    if "chrome" in s or "chromium" in s:
        return "Chrome"
    if "safari" in s:
        return "Safari"
    if "firefox" in s:
        return "Firefox"
    if "edge" in s:
        return "Edge"
    return "Other"


def main() -> None:
    tx_df = pd.read_csv(DATA_DIR / "train_transaction.csv")
    id_df = pd.read_csv(DATA_DIR / "train_identity.csv")
    df = tx_df.merge(id_df, on="TransactionID", how="left")

    # 1. Từ điển dữ liệu đầy đủ 47 cột
    dict_rows = []
    for col in df.columns:
        if col == "TransactionID":
            continue
        ser = df[col]
        n_miss = int(ser.isna().sum())
        miss_pct = float(n_miss / len(df) * 100.0)
        n_uniq = int(ser.nunique(dropna=True))
        if pd.api.types.is_numeric_dtype(ser):
            dtype_str = "int/float"
            valid = ser.dropna()
            summary_str = f"min={valid.min():.2f}, med={valid.median():.2f}, max={valid.max():.2f}" if len(valid) else "all null"
        else:
            dtype_str = "string"
            top_vals = ser.dropna().astype(str).value_counts().head(2).index.tolist()
            summary_str = f"unique={n_uniq}, top={', '.join(top_vals)}"
        dict_rows.append({
            "column": col,
            "dtype": dtype_str,
            "missing_count": n_miss,
            "missing_pct": round(miss_pct, 2),
            "unique_count": n_uniq,
            "summary": summary_str,
        })
    dict_df = pd.DataFrame(dict_rows)
    dict_df.to_csv(EXPORT_DIR / "eda_data_dictionary.csv", index=False)

    # 2. Thống kê tổng hợp phục vụ Chương 4
    df["hour"] = ((df["TransactionDT"] // 3600) % 24).astype(int)
    df["os_family"] = df["id_30"].map(_map_os)
    df["browser_family"] = df["id_31"].map(_map_browser)
    df["card4_clean"] = df["card4"].fillna("missing")
    df["card6_clean"] = df["card6"].fillna("missing")

    hourly = (
        df.groupby("hour")
        .agg(n_tx=("isFraud", "count"), fraud_rate=("isFraud", "mean"), mean_amt=("TransactionAmt", "mean"))
        .reset_index()
    )
    by_card4 = (
        df.groupby("card4_clean")
        .agg(n_tx=("isFraud", "count"), fraud_rate=("isFraud", "mean"), mean_amt=("TransactionAmt", "mean"))
        .reset_index()
        .sort_values("n_tx", ascending=False)
    )
    by_card6 = (
        df.groupby("card6_clean")
        .agg(n_tx=("isFraud", "count"), fraud_rate=("isFraud", "mean"), mean_amt=("TransactionAmt", "mean"))
        .reset_index()
        .sort_values("n_tx", ascending=False)
    )
    by_os = (
        df.groupby("os_family")
        .agg(n_tx=("isFraud", "count"), fraud_rate=("isFraud", "mean"), mean_amt=("TransactionAmt", "mean"))
        .reset_index()
        .sort_values("n_tx", ascending=False)
    )
    by_browser = (
        df.groupby("browser_family")
        .agg(n_tx=("isFraud", "count"), fraud_rate=("isFraud", "mean"), mean_amt=("TransactionAmt", "mean"))
        .reset_index()
        .sort_values("n_tx", ascending=False)
    )

    hm_cols = ["card2", "addr1", "dist1", "P_emaildomain", "D1", "D15", "DeviceType", "id_30", "id_31"]
    miss_mat = df.groupby("ProductCD")[hm_cols].apply(lambda g: g.isna().mean() * 100.0).round(2)

    summary = {
        "total_rows": int(len(df)),
        "identity_rows": int(len(id_df)),
        "fraud_count": int(df["isFraud"].sum()),
        "fraud_rate_pct": round(float(df["isFraud"].mean() * 100.0), 4),
        "hourly": hourly.to_dict(orient="records"),
        "by_card4": by_card4.to_dict(orient="records"),
        "by_card6": by_card6.to_dict(orient="records"),
        "by_os": by_os.to_dict(orient="records"),
        "by_browser": by_browser.to_dict(orient="records"),
        "missing_matrix": miss_mat.to_dict(orient="index"),
    }
    (EXPORT_DIR / "eda_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    # 3. Sinh 3 biểu đồ EDA chất lượng cao (300 DPI)
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": "#cccccc"})

    # Hình 1: Heatmap tỷ lệ khuyết thiếu theo ProductCD
    fig, ax = plt.subplots(figsize=(9.2, 4.4))
    im = ax.imshow(miss_mat.values, cmap="YlOrRd", aspect="auto", vmin=0, vmax=100)
    ax.set_xticks(np.arange(len(hm_cols)))
    ax.set_xticklabels(hm_cols, rotation=30, ha="right")
    ax.set_yticks(np.arange(len(miss_mat.index)))
    ax.set_yticklabels(miss_mat.index)
    for i in range(miss_mat.shape[0]):
        for j in range(miss_mat.shape[1]):
            v = miss_mat.values[i, j]
            ax.text(j, i, f"{v:.1f}%", ha="center", va="center", color="white" if v > 55 else "#222222", fontsize=8)
    ax.set_title("Tỷ lệ khuyết dữ liệu (%) của 9 trường tiêu biểu theo ProductCD (N = 590.540)")
    cbar = fig.colorbar(im, ax=ax)
    cbar.set_label("Tỷ lệ khuyết (%)")
    plt.tight_layout()
    plt.savefig(FIG_DIR / "fig_eda_missing_heatmap.png", dpi=300)
    plt.close(fig)

    # Hình 2: Lưu lượng giao dịch và tỷ lệ gian lận theo 24 giờ trong ngày
    fig, ax1 = plt.subplots(figsize=(8.6, 4.2))
    ax1.bar(hourly["hour"], hourly["n_tx"] / 1000.0, color="#8ecae6", alpha=0.85, label="Số giao dịch (nghìn)")
    ax1.set_xlabel("Giờ trong ngày (suy từ TransactionDT mod 86400)")
    ax1.set_ylabel("Số lượng giao dịch (nghìn)", color="#1d3557")
    ax1.set_xticks(range(0, 24, 2))
    ax2 = ax1.twinx()
    ax2.plot(hourly["hour"], hourly["fraud_rate"] * 100.0, color="#d62828", marker="o", linewidth=2.0, label="Tỷ lệ gian lận (%)")
    ax2.set_ylabel("Tỷ lệ gian lận (%)", color="#d62828")
    ax1.set_title("Phân bố lưu lượng giao dịch và tỷ lệ gian lận theo khung giờ (N = 590.540)")
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left", frameon=True)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "fig_eda_hourly_fraud.png", dpi=300)
    plt.close(fig)

    # Hình 3: Tỷ lệ gian lận theo card4 và os_family
    fig, (axL, axR) = plt.subplots(1, 2, figsize=(9.4, 4.1))
    c4_plot = by_card4.sort_values("fraud_rate", ascending=True)
    axL.barh(c4_plot["card4_clean"], c4_plot["fraud_rate"] * 100.0, color="#2b5c8f")
    axL.set_title("Tỷ lệ gian lận theo hãng thẻ (card4)")
    axL.set_xlabel("Tỷ lệ gian lận (%)")
    for idx, v in enumerate(c4_plot["fraud_rate"] * 100.0):
        axL.text(v + 0.12, idx, f"{v:.2f}%", va="center", fontsize=8.5)
    axL.set_xlim(0, max(c4_plot["fraud_rate"] * 100.0) * 1.22)

    os_plot = by_os.sort_values("fraud_rate", ascending=True)
    axR.barh(os_plot["os_family"], os_plot["fraud_rate"] * 100.0, color="#2a9d8f")
    axR.set_title("Tỷ lệ gian lận theo hệ điều hành (os_family)")
    axR.set_xlabel("Tỷ lệ gian lận (%)")
    for idx, v in enumerate(os_plot["fraud_rate"] * 100.0):
        axR.text(v + 0.18, idx, f"{v:.2f}%", va="center", fontsize=8.5)
    axR.set_xlim(0, max(os_plot["fraud_rate"] * 100.0) * 1.22)

    plt.tight_layout()
    plt.savefig(FIG_DIR / "fig_eda_card_device_fraud.png", dpi=300)
    plt.close(fig)

    print("EDA completed. Dictionary rows:", len(dict_df))


if __name__ == "__main__":
    main()
