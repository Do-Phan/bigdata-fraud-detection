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
from api.repair_engine import classify_risk_level, run_sandbox_repair_and_score  # noqa: E402


class FakeCursor:
    def __init__(self, docs: list[dict[str, Any]]):
        self._docs = docs

    def sort(self, key_or_list: str | list[tuple[str, int]], direction: int = 1) -> "FakeCursor":
        specs = key_or_list if isinstance(key_or_list, list) else [(key_or_list, direction)]
        for key, dir_val in reversed(specs):
            self._docs.sort(
                key=lambda d: (d.get(key) is not None, d.get(key)),
                reverse=(dir_val < 0),
            )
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
                if "$lte" in v and not (val is not None and val <= v["$lte"]):
                    return False
                if "$lt" in v and not (val is not None and val < v["$lt"]):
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
                        "TransactionAmt": 450,  # int vs 450.0 float equality check
                        "ProductCD": "H",
                        "card": {"card4": "mastercard", "card6": "debit"},
                    },
                    {
                        "_id": "raw4",
                        "TransactionID": 2987003,
                        "isFraud": 1,
                        "TransactionDT": 91000,
                        "TransactionAmt": 1500,  # clipped to 1200.0
                        "ProductCD": "R",
                        "card": {"card4": "mastercard", "card6": "credit"},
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
                        "TransactionAmt": 450.0,
                        "card4": "mastercard",
                        "card6": "debit",
                        "DeviceType": "missing",
                        "os_family": "unknown",
                        "browser_family": "unknown",
                        "missing_count": 0,
                        "repair_flags": [],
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
                    {
                        "_id": "id4",
                        "TransactionID": 2987003,
                        "isFraud": 1,
                        "TransactionDT": 91000,
                        "ProductCD": "R",
                        "TransactionAmt": 1200.0,
                        "card4": "mastercard",
                        "card6": "credit",
                        "DeviceType": "missing",
                        "os_family": "unknown",
                        "browser_family": "unknown",
                        "missing_count": 4,
                        "repair_flags": ["clip_amt", "group_impute"],
                        "fraud_score": 0.91,
                        "risk_level": "high",
                        "review_status": "pending",
                    },
                    {
                        "_id": "id5",
                        "TransactionID": 2987004,
                        "isFraud": 0,
                        "TransactionDT": 92000,
                        "ProductCD": "W",
                        "TransactionAmt": 42.0,
                        "card4": "visa",
                        "card6": "debit",
                        "DeviceType": "desktop",
                        "os_family": "Windows",
                        "browser_family": "Chrome",
                        "missing_count": 2,
                        "repair_flags": ["norm_os", "norm_browser", "group_impute"],
                        "fraud_score": 0.05,
                        "risk_level": "low",
                        "review_status": "pending",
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
    assert body["total_transactions"] == 5
    assert body["repaired_transactions"] == 4
    assert body["high_risk_count"] == 2
    assert body["medium_risk_count"] == 1
    assert body["low_risk_count"] == 2
    assert body["reviewed_count"] == 1
    assert body["avg_fraud_score"] == round((0.85 + 0.42 + 0.12 + 0.91 + 0.05) / 5, 4)


def test_stats_by_product(api_env: tuple[TestClient, FakeDB]) -> None:
    client, _ = api_env
    r = client.get("/api/v1/stats/by-product")
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) == 4
    w_item = next(x for x in items if x["ProductCD"] == "W")
    assert w_item["count"] == 2
    assert w_item["high_risk_count"] == 1
    assert w_item["high_risk_rate"] == 0.5


def test_filter_sort_pagination_and_tx_id(api_env: tuple[TestClient, FakeDB]) -> None:
    client, _ = api_env

    # Lọc min_risk + repaired_only
    r_list = client.get("/api/v1/transactions", params={"min_risk": 0.5, "repaired_only": True})
    assert r_list.status_code == 200
    data = r_list.json()
    assert data["total"] == 2
    assert data["items"][0]["TransactionID"] == 2987003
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
    assert p["total"] == 5
    assert p["skip"] == 1
    assert p["limit"] == 1
    assert p["items"][0]["TransactionID"] == 2987001

    # Tìm chính xác theo tx_id (bỏ qua min_risk cao)
    r_tx = client.get("/api/v1/transactions", params={"tx_id": 2987002, "min_risk": 0.9})
    assert r_tx.status_code == 200
    assert r_tx.json()["total"] == 1
    assert r_tx.json()["items"][0]["TransactionID"] == 2987002


def test_deterministic_tie_breaking_pagination(api_env: tuple[TestClient, FakeDB]) -> None:
    client, _ = api_env
    # 2987002 và 2987003 đều có missing_count=4 -> sắp xếp phụ theo TransactionID tăng dần
    p0 = client.get(
        "/api/v1/transactions",
        params={"sort_by": "missing_count", "sort_dir": "desc", "skip": 0, "limit": 1},
    ).json()
    p1 = client.get(
        "/api/v1/transactions",
        params={"sort_by": "missing_count", "sort_dir": "desc", "skip": 1, "limit": 1},
    ).json()
    assert p0["items"][0]["TransactionID"] == 2987002
    assert p1["items"][0]["TransactionID"] == 2987003


def test_invalid_query_params_rejected(api_env: tuple[TestClient, FakeDB]) -> None:
    client, _ = api_env
    assert client.get("/api/v1/transactions", params={"product_cd": "INVALID"}).status_code == 422
    assert client.get("/api/v1/transactions", params={"review_status": "unknown"}).status_code == 422
    assert client.get("/api/v1/transactions", params={"sort_by": "hacked"}).status_code == 422
    assert client.get("/api/v1/transactions", params={"skip": 50000}).status_code == 422
    assert client.get("/api/v1/transactions", params={"min_risk": 1.5}).status_code == 422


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
    assert d15_row["rule"] == "fix_negative_delta"


def test_compare_no_false_positive_int_vs_float_and_null_rules(api_env: tuple[TestClient, FakeDB]) -> None:
    client, _ = api_env
    # 2987001: raw TransactionAmt=450 (int) vs repaired 450.0 (float) -> KHÔNG được báo changed!
    r_int_flt = client.get("/api/v1/transactions/2987001/compare")
    assert r_int_flt.status_code == 200
    d1 = r_int_flt.json()
    amt_row = next(row for row in d1["diff"] if row["field"] == "TransactionAmt")
    assert amt_row["changed"] is False
    assert amt_row["rule"] == "unchanged"
    # raw id_30=None, id_31=None, DeviceType=None -> rule phải là missing_label (không phải norm_os/norm_browser)
    os_row = next(row for row in d1["diff"] if row["field"] == "id_30 -> os_family")
    br_row = next(row for row in d1["diff"] if row["field"] == "id_31 -> browser_family")
    dev_row = next(row for row in d1["diff"] if row["field"] == "DeviceType")
    assert os_row["rule"] == "missing_label"
    assert br_row["rule"] == "missing_label"
    assert dev_row["rule"] == "missing_label"
    # dist1 trên ProductCD=H không có trong group_medians -> phải báo group_impute(global)
    dist_row = next(row for row in d1["diff"] if row["field"] == "dist1")
    assert dist_row["rule"] == "group_impute(global)"

    # 2987003: raw TransactionAmt=1500 vs repaired=1200.0 -> clip_amt
    r_clip = client.get("/api/v1/transactions/2987003/compare")
    assert r_clip.status_code == 200
    clip_amt_row = next(row for row in r_clip.json()["diff"] if row["field"] == "TransactionAmt")
    assert clip_amt_row["changed"] is True
    assert clip_amt_row["rule"] == "clip_amt"

    # 2987002: có trong repaired_transactions nhưng không có trong raw_transactions -> raw_found=False, không lỗi
    r_no_raw = client.get("/api/v1/transactions/2987002/compare")
    assert r_no_raw.status_code == 200
    assert r_no_raw.json()["raw_found"] is False
    assert r_no_raw.json()["diff"] == []


def test_review_update_whitespace_validation_and_audit_logs(api_env: tuple[TestClient, FakeDB]) -> None:
    client, fake_db = api_env

    assert (
        client.patch(
            "/api/v1/transactions/2987000/review",
            json={"new_status": "invalid_status", "reviewer": "tester"},
        ).status_code
        == 422
    )
    # reviewer chỉ có khoảng trắng -> bị từ chối 422
    assert (
        client.patch(
            "/api/v1/transactions/2987000/review",
            json={"new_status": "confirmed_fraud", "reviewer": "   "},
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
        json={"new_status": "confirmed_fraud", "reviewer": "  analyst_01  ", "note": "  Verified fraud  "},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["new_status"] == "confirmed_fraud"
    assert r_ok.json()["reviewer"] == "analyst_01"
    assert r_ok.json()["note"] == "Verified fraud"

    updated_doc = fake_db["repaired_transactions"].find_one({"TransactionID": 2987000})
    assert updated_doc is not None
    assert updated_doc["reviewer"] == "analyst_01"
    assert updated_doc["reviewer_note"] == "Verified fraud"
    assert len(fake_db["review_audit_logs"].docs) == 1

    r_logs = client.get("/api/v1/audit-logs", params={"tx_id": 2987000})
    assert r_logs.status_code == 200
    assert r_logs.json()["total"] == 1
    assert r_logs.json()["items"][0]["TransactionID"] == 2987000


def test_review_api_key_guard(api_env: tuple[TestClient, FakeDB], monkeypatch: pytest.MonkeyPatch) -> None:
    client, _ = api_env
    monkeypatch.setenv("REVIEW_API_KEY", "secret-demo-key")

    payload = {"new_status": "needs_review", "reviewer": "auditor", "note": "Check"}
    assert client.patch("/api/v1/transactions/2987000/review", json=payload).status_code == 401
    assert (
        client.patch(
            "/api/v1/transactions/2987000/review",
            json=payload,
            headers={"X-API-Key": "wrong-key"},
        ).status_code
        == 401
    )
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
    assert data["best_f1_threshold"] == 0.225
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
            "ProductCD": " c ",
            "TransactionAmt": -99.0,
            "card4": "Visa",
            "card6": "Credit",
            "DeviceType": "Mobile",
            "P_emaildomain": "  GOOGLEMAIL.COM ",
            "id_30": "  Android 8.0 ",
            "id_31": " CHROME 64.0 ",
            "D1": -2.0,
            "D10": -0.5,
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
    assert res["repaired_output"]["ProductCD"] == "C"
    assert res["repaired_output"]["card4"] == "visa"
    assert res["repaired_output"]["card6"] == "credit"
    assert res["repaired_output"]["DeviceType"] == "mobile"
    assert res["repaired_output"]["TransactionAmt"] > 0
    assert res["repaired_output"]["D1"] == 0.0
    assert res["repaired_output"]["D10"] == 0.0
    assert res["repaired_output"]["D15"] == 0.0
    assert res["repaired_output"]["P_emaildomain_clean"] == "gmail.com"
    assert res["repaired_output"]["os_family"] == "Android"
    assert res["repaired_output"]["browser_family"] == "Chrome"
    assert 0.01 <= res["estimated_risk_score"] <= 0.99
    assert res["risk_level"] == classify_risk_level(res["estimated_risk_score"])
    # Nhất quán threshold_decisions với estimated_risk_score
    for td in res["threshold_decisions"]:
        expected_dec = "FLAG_FRAUD" if res["estimated_risk_score"] >= td["threshold"] else "ALLOW"
        assert td["decision"] == expected_dec

    # Case 2: ngoại lệ cực đại Amt=25000 + sentinel DeviceType="missing" -> clip_amt & missing_label
    r_clip = client.post(
        "/api/v1/sandbox/repair-and-score",
        json={"ProductCD": "W", "TransactionAmt": 25000.0, "card4": "mastercard", "DeviceType": "missing"},
    )
    assert r_clip.status_code == 200
    clip_data = r_clip.json()
    assert "clip_amt" in clip_data["repair_flags"]
    assert "norm_os" not in clip_data["repair_flags"]
    assert "norm_browser" not in clip_data["repair_flags"]
    assert clip_data["repaired_output"]["TransactionAmt"] == 2948.15
    assert clip_data["raw_input"]["DeviceType"] is None
    dev_diff = next(row for row in clip_data["diff"] if row["field"] == "DeviceType")
    assert dev_diff["changed"] is True
    assert dev_diff["rule"] == "missing_label"


def test_repair_engine_boundary_and_fallback_edge_cases() -> None:
    # 1. TransactionAmt == 0.0 -> fix_invalid_amt
    r_zero = run_sandbox_repair_and_score({"ProductCD": "W", "TransactionAmt": 0.0, "card4": "visa"})
    assert "fix_invalid_amt" in r_zero["repair_flags"]
    assert r_zero["repaired_output"]["TransactionAmt"] > 0.0

    # 2. High-precision unchanged float (không bị báo changed=True với rule=unchanged)
    r_prec = run_sandbox_repair_and_score({
        "ProductCD": "W",
        "TransactionAmt": 123.456789,
        "card4": "visa",
        "card6": "debit",
        "card2": 321.123456,
        "P_emaildomain": "  gmail.com  ",
    })
    amt_diff = next(row for row in r_prec["diff"] if row["field"] == "TransactionAmt")
    c2_diff = next(row for row in r_prec["diff"] if row["field"] == "card2")
    em_diff = next(row for row in r_prec["diff"] if row["field"] == "P_emaildomain")
    assert amt_diff["changed"] is False and amt_diff["rule"] == "unchanged"
    assert c2_diff["changed"] is False and c2_diff["rule"] == "unchanged"
    assert em_diff["changed"] is True and em_diff["rule"] == "canonicalize_email"

    # 3. Unknown ProductCD & card4 -> fallback global median & global P99.9
    r_unk = run_sandbox_repair_and_score({
        "ProductCD": "ZZ",
        "TransactionAmt": 5000.0,
        "card4": "jcb",
        "card6": "",
        "P_emaildomain": "   ",
    })
    assert "clip_amt" in r_unk["repair_flags"]
    assert r_unk["repaired_output"]["TransactionAmt"] == 2769.8073
    assert r_unk["repaired_output"]["P_emaildomain_clean"] == "unknown"
    addr_diff = next(row for row in r_unk["diff"] if row["field"] == "addr1")
    assert addr_diff["rule"] == "group_impute(global)"
    assert 0.01 <= r_unk["estimated_risk_score"] <= 0.99

    # 4. Đủ 14 CHECK_MISSING_COLS (missing_count=0) nhưng thiếu card1 -> vẫn gắn cờ group_impute
    r_card1_miss = run_sandbox_repair_and_score({
        "ProductCD": "W",
        "TransactionAmt": 55.0,
        "card1": None,
        "card2": 321.0,
        "card3": 150.0,
        "card4": "visa",
        "card5": 226.0,
        "card6": "debit",
        "addr1": 299.0,
        "dist1": 8.0,
        "P_emaildomain": "gmail.com",
        "C1": 1.0,
        "C2": 1.0,
        "C13": 3.0,
        "C14": 1.0,
        "D1": 3.0,
        "D10": 15.0,
        "D15": 52.0,
        "DeviceType": "desktop",
        "id_30": "Windows 10",
        "id_31": "chrome 63.0",
    })
    assert r_card1_miss["missing_count"] == 0
    assert "group_impute" in r_card1_miss["repair_flags"]
    assert all(v == 0 for v in r_card1_miss["missing_indicators"].values())


def test_sandbox_similar_transactions_matches_score_window(api_env: tuple[TestClient, FakeDB]) -> None:
    client, _ = api_env
    # Giao dịch sạch, rủi ro thấp nhóm W (~0.03) -> phải ưu tiên chọn doc W score=0.05 trước doc W score=0.85!
    r_low = client.post(
        "/api/v1/sandbox/repair-and-score",
        json={
            "ProductCD": "W",
            "TransactionAmt": 45.0,
            "card1": 1000.0,
            "card2": 300.0,
            "card3": 150.0,
            "card4": "visa",
            "card5": 226.0,
            "card6": "debit",
            "addr1": 299.0,
            "dist1": 8.0,
            "P_emaildomain": "gmail.com",
            "C1": 1.0,
            "C2": 1.0,
            "C13": 3.0,
            "C14": 1.0,
            "D1": 5.0,
            "D10": 10.0,
            "D15": 50.0,
            "DeviceType": "desktop",
            "id_30": "Windows 10",
            "id_31": "chrome 63.0",
        },
    )
    assert r_low.status_code == 200
    sim = r_low.json()["similar_transactions"]
    assert len(sim) >= 1
    assert sim[0]["TransactionID"] == 2987004  # score 0.05 gần 0.03 hơn nhiều so với 0.85!

    # Unknown ProductCD -> fallback toàn cục vẫn trả giao dịch gần điểm nhất
    r_unk = client.post(
        "/api/v1/sandbox/repair-and-score",
        json={"ProductCD": "UNKNOWN_PROD", "TransactionAmt": 50.0},
    )
    assert r_unk.status_code == 200
    assert len(r_unk.json()["similar_transactions"]) == 5


def test_pymongo_error_returns_clean_503_and_sandbox_graceful() -> None:
    app.dependency_overrides[get_db] = lambda: BrokenDB()
    client = TestClient(app, raise_server_exceptions=False)
    try:
        r_health = client.get("/health")
        assert r_health.status_code == 503
        assert "MongoDB" in r_health.json()["detail"]

        r_stats = client.get("/api/v1/stats/overview")
        assert r_stats.status_code == 503

        # Sandbox vẫn chạy được khi Atlas lỗi, chỉ để similar_transactions=[]
        r_sb = client.post("/api/v1/sandbox/repair-and-score", json={"ProductCD": "W", "TransactionAmt": -10.0})
        assert r_sb.status_code == 200
        assert r_sb.json()["similar_transactions"] == []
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
