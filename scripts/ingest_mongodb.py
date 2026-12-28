"""Script ETL nạp train_transaction.csv + train_identity.csv vào MongoDB Atlas."""

import argparse
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
import numpy as np
import pandas as pd
from pymongo import ASCENDING, MongoClient

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"

CARD_COLS = ["card1", "card2", "card3", "card4", "card5", "card6"]
BILLING_COLS = ["addr1", "addr2", "dist1", "dist2"]
EMAIL_COLS = ["P_emaildomain", "R_emaildomain"]
COUNT_COLS = ["C1", "C2", "C4", "C6", "C8", "C13", "C14"]
DELTA_COLS = ["D1", "D2", "D3", "D4", "D10", "D15"]
MATCH_COLS = ["M1", "M2", "M3", "M4", "M6"]
ID_COLS = [
    "DeviceType", "DeviceInfo",
    "id_12", "id_15", "id_23", "id_30", "id_31", "id_33", "id_34",
    "id_35", "id_36", "id_37", "id_38",
]


def _clean_val(v: Any) -> Any:
    if pd.isna(v):
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return float(v)
    return v


def _subdoc(row: dict[str, Any], cols: list[str]) -> dict[str, Any] | None:
    d = {k: _clean_val(row[k]) for k in cols if pd.notna(row[k])}
    return d if d else None


def row_to_document(row: dict[str, Any]) -> dict[str, Any]:
    doc: dict[str, Any] = {
        "TransactionID": int(row["TransactionID"]),
        "isFraud": int(row["isFraud"]),
        "TransactionDT": int(row["TransactionDT"]),
        "TransactionAmt": float(row["TransactionAmt"]),
        "ProductCD": _clean_val(row["ProductCD"]),
    }
    for name, cols in [
        ("card", CARD_COLS),
        ("billing", BILLING_COLS),
        ("email", EMAIL_COLS),
        ("counts", COUNT_COLS),
        ("deltas", DELTA_COLS),
        ("matches", MATCH_COLS),
        ("identity", ID_COLS),
    ]:
        sub = _subdoc(row, cols)
        if sub is not None:
            doc[name] = sub
    return doc


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="Giới hạn số dòng (0 = toàn bộ)")
    parser.add_argument("--drop", action="store_true", help="Xóa collection raw_transactions cũ trước khi nạp lại")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    uri = os.getenv("MONGODB_URI")
    db_name = os.getenv("MONGODB_DB", "bigdata_fraud")
    if not uri:
        raise RuntimeError("Thiếu MONGODB_URI trong .env")

    tx_df = pd.read_csv(DATA_DIR / "train_transaction.csv")
    id_df = pd.read_csv(DATA_DIR / "train_identity.csv")
    if args.limit > 0:
        tx_df = tx_df.iloc[: args.limit]
    merged = tx_df.merge(id_df, on="TransactionID", how="left")

    client = MongoClient(uri)
    db = client[db_name]
    col = db["raw_transactions"]
    if args.drop:
        col.drop()
    elif col.estimated_document_count() > 0:
        raise RuntimeError(
            "Collection raw_transactions đã có dữ liệu. Truyền --drop nếu muốn xóa và nạp lại từ đầu."
        )

    batch_size = 5000
    records = merged.to_dict(orient="records")
    total = len(records)
    for start in range(0, total, batch_size):
        batch = [row_to_document(r) for r in records[start : start + batch_size]]
        col.insert_many(batch, ordered=False)
        done = min(start + batch_size, total)
        if done == total or (start // batch_size) % 20 == 0:
            print(f"Inserted {done}/{total}")

    col.create_index([("TransactionID", ASCENDING)], unique=True)
    col.create_index([("isFraud", ASCENDING)])
    col.create_index([("ProductCD", ASCENDING)])
    col.create_index([("TransactionDT", ASCENDING)])

    stats = db.command("collStats", "raw_transactions")
    size_mb = stats["size"] / 1e6
    storage_mb = stats["storageSize"] / 1e6
    idx_mb = stats.get("totalIndexSize", 0) / 1e6
    print(
        f"COUNT={stats['count']} | UNCOMPRESSED={size_mb:.2f} MB | "
        f"STORAGE={storage_mb:.2f} MB | INDEX={idx_mb:.2f} MB | TOTAL_DISK={storage_mb + idx_mb:.2f} MB"
    )


if __name__ == "__main__":
    main()
