"""FastAPI backend cho Prototype tra cứu giao dịch gian lận & xử lý ngoại lệ."""

from __future__ import annotations

from datetime import datetime, timezone
import hmac
import os
from pathlib import Path
from typing import Any, Literal, Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from pymongo import MongoClient
from pymongo.errors import PyMongoError

try:
    from .repair_engine import (
        build_compare_response,
        load_threshold_data,
        run_sandbox_repair_and_score,
    )
except ImportError:
    from repair_engine import (  # type: ignore[no-redef]
        build_compare_response,
        load_threshold_data,
        run_sandbox_repair_and_score,
    )

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
load_dotenv()

ReviewStatus = Literal["confirmed_fraud", "false_positive", "needs_review"]
ReviewStatusFilter = Literal["ALL", "pending", "confirmed_fraud", "false_positive", "needs_review"]
ProductFilter = Literal["ALL", "W", "H", "C", "S", "R", "missing"]
SortField = Literal["fraud_score", "TransactionAmt", "missing_count", "TransactionDT"]
SortDir = Literal["desc", "asc"]


class ReviewRequest(BaseModel):
    """Payload cập nhật trạng thái kiểm duyệt từ chuyên viên."""

    new_status: ReviewStatus
    reviewer: str = Field(default="analyst_01", min_length=1, max_length=64)
    note: str = Field(default="", max_length=500)

    @field_validator("reviewer", "note", mode="before")
    @classmethod
    def _strip_text(cls, v: Any) -> Any:
        return v.strip() if isinstance(v, str) else v


class SandboxTransactionRequest(BaseModel):
    """Payload giao dịch thô cho mô phỏng Live Data Repair & Scoring."""

    ProductCD: Optional[str] = Field(default="W", max_length=16)
    TransactionAmt: Optional[float] = Field(default=125.0)
    card1: Optional[float] = None
    card2: Optional[float] = None
    card3: Optional[float] = None
    card4: Optional[str] = Field(default="visa", max_length=32)
    card5: Optional[float] = None
    card6: Optional[str] = Field(default="debit", max_length=32)
    addr1: Optional[float] = None
    dist1: Optional[float] = None
    P_emaildomain: Optional[str] = Field(default="gmail.com", max_length=128)
    C1: Optional[float] = None
    C2: Optional[float] = None
    C13: Optional[float] = None
    C14: Optional[float] = None
    D1: Optional[float] = None
    D10: Optional[float] = None
    D15: Optional[float] = None
    DeviceType: Optional[str] = Field(default="desktop", max_length=32)
    id_30: Optional[str] = Field(default=None, max_length=64)
    id_31: Optional[str] = Field(default=None, max_length=64)


_mongo_client: Optional[MongoClient] = None


def get_db() -> Any:
    """Trả về đối tượng database MongoDB (có thể override khi unit test)."""
    global _mongo_client
    uri = os.getenv("MONGODB_URI")
    if not uri:
        raise HTTPException(
            status_code=503,
            detail="MONGODB_URI chưa được cấu hình trong biến môi trường hoặc tệp .env",
        )
    if _mongo_client is None:
        _mongo_client = MongoClient(uri, serverSelectionTimeoutMS=5000)
    db_name = os.getenv("MONGODB_DB", "bigdata_fraud")
    return _mongo_client[db_name]


def get_optional_db() -> Any:
    """Trả về database nếu khả dụng (tôn trọng dependency_overrides khi test)."""
    override = app.dependency_overrides.get(get_db)
    if override is not None:
        return override()
    try:
        return get_db()
    except HTTPException:
        return None


def _parse_cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "*").strip()
    if not raw or raw == "*":
        return ["*"]
    return [item.strip() for item in raw.split(",") if item.strip()]


app = FastAPI(
    title="Big Data Fraud Detection & Data Repair API",
    version="2.0.0",
)

cors_origins = _parse_cors_origins()
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=(cors_origins != ["*"]),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(PyMongoError)
async def pymongo_exception_handler(_request: Request, _exc: PyMongoError) -> JSONResponse:
    """Chuyển lỗi MongoDB thành HTTP 503 sạch, không rò rỉ stack trace hay URI."""
    return JSONResponse(
        status_code=503,
        content={"detail": "Lỗi kết nối hoặc truy vấn cơ sở dữ liệu MongoDB Atlas."},
    )


def _strip_object_id(doc: dict[str, Any]) -> dict[str, Any]:
    out = dict(doc)
    out.pop("_id", None)
    return out


def _verify_review_api_key(x_api_key: Optional[str]) -> None:
    expected = os.getenv("REVIEW_API_KEY", "").strip()
    if not expected:
        return
    if not x_api_key or not hmac.compare_digest(x_api_key, expected):
        raise HTTPException(
            status_code=401,
            detail="Thiếu hoặc sai X-API-Key để thực hiện thao tác kiểm duyệt.",
        )


@app.get("/health")
def health(db: Any = Depends(get_db)) -> dict[str, Any]:
    """Kiểm tra kết nối API và MongoDB Atlas."""
    db.client.admin.command("ping")
    return {"status": "ok", "database": db.name}


@app.get("/api/v1/stats/overview")
def get_overview_stats(db: Any = Depends(get_db)) -> dict[str, Any]:
    """Thống kê tổng quan trong một lần gom nhóm ($group) phục vụ dashboard."""
    pipeline = [
        {
            "$group": {
                "_id": None,
                "total_transactions": {"$sum": 1},
                "repaired_transactions": {
                    "$sum": {"$cond": [{"$gt": ["$missing_count", 0]}, 1, 0]}
                },
                "high_risk_count": {
                    "$sum": {"$cond": [{"$eq": ["$risk_level", "high"]}, 1, 0]}
                },
                "medium_risk_count": {
                    "$sum": {"$cond": [{"$eq": ["$risk_level", "medium"]}, 1, 0]}
                },
                "low_risk_count": {
                    "$sum": {"$cond": [{"$eq": ["$risk_level", "low"]}, 1, 0]}
                },
                "reviewed_count": {
                    "$sum": {"$cond": [{"$ne": ["$review_status", "pending"]}, 1, 0]}
                },
                "avg_fraud_score": {"$avg": "$fraud_score"},
            }
        }
    ]
    rows = list(db["repaired_transactions"].aggregate(pipeline))
    if not rows:
        return {
            "total_transactions": 0,
            "repaired_transactions": 0,
            "high_risk_count": 0,
            "medium_risk_count": 0,
            "low_risk_count": 0,
            "reviewed_count": 0,
            "avg_fraud_score": 0.0,
        }
    r = rows[0]
    return {
        "total_transactions": int(r.get("total_transactions", 0)),
        "repaired_transactions": int(r.get("repaired_transactions", 0)),
        "high_risk_count": int(r.get("high_risk_count", 0)),
        "medium_risk_count": int(r.get("medium_risk_count", 0)),
        "low_risk_count": int(r.get("low_risk_count", 0)),
        "reviewed_count": int(r.get("reviewed_count", 0)),
        "avg_fraud_score": round(float(r.get("avg_fraud_score") or 0.0), 4),
    }


@app.get("/api/v1/stats/by-product")
def get_stats_by_product(db: Any = Depends(get_db)) -> dict[str, Any]:
    """Tổng hợp số giao dịch, rủi ro cao và điểm trung bình theo ProductCD."""
    pipeline = [
        {
            "$group": {
                "_id": "$ProductCD",
                "count": {"$sum": 1},
                "high_risk_count": {
                    "$sum": {"$cond": [{"$eq": ["$risk_level", "high"]}, 1, 0]}
                },
                "avg_fraud_score": {"$avg": "$fraud_score"},
                "avg_missing_count": {"$avg": "$missing_count"},
            }
        },
        {"$sort": {"count": -1}},
    ]
    rows = list(db["repaired_transactions"].aggregate(pipeline))
    items = []
    for r in rows:
        cnt = int(r["count"])
        high_cnt = int(r["high_risk_count"])
        items.append(
            {
                "ProductCD": r["_id"] or "missing",
                "count": cnt,
                "high_risk_count": high_cnt,
                "high_risk_rate": round(high_cnt / cnt, 4) if cnt > 0 else 0.0,
                "avg_fraud_score": round(float(r.get("avg_fraud_score") or 0.0), 4),
                "avg_missing_count": round(float(r.get("avg_missing_count") or 0.0), 2),
            }
        )
    return {"items": items}


@app.get("/api/v1/transactions")
def list_transactions(
    min_risk: float = Query(default=0.0, ge=0.0, le=1.0),
    product_cd: Optional[ProductFilter] = Query(default=None),
    review_status: Optional[ReviewStatusFilter] = Query(default=None),
    repaired_only: bool = Query(default=False),
    tx_id: Optional[int] = Query(default=None, ge=1),
    sort_by: SortField = Query(default="fraud_score"),
    sort_dir: SortDir = Query(default="desc"),
    limit: int = Query(default=25, ge=1, le=200),
    skip: int = Query(default=0, ge=0, le=30000),
    db: Any = Depends(get_db),
) -> dict[str, Any]:
    """Tra cứu danh sách giao dịch kèm bộ lọc rủi ro, tìm theo mã, sắp xếp & phân trang."""
    if tx_id is not None:
        query: dict[str, Any] = {"TransactionID": tx_id}
    else:
        query = {"fraud_score": {"$gte": min_risk}}
        if product_cd and product_cd != "ALL":
            query["ProductCD"] = product_cd
        if review_status and review_status != "ALL":
            query["review_status"] = review_status
        if repaired_only:
            query["missing_count"] = {"$gt": 0}

    direction = -1 if sort_dir == "desc" else 1
    col = db["repaired_transactions"]
    total = col.count_documents(query)
    cursor = col.find(query).sort([(sort_by, direction), ("TransactionID", 1)]).skip(skip).limit(limit)
    items = [_strip_object_id(doc) for doc in cursor]
    return {"total": total, "skip": skip, "limit": limit, "items": items}


@app.get("/api/v1/transactions/{transaction_id}")
def get_transaction_detail(transaction_id: int, db: Any = Depends(get_db)) -> dict[str, Any]:
    """Xem chi tiết một giao dịch theo TransactionID."""
    doc = db["repaired_transactions"].find_one({"TransactionID": transaction_id})
    if not doc:
        raise HTTPException(
            status_code=404, detail=f"Không tìm thấy TransactionID={transaction_id}"
        )
    return _strip_object_id(doc)


@app.get("/api/v1/transactions/{transaction_id}/compare")
def compare_transaction_repair(transaction_id: int, db: Any = Depends(get_db)) -> dict[str, Any]:
    """Đối chiếu trực tiếp giao dịch trước Repair (raw_transactions) và sau Repair."""
    rep_doc = db["repaired_transactions"].find_one({"TransactionID": transaction_id})
    if not rep_doc:
        raise HTTPException(
            status_code=404, detail=f"Không tìm thấy TransactionID={transaction_id}"
        )
    raw_doc = db["raw_transactions"].find_one({"TransactionID": transaction_id})
    return build_compare_response(raw_doc, rep_doc)


@app.patch("/api/v1/transactions/{transaction_id}/review")
def review_transaction(
    transaction_id: int,
    payload: ReviewRequest,
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    db: Any = Depends(get_db),
) -> dict[str, Any]:
    """Cập nhật trạng thái kiểm duyệt và ghi nhật ký bất biến vào review_audit_logs."""
    _verify_review_api_key(x_api_key)

    rep_col = db["repaired_transactions"]
    existing = rep_col.find_one({"TransactionID": transaction_id})
    if not existing:
        raise HTTPException(
            status_code=404, detail=f"Không tìm thấy TransactionID={transaction_id}"
        )

    now_iso = datetime.now(timezone.utc).isoformat()
    prev_status = existing.get("review_status", "pending")

    rep_col.update_one(
        {"TransactionID": transaction_id},
        {
            "$set": {
                "review_status": payload.new_status,
                "reviewer": payload.reviewer,
                "reviewed_at": now_iso,
                "reviewer_note": payload.note,
            }
        },
    )
    audit_entry = {
        "TransactionID": transaction_id,
        "previous_status": prev_status,
        "new_status": payload.new_status,
        "reviewer": payload.reviewer,
        "note": payload.note,
        "updated_at": now_iso,
    }
    db["review_audit_logs"].insert_one(audit_entry)

    return {
        "TransactionID": transaction_id,
        "previous_status": prev_status,
        "new_status": payload.new_status,
        "reviewer": payload.reviewer,
        "note": payload.note,
        "updated_at": now_iso,
    }


@app.get("/api/v1/audit-logs")
def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    skip: int = Query(default=0, ge=0, le=30000),
    tx_id: Optional[int] = Query(default=None, ge=1),
    db: Any = Depends(get_db),
) -> dict[str, Any]:
    """Trả về nhật ký các thao tác kiểm duyệt mới nhất."""
    col = db["review_audit_logs"]
    query: dict[str, Any] = {"TransactionID": tx_id} if tx_id is not None else {}
    total = col.count_documents(query)
    cursor = col.find(query).sort([("updated_at", -1), ("TransactionID", 1)]).skip(skip).limit(limit)
    items = [_strip_object_id(doc) for doc in cursor]
    return {"total": total, "skip": skip, "limit": limit, "items": items}


@app.get("/api/v1/analytics/thresholds")
def get_threshold_analytics() -> dict[str, Any]:
    """Trả về đường cong Precision/Recall/F1 và chi phí vận hành theo ngưỡng quyết định."""
    return load_threshold_data()


@app.post("/api/v1/sandbox/repair-and-score")
def sandbox_repair_and_score(
    payload: SandboxTransactionRequest,
    db: Any = Depends(get_optional_db),
) -> dict[str, Any]:
    """Mô phỏng trực tiếp Data Repair 5 bước và chấm điểm rủi ro + gợi ý giao dịch tương đồng."""
    result = run_sandbox_repair_and_score(payload.model_dump())

    similar: list[dict[str, Any]] = []
    if db is not None:
        try:
            prod = result["repaired_output"]["ProductCD"]
            target_score = float(result["estimated_risk_score"])
            rep_amt = float(result["repaired_output"]["TransactionAmt"])
            col = db["repaired_transactions"]

            def _fetch_window(base_q: dict[str, Any]) -> list[dict[str, Any]]:
                below = list(
                    col.find({**base_q, "fraud_score": {"$lte": target_score}})
                    .sort([("fraud_score", -1), ("TransactionID", 1)])
                    .limit(10)
                )
                above = list(
                    col.find({**base_q, "fraud_score": {"$gte": target_score}})
                    .sort([("fraud_score", 1), ("TransactionID", 1)])
                    .limit(10)
                )
                seen: set[Any] = set()
                merged: list[dict[str, Any]] = []
                for doc in below + above:
                    tid = doc.get("TransactionID")
                    if tid not in seen:
                        seen.add(tid)
                        merged.append(doc)
                return merged

            base_query: dict[str, Any] = {"ProductCD": prod} if prod != "missing" else {}
            candidates = _fetch_window(base_query)
            if len(candidates) < 5 and base_query:
                extra = _fetch_window({})
                seen_ids = {d.get("TransactionID") for d in candidates}
                candidates.extend(d for d in extra if d.get("TransactionID") not in seen_ids)

            candidates.sort(
                key=lambda d: (
                    abs(float(d.get("fraud_score", 0.0)) - target_score),
                    abs(float(d.get("TransactionAmt", 0.0)) - rep_amt),
                )
            )
            similar = [
                {
                    "TransactionID": d.get("TransactionID"),
                    "ProductCD": d.get("ProductCD"),
                    "TransactionAmt": d.get("TransactionAmt"),
                    "DeviceType": d.get("DeviceType"),
                    "os_family": d.get("os_family"),
                    "missing_count": d.get("missing_count"),
                    "fraud_score": d.get("fraud_score"),
                    "risk_level": d.get("risk_level"),
                    "review_status": d.get("review_status"),
                }
                for d in candidates[:5]
            ]
        except PyMongoError:
            similar = []

    result["similar_transactions"] = similar
    return result
