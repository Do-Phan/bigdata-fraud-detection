"""Unit tests cho FastAPI Prototype v2.0 sử dụng fake in-memory MongoDB."""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Any

from fastapi.testclient import TestClient
from pymongo.errors import PyMongoError
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from api.main import app, get_db  # noqa: E402


class FakeCursor:
    def __init__(self, docs: list[dict[str, Any]]):
        self._docs = docs

    def sort(self, key: str, direction: int) -> "FakeCursor":
        self._docs.sort(key=lambda d: (d.get(key) is not None, d.get(key)), reverse=(direction < 0))
        return self

    def skip(self, n: int) -> "FakeCursor":
        self._docs = self._docs[n:]
        return self

    def limit(self, n: int) -> "FakeCursor":
        self._docs = self._docs[:n]
        return self

    def __iter__(self):
        return iter(self._docs)


class FakeCollection:
    def __init__(self, docs: list[dict[str, Any]] | None = None):
        self.docs = docs if docs is not None else []

    @staticmethod
    def _matches(doc: dict[str, Any], query: dict[str, Any]) -> bool:
        for k, v in query.items():
            val = doc.get(k)
            if isinstance(v, dict):
                if "$gte" in v and not (val is not None and val >= v["$gte"]):
                    return False
                if "$gt" in v and not (val is not None and val > v["$gt"]):
                    return False
                if "$ne" in v and val == v["$ne"]:
                    return False
            elif val != v:
                return False
        return True

    def count_documents(self, query: dict[str, Any]) -> int:
        return sum(1 for d in self.docs if self._matches(d, query))

    def find(self, query: dict[str, Any]) -> FakeCursor:
        return FakeCursor([dict(d) for d in self.docs if self._matches(d, query)])

    def find_one(self, query: dict[str, Any]) -> dict[str, Any] | None:
        for d in self.docs:
            if self._matches(d, query):
                return dict(d)
        return None

    def update_one(self, query: dict[str, Any], update: dict[str, Any]) -> None:
        for d in self.docs:
            if self._matches(d, query):
                d.update(update.get("$set", {}))
                return

    def insert_one(self, doc: dict[str, Any]) -> None:
        self.docs.append(dict(doc))

    def aggregate(self, pipeline: list[dict[str, Any]]) -> list[dict[str, Any]]:
        group_stage = next((st["$group"] for st in pipeline if "$group" in st), None)
        if not group_stage:
            return []

        if group_stage.get("_id") is None:
            if not self.docs:
                return []
            return [
                {
                    "_id": None,
                    "total_transactions": len(self.docs),
                    "repaired_transactions": sum(1 for x in self.docs if (x.get("missing_count") or 0) > 0),
                    "high_risk_count": sum(1 for x in self.docs if x.get("risk_level") == "high"),
                    "medium_risk_count": sum(1 for x in self.docs if x.get("risk_level") == "medium"),
                    "low_risk_count": sum(1 for x in self.docs if x.get("risk_level") == "low"),
                    "reviewed_count": sum(1 for x in self.docs if x.get("review_status") != "pending"),
                    "avg_fraud_score": sum(float(x.get("fraud_score", 0.0)) for x in self.docs) / len(self.docs),
                }
            ]

        groups: dict[str, list[dict[str, Any]]] = {}
        for d in self.docs:
            groups.setdefault(d.get("ProductCD", "missing"), []).append(d)
        out = []
        for k, items in groups.items():
            out.append(
                {
                    "_id": k,
                    "count": len(items),
                    "high_risk_count": sum(1 for x in items if x.get("risk_level") == "high"),
                    "avg_fraud_score": sum(float(x.get("fraud_score", 0.0)) for x in items) / len(items),
                    "avg_missing_count": sum(float(x.get("missing_count", 0.0)) for x in items) / len(items),
                }
            )
        out.sort(key=lambda r: r["count"], reverse=True)
        return out


class FakeAdmin:
    @staticmethod
    def command(cmd: str) -> dict[str, int]:
        return {"ok": 1}


class FakeClient:
    admin = FakeAdmin()


class FakeDB:
    name = "fake_bigdata_fraud"
    client = FakeClient()

    def __init__(self) -> None:
        self.collections = {
            "raw_transactions": FakeCollection(
                [
                    {
                        "_id": "raw1",
                        "TransactionID": 2987000,
                        "isFraud": 1,
                        "TransactionDT": 86400,
                        "TransactionAmt": 68.5,
                        "ProductCD": "W",
                        "card": {"card1": 13926, "card2": None, "card4": "visa", "card6": "credit"},
                        "billing": {"addr1": 315.0, "dist1": None},
                        "email": {"P_emaildomain": "GOOGLEMAIL.COM"},
                        "deltas": {"D1": 14.0, "D10": 13.0, "D15": -5.0},
                        "identity": {
                            "DeviceType": "desktop",
                            "id_30": "  Windows 10  ",
                            "id_31": "chrome 63.0",
                        },
                    },
                    {
                        "_id": "raw2",
                        "TransactionID": 2987001,
                        "isFraud": 0,
                        "TransactionDT": 86500,
                        "TransactionAmt": 50.0,
                        "ProductCD": "H",
                        "card": {"card4": "mastercard", "card6": "debit"},
                    },
                ]
            ),
            "repaired_transactions": FakeCollection(
                [
                    {
                        "_id": "id1",
                        "TransactionID": 2987000,
                        "isFraud": 1,
                        "TransactionDT": 86400,
                        "ProductCD": "W",
                        "TransactionAmt": 68.5,
                        "card4": "visa",
                        "card6": "credit",
                        "DeviceType": "desktop",
                        "os_family": "Windows",
                        "browser_family": "Chrome",
                        "missing_count": 2,
                        "repair_flags": ["norm_os", "norm_browser", "group_impute"],
                        "fraud_score": 0.85,
                        "risk_level": "high",
                        "review_status": "pending",
                    },
                    {
                        "_id": "id2",
                        "TransactionID": 2987001,
                        "isFraud": 0,
                        "TransactionDT": 86500,
                        "ProductCD": "H",
                        "TransactionAmt": 50.0,
                        "card4": "mastercard",
                        "card6": "debit",
                        "DeviceType": "mobile",
                        "os_family": "iOS",
                        "browser_family": "Safari",
                        "missing_count": 0,
                        "repair_flags": ["norm_os", "norm_browser"],
                        "fraud_score": 0.42,
                        "risk_level": "medium",
                        "review_status": "pending",
                    },
                    {
                        "_id": "id3",
                        "TransactionID": 2987002,
                        "isFraud": 0,
                        "TransactionDT": 90000,
                        "ProductCD": "C",
                        "TransactionAmt": 220.0,
                        "card4": "visa",
                        "card6": "credit",
                        "DeviceType": "mobile",
                        "os_family": "Android",
                        "browser_family": "Chrome",
                        "missing_count": 4,
                        "repair_flags": ["norm_os", "norm_browser", "group_impute"],
                        "fraud_score": 0.12,
                        "risk_level": "low",
                        "review_status": "false_positive",
                    },
                ]
            ),
            "review_audit_logs": FakeCollection([]),
        }

    def __getitem__(self, name: str) -> FakeCollection:
        return self.collections[name]


class BrokenDB:
    name = "broken_db"

    class BrokenAdmin:
        @staticmethod
        def command(_cmd: str) -> dict[str, int]:
            raise PyMongoError("Simulated Atlas outage")

    class BrokenClient:
        admin = None

    def __init__(self) -> None:
        self.client = self.BrokenClient()
        self.client.admin = self.BrokenAdmin()

    def __getitem__(self, _name: str) -> Any:
        raise PyMongoError("Simulated Atlas collection error")


@pytest.fixture
def api_env(monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, FakeDB]:
    monkeypatch.delenv("REVIEW_API_KEY", raising=False)
    fake_db = FakeDB()
    app.dependency_overrides[get_db] = lambda: fake_db
    client = TestClient(app, raise_server_exceptions=False)
    try:
        yield client, fake_db
    finally:
        app.dependency_overrides.clear()


def test_health_and_overview(api_env: tuple[TestClient, FakeDB]) -> None:
    client, _ = api_env
    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json() == {"status": "ok", "database": "fake_bigdata_fraud"}

    r_stats = client.get("/api/v1/stats/overview")
    assert r_stats.status_code == 200
    body = r_stats.json()
    assert body["total_transactions"] == 3
    assert body["repaired_transactions"] == 2
    assert body["high_risk_count"] == 1
    assert body["medium_risk_count"] == 1
    assert body["low_risk_count"] == 1
    assert body["reviewed_count"] == 1
    assert body["avg_fraud_score"] == round((0.85 + 0.42 + 0.12) / 3, 4)


def test_stats_by_product(api_env: tuple[TestClient, FakeDB]) -> None:
    client, _ = api_env
    r = client.get("/api/v1/stats/by-product")
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) == 3
    w_item = next(x for x in items if x["ProductCD"] == "W")
    assert w_item["high_risk_count"] == 1
    assert w_item["high_risk_rate"] == 1.0


def test_filter_sort_pagination_and_tx_id(api_env: tuple[TestClient, FakeDB]) -> None:
    client, _ = api_env

    # Lọc min_risk + repaired_only
    r_list = client.get("/api/v1/transactions", params={"min_risk": 0.5, "repaired_only": True})
    assert r_list.status_code == 200
    data = r_list.json()
    assert data["total"] == 1
    assert data["items"][0]["TransactionID"] == 2987000
    assert "_id" not in data["items"][0]

    # Lọc product_cd & review_status
    r_prod = client.get("/api/v1/transactions", params={"product_cd": "C", "review_status": "false_positive"})
    assert r_prod.status_code == 200
    assert r_prod.json()["total"] == 1
    assert r_prod.json()["items"][0]["TransactionID"] == 2987002

    # Sắp xếp theo TransactionAmt desc + phân trang skip=1, limit=1
    r_page = client.get(
        "/api/v1/transactions",
        params={"sort_by": "TransactionAmt", "sort_dir": "desc", "skip": 1, "limit": 1},
    )
    assert r_page.status_code == 200
    p = r_page.json()
    assert p["total"] == 3
    assert p["skip"] == 1
    assert p["limit"] == 1
    assert p["items"][0]["TransactionID"] == 2987000

    # Tìm chính xác theo tx_id
    r_tx = client.get("/api/v1/transactions", params={"tx_id": 2987002, "min_risk": 0.9})
    assert r_tx.status_code == 200
    assert r_tx.json()["total"] == 1
    assert r_tx.json()["items"][0]["TransactionID"] == 2987002


def test_invalid_query_params_rejected(api_env: tuple[TestClient, FakeDB]) -> None:
    client, _ = api_env
    assert client.get("/api/v1/transactions", params={"product_cd": "INVALID"}).status_code == 422
    assert client.get("/api/v1/transactions", params={"sort_by": "hacked"}).status_code == 422
    assert client.get("/api/v1/transactions", params={"skip": 50000}).status_code == 422


def test_get_detail_and_compare(api_env: tuple[TestClient, FakeDB]) -> None:
    client, _ = api_env
    assert client.get("/api/v1/transactions/9999999").status_code == 404
    assert client.get("/api/v1/transactions/9999999/compare").status_code == 404

    r_detail = client.get("/api/v1/transactions/2987000")
    assert r_detail.status_code == 200
    assert r_detail.json()["risk_level"] == "high"

    r_cmp = client.get("/api/v1/transactions/2987000/compare")
    assert r_cmp.status_code == 200
    cmp_data = r_cmp.json()
    assert cmp_data["raw_found"] is True
    assert cmp_data["repair_flags"] == ["norm_os", "norm_browser", "group_impute"]
    assert "P_emaildomain" in cmp_data["changed_fields"]
    assert "id_30 -> os_family" in cmp_data["changed_fields"]
    assert "D15" in cmp_data["changed_fields"]
    d15_row = next(row for row in cmp_data["diff"] if row["field"] == "D15")
    assert d15_row["raw_value"] == -5.0
    assert d15_row["repaired_value"] == 0.0


def test_review_update_and_audit_logs(api_env: tuple[TestClient, FakeDB]) -> None:
    client, fake_db = api_env

    assert (
        client.patch(
            "/api/v1/transactions/2987000/review",
            json={"new_status": "invalid_status", "reviewer": "tester"},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            "/api/v1/transactions/9999999/review",
            json={"new_status": "confirmed_fraud", "reviewer": "tester"},
        ).status_code
        == 404
    )

    r_ok = client.patch(
        "/api/v1/transactions/2987000/review",
        json={"new_status": "confirmed_fraud", "reviewer": "analyst_01", "note": "Verified fraud"},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["new_status"] == "confirmed_fraud"
    assert r_ok.json()["reviewer"] == "analyst_01"

    updated_doc = fake_db["repaired_transactions"].find_one({"TransactionID": 2987000})
    assert updated_doc is not None
    assert updated_doc["reviewer"] == "analyst_01"
    assert len(fake_db["review_audit_logs"].docs) == 1

    r_logs = client.get("/api/v1/audit-logs", params={"tx_id": 2987000})
    assert r_logs.status_code == 200
    assert r_logs.json()["total"] == 1
    assert r_logs.json()["items"][0]["TransactionID"] == 2987000


def test_review_api_key_guard(api_env: tuple[TestClient, FakeDB], monkeypatch: pytest.MonkeyPatch) -> None:
    client, _ = api_env
    monkeypatch.setenv("REVIEW_API_KEY", "secret-demo-key")

    payload = {"new_status": "needs_review", "reviewer": "auditor", "note": "Check"}
    # Thiếu key -> 401
    assert client.patch("/api/v1/transactions/2987000/review", json=payload).status_code == 401
    # Sai key -> 401
    assert (
        client.patch(
            "/api/v1/transactions/2987000/review",
            json=payload,
            headers={"X-API-Key": "wrong-key"},
        ).status_code
        == 401
    )
    # Đúng key -> 200
    r_ok = client.patch(
        "/api/v1/transactions/2987000/review",
        json=payload,
        headers={"X-API-Key": "secret-demo-key"},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["new_status"] == "needs_review"


def test_analytics_thresholds(api_env: tuple[TestClient, FakeDB]) -> None:
    client, _ = api_env
    r = client.get("/api/v1/analytics/thresholds")
    assert r.status_code == 200
    data = r.json()
    assert data["optimal_cost_threshold"] == 0.05
    assert data["default_threshold"] == 0.5
    assert data["cost_fn"] == 150.0
    assert data["cost_fp"] == 5.0
    assert len(data["items"]) == 35


def test_sandbox_repair_and_score_dirty_inputs(api_env: tuple[TestClient, FakeDB]) -> None:
    client, _ = api_env
    # Case 1: âm tiền + D15 âm + email hoa + OS/Browser có khoảng trắng + nhiều cột null
    r_dirty = client.post(
        "/api/v1/sandbox/repair-and-score",
        json={
            "ProductCD": "C",
            "TransactionAmt": -99.0,
            "card4": "visa",
            "card6": "credit",
            "DeviceType": "mobile",
            "P_emaildomain": "  GOOGLEMAIL.COM ",
            "id_30": "  Android 8.0 ",
            "id_31": " CHROME 64.0 ",
            "D15": -12.0,
        },
    )
    assert r_dirty.status_code == 200
    res = r_dirty.json()
    assert "fix_invalid_amt" in res["repair_flags"]
    assert "fix_negative_delta" in res["repair_flags"]
    assert "norm_os" in res["repair_flags"]
    assert "norm_browser" in res["repair_flags"]
    assert "group_impute" in res["repair_flags"]
    assert res["repaired_output"]["TransactionAmt"] > 0
    assert res["repaired_output"]["D15"] == 0.0
    assert res["repaired_output"]["P_emaildomain_clean"] == "gmail.com"
    assert res["repaired_output"]["os_family"] == "Android"
    assert res["repaired_output"]["browser_family"] == "Chrome"
    assert 0.0 < res["estimated_risk_score"] < 1.0
    assert res["risk_level"] in ("high", "medium", "low")
    assert len(res["threshold_decisions"]) == 3
    assert len(res["similar_transactions"]) == 1
    assert res["similar_transactions"][0]["ProductCD"] == "C"

    # Case 2: ngoại lệ cực đại Amt=25000 -> bị clip_amt về P99.9
    r_clip = client.post(
        "/api/v1/sandbox/repair-and-score",
        json={"ProductCD": "W", "TransactionAmt": 25000.0, "card4": "visa"},
    )
    assert r_clip.status_code == 200
    clip_data = r_clip.json()
    assert "clip_amt" in clip_data["repair_flags"]
    assert clip_data["repaired_output"]["TransactionAmt"] < 25000.0


def test_pymongo_error_returns_clean_503() -> None:
    app.dependency_overrides[get_db] = lambda: BrokenDB()
    client = TestClient(app, raise_server_exceptions=False)
    try:
        r_health = client.get("/health")
        assert r_health.status_code == 503
        assert "MongoDB" in r_health.json()["detail"]

        r_stats = client.get("/api/v1/stats/overview")
        assert r_stats.status_code == 503
    finally:
        app.dependency_overrides.clear()


def test_cors_headers_present(api_env: tuple[TestClient, FakeDB]) -> None:
    client, _ = api_env
    r = client.get("/health", headers={"Origin": "https://demo.streamlit.app"})
    assert r.status_code == 200
    assert r.headers.get("access-control-allow-origin") == "*"


def test_empty_collection_overview_and_missing_uri_503(monkeypatch: pytest.MonkeyPatch) -> None:
    empty_db = FakeDB()
    empty_db.collections["repaired_transactions"] = FakeCollection([])
    app.dependency_overrides[get_db] = lambda: empty_db
    client = TestClient(app, raise_server_exceptions=False)
    try:
        r = client.get("/api/v1/stats/overview")
        assert r.status_code == 200
        assert r.json()["total_transactions"] == 0
        assert r.json()["avg_fraud_score"] == 0.0
    finally:
        app.dependency_overrides.clear()

    monkeypatch.delenv("MONGODB_URI", raising=False)
    r_503 = client.get("/health")
    assert r_503.status_code == 503

