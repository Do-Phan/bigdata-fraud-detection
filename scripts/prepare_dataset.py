"""Tải IEEE-CIS Fraud Detection từ OpenML 46858 (Parquet) và tách thành train_transaction.csv + train_identity.csv."""

import json
from pathlib import Path
import urllib.request

import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
PARQUET_PATH = DATA_DIR / "ieee_cis_openml.parquet"

TX_COLS = [
    "isFraud", "TransactionDT", "TransactionAmt", "ProductCD",
    "card1", "card2", "card3", "card4", "card5", "card6",
    "addr1", "addr2", "dist1", "dist2",
    "P_emaildomain", "R_emaildomain",
    "C1", "C2", "C4", "C6", "C8", "C13", "C14",
    "D1", "D2", "D3", "D4", "D10", "D15",
    "M1", "M2", "M3", "M4", "M6",
]
ID_COLS = [
    "DeviceType", "DeviceInfo",
    "id_12", "id_15", "id_23", "id_30", "id_31", "id_33", "id_34",
    "id_35", "id_36", "id_37", "id_38",
]


def main() -> None:
    meta = json.loads(urllib.request.urlopen("https://www.openml.org/api/v1/json/data/46858").read())
    parquet_url = meta["data_set_description"].get("parquet_url")
    if not parquet_url:
        raise RuntimeError("OpenML 46858 không có parquet_url")

    print("Downloading Parquet from:", parquet_url)
    req = urllib.request.Request(parquet_url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=180) as resp, open(PARQUET_PATH, "wb") as f:
        while chunk := resp.read(1024 * 1024):
            f.write(chunk)
    print(f"Downloaded Parquet: {PARQUET_PATH.stat().st_size / 1e6:.2f} MB")

    table = pq.read_table(PARQUET_PATH, columns=TX_COLS + ID_COLS)
    df = table.to_pandas()
    df.insert(0, "TransactionID", 2987000 + df.index.astype("int64"))
    df["isFraud"] = pd.to_numeric(df["isFraud"], errors="coerce").fillna(0).astype(int)

    tx_df = df[["TransactionID"] + TX_COLS]
    tx_out = DATA_DIR / "train_transaction.csv"
    tx_df.to_csv(tx_out, index=False)

    id_mask = df[ID_COLS].notna().any(axis=1)
    id_df = df.loc[id_mask, ["TransactionID"] + ID_COLS]
    id_out = DATA_DIR / "train_identity.csv"
    id_df.to_csv(id_out, index=False)

    print(f"train_transaction.csv: {tx_df.shape} ({tx_out.stat().st_size / 1e6:.2f} MB)")
    print(f"train_identity.csv   : {id_df.shape} ({id_out.stat().st_size / 1e6:.2f} MB)")
    print(f"Fraud rate           : {tx_df['isFraud'].mean():.4%}")

    PARQUET_PATH.unlink(missing_ok=True)
    print("Cleaned temporary Parquet file.")


if __name__ == "__main__":
    main()
