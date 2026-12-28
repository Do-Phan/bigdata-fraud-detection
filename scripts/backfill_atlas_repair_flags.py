"""Backfill repair_flags, tạo chỉ mục còn thiếu & khởi tạo 3 bản ghi audit mẫu trên MongoDB Atlas.

Chạy an toàn, không in MONGODB_URI hay mật khẩu.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from pymongo import ASCENDING, DESCENDING, MongoClient, UpdateOne

ROOT = Path(__file__).resolve().parents[1]
REF_PATH = ROOT / "prototype" / "api" / "repair_reference.json"


def compute_repair_flags(
    rep_doc: dict[str, Any],
    raw_doc: dict[str, Any] | None,
    p999_caps: dict[str, float],
    global_p999: float,
) -> list[str]:
    flags: list[str] = []
    prod = str(rep_doc.get("ProductCD") or "missing")
    cap = float(p999_caps.get(prod, global_p999))

    raw_amt = raw_doc.get("TransactionAmt") if raw_doc else rep_doc.get("TransactionAmt")
    if raw_amt is None or float(raw_amt) <= 0.0:
        flags.append("fix_invalid_amt")
    elif float(raw_amt) > cap:
        flags.append("clip_amt")

    os_family = rep_doc.get("os_family") or "unknown"
    browser_family = rep_doc.get("browser_family") or "unknown"
    raw_id = (raw_doc or {}).get("identity") or {}
    if os_family != "unknown" or raw_id.get("id_30") is not None:
        flags.append("norm_os")
    if browser_family != "unknown" or raw_id.get("id_31") is not None:
        flags.append("norm_browser")

    missing_count = int(rep_doc.get("missing_count") or 0)
    if missing_count > 0:
        flags.append("group_impute")

    return flags


def main() -> None:
    load_dotenv(ROOT / ".env")
    uri = os.getenv("MONGODB_URI")
    db_name = os.getenv("MONGODB_DB", "bigdata_fraud")
    if not uri:
        raise RuntimeError("Thiếu MONGODB_URI trong môi trường hoặc .env")
    if not REF_PATH.exists():
        raise FileNotFoundError(f"Chưa tìm thấy {REF_PATH}. Hãy chạy scripts/export_api_references.py trước.")

    ref = json.loads(REF_PATH.read_text(encoding="utf-8"))
    p999_caps = ref["p999_caps_by_product"]
    global_p999 = float(ref["global_p999"])

    client = MongoClient(uri, serverSelectionTimeoutMS=20000)
    client.admin.command("ping")
    db = client[db_name]
    raw_col = db["raw_transactions"]
    rep_col = db["repaired_transactions"]
    audit_col = db["review_audit_logs"]

    # 1. Backfill repair_flags cho toàn bộ 30.000 bản ghi repaired_transactions
    rep_docs = list(
        rep_col.find(
            {},
            {
                "_id": 1,
                "TransactionID": 1,
                "ProductCD": 1,
                "TransactionAmt": 1,
                "os_family": 1,
                "browser_family": 1,
                "missing_count": 1,
            },
        )
    )
    print(f"Loaded {len(rep_docs):,} docs from repaired_transactions for backfill.")

    flag_counter: Counter[str] = Counter()
    batch_size = 2000
    total_modified = 0
    for start in range(0, len(rep_docs), batch_size):
        chunk = rep_docs[start : start + batch_size]
        tx_ids = [d["TransactionID"] for d in chunk]
        raw_map = {
            r["TransactionID"]: r
            for r in raw_col.find(
                {"TransactionID": {"$in": tx_ids}},
                {"_id": 0, "TransactionID": 1, "TransactionAmt": 1, "identity.id_30": 1, "identity.id_31": 1},
            )
        }
        ops: list[UpdateOne] = []
        for doc in chunk:
            flags = compute_repair_flags(doc, raw_map.get(doc["TransactionID"]), p999_caps, global_p999)
            for fl in flags:
                flag_counter[fl] += 1
            ops.append(UpdateOne({"_id": doc["_id"]}, {"$set": {"repair_flags": flags}}))
        res = rep_col.bulk_write(ops, ordered=False)
        total_modified += res.modified_count
        done = min(start + batch_size, len(rep_docs))
        print(f"Backfilled {done:,}/{len(rep_docs):,} (batch matched={res.matched_count}, modified={res.modified_count})")

    null_flags_after = rep_col.count_documents({"repair_flags": None})
    non_array_after = rep_col.count_documents({"repair_flags": {"$not": {"$type": "array"}}})
    print(f"After backfill -> repair_flags=null: {null_flags_after}, non-array: {non_array_after}, total_modified: {total_modified:,}")
    print("Flag distribution:", dict(flag_counter))

    # 2. Tạo các chỉ mục phục vụ API Prototype
    rep_col.create_index([("risk_level", ASCENDING)])
    rep_col.create_index([("review_status", ASCENDING)])
    rep_col.create_index([("ProductCD", ASCENDING)])
    rep_col.create_index([("missing_count", ASCENDING)])
    audit_col.create_index([("updated_at", DESCENDING)])
    audit_col.create_index([("TransactionID", ASCENDING)])
    print("Created missing indexes on repaired_transactions and review_audit_logs.")

    # 3. Khởi tạo 3 bản ghi review_audit_logs mẫu nếu collection đang trống (giữ 3128430 ở trạng thái pending)
    if audit_col.count_documents({}) == 0:
        now = datetime.now(timezone.utc)
        seed_specs = [
            (
                3341491,
                "confirmed_fraud",
                "Xác nhận gian lận: điểm rủi ro 0.987, giao dịch ProductCD=H qua mobile Android có hành vi bất thường.",
                now - timedelta(hours=3),
            ),
            (
                3572525,
                "false_positive",
                "Báo động giả (FP đối chiếu Chương 4): chủ thẻ xác nhận giao dịch 150 USD hợp lệ trên thiết bị iOS.",
                now - timedelta(hours=2),
            ),
            (
                3406492,
                "needs_review",
                "Cần đối soát bổ sung lịch sử thanh toán thẻ Mastercard trước khi quyết định khóa tài khoản.",
                now - timedelta(hours=1),
            ),
        ]
        seeded = 0
        for tx_id, status, note, ts in seed_specs:
            existing = rep_col.find_one({"TransactionID": tx_id})
            if not existing:
                continue
            prev_status = existing.get("review_status", "pending")
            ts_iso = ts.isoformat()
            rep_col.update_one(
                {"TransactionID": tx_id},
                {
                    "$set": {
                        "review_status": status,
                        "reviewer": "demo_analyst",
                        "reviewed_at": ts_iso,
                        "reviewer_note": note,
                    }
                },
            )
            audit_col.insert_one(
                {
                    "TransactionID": tx_id,
                    "previous_status": prev_status,
                    "new_status": status,
                    "reviewer": "demo_analyst",
                    "note": note,
                    "updated_at": ts_iso,
                }
            )
            seeded += 1
        print(f"Seeded {seeded} initial demo audit entries in review_audit_logs (3128430 kept pending).")
    else:
        print(f"review_audit_logs already has {audit_col.count_documents({})} entries; skipping seed.")

    # 4. In thống kê collStats & dbStats cập nhật (phục vụ báo cáo Chương 3/4)
    summary: dict[str, Any] = {"collections": {}}
    for cname in ("raw_transactions", "repaired_transactions", "review_audit_logs"):
        st = db.command("collStats", cname)
        summary["collections"][cname] = {
            "count": st.get("count"),
            "size_MB": round(st.get("size", 0) / (1024 * 1024), 2),
            "storageSize_MB": round(st.get("storageSize", 0) / (1024 * 1024), 2),
            "totalIndexSize_MB": round(st.get("totalIndexSize", 0) / (1024 * 1024), 2),
            "indexes": sorted(list(db[cname].index_information().keys())),
        }
    db_st = db.command("dbStats")
    summary["dbStats_MB"] = {
        "dataSize_MB": round(db_st.get("dataSize", 0) / (1024 * 1024), 2),
        "storageSize_MB": round(db_st.get("storageSize", 0) / (1024 * 1024), 2),
        "indexSize_MB": round(db_st.get("indexSize", 0) / (1024 * 1024), 2),
        "totalDisk_MB": round((db_st.get("storageSize", 0) + db_st.get("indexSize", 0)) / (1024 * 1024), 2),
    }
    tx_3128430 = rep_col.find_one(
        {"TransactionID": 3128430},
        {"_id": 0, "TransactionID": 1, "review_status": 1, "repair_flags": 1, "fraud_score": 1},
    )
    summary["default_tx_3128430"] = tx_3128430
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
