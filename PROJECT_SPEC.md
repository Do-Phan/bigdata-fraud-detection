# Đặc tả đề tài Bài tiểu luận cuối kỳ — Xử lý dữ liệu lớn (HUFLIT)

**Học phần:** Xử lý dữ liệu lớn (`IT252BIDA_10_2026`) — **GVHD:** TS. Võ Thị Hồng Tuyết

## 1. Tên đề tài
**Hệ thống phát hiện gian lận giao dịch và làm sạch dữ liệu thương mại điện tử quy mô lớn**  
*(Big Data Fraud Detection & Automated Data Repair Pipeline)*

## 2. Ánh xạ 1-1 với yêu cầu đánh giá môn học (50% Final Essay)

| Yêu cầu trong slide đánh giá | Thành phần triển khai trong bài tiểu luận | Vị trí mã nguồn | Vị trí trong báo cáo |
|---|---|---|---|
| **Choose application to apply Big Data** | Phát hiện gian lận giao dịch TMĐT trên tập **IEEE-CIS Fraud Detection** (590.540 giao dịch, 144.233 hồ sơ thiết bị, tải từ OpenML 46858) | `scripts/prepare_dataset.py`, `scripts/eda_full_dataset.py`, `notebooks/01_ingest_and_explore_mongodb.ipynb` | Chương 1 (1.1–1.3), Chương 3 (3.1), Chương 4 (4.2) |
| **Database with MongoDB** | **MongoDB Atlas (Free M0)** với 3 collection dạng document lồng nhau (`raw_transactions`, `repaired_transactions`, `review_audit_logs`), **48 trường lõi** (khóa chính `TransactionID` + 47 thuộc tính, < 130 MB trên đĩa) | `scripts/ingest_mongodb.py`, `scripts/backfill_atlas_repair_flags.py`, `prototype/api/main.py` | Chương 2 (2.1), Chương 3 (3.1), Phụ lục A |
| **Connect and query by PySpark** | Google Colab + `mongo-spark-connector_2.12:10.4.0` kết nối trực tiếp MongoDB Atlas, truy vấn Spark DataFrame/Spark SQL và khảo sát `shuffle.partitions` | `notebooks/02_pyspark_repair_and_ml_benchmark.ipynb`, `notebooks/03_extended_experiments_and_ablation.ipynb` | Chương 2 (2.1), Chương 3 (3.1), Chương 4 (4.4) |
| **Statistical with R Language** | Thống kê mô tả, Mann-Whitney U, Chi-square, KS-test, Kruskal-Wallis H, Cramér's V, tương quan Spearman & 9 biểu đồ `ggplot2` (300 DPI) | `r_scripts/statistical_analysis.R`, `r_scripts/extended_statistical_analysis.R` | Chương 2 (2.1), Chương 3 (3.2), Chương 4 (4.4.1) |
| **Build prototype and repair data** | Pipeline **Data Repair 5 bước (M0–M5)** trên PySpark + **Prototype FastAPI (10 endpoints) + Streamlit Pro (5 tab)** tra cứu, so sánh trước/sau sửa, sandbox trực tiếp & audit log | `notebooks/02_*`, `prototype/api/main.py`, `prototype/app/streamlit_app.py` | Chương 3 (3.1, 3.3 Sequence & State Diagrams), Chương 4 (4.4.5) |
| **Build source code and evaluation with others** | Đánh giá đa tầng: Ablation M0–M5, 5 mô hình (LR, RF, GBT, XGBoost, LightGBM), Brier/Lift@K/Cost-Sensitive/Bootstrap CI; Benchmark PySpark vs Pandas vs MongoDB Aggregation & `explain()` Index | `notebooks/02_*`, `notebooks/03_*`, `prototype/tests/test_api.py` | Chương 4 (4.3–4.5) |
| **Experiments and results / Document + Source code** | Báo cáo LaTeX 5 chương chuẩn HUFLIT (Times New Roman 13pt, IEEE) + mã nguồn sạch có unit test & cấu hình deploy cloud | `report/`, `DEPLOYMENT.md`, toàn bộ repo | Chương 4, Chương 5, Phụ lục A–C |

---

## 3. Thiết kế dữ liệu & Schema MongoDB Atlas (M0 ≤ 512 MB)

Để tối ưu dung lượng trên gói miễn phí **MongoDB Atlas M0 (512 MB)** mà vẫn giữ cấu trúc bán cấu trúc đặc trưng của NoSQL, chọn **48 trường lõi** (khóa chính `TransactionID` + 34 trường giao dịch + 13 trường định danh) từ `train_transaction.csv` và `train_identity.csv` của IEEE-CIS, gom thành các sub-document logic:

### 3.1. Collection `raw_transactions`
```json
{
  "_id": "ObjectId(...)",
  "TransactionID": 2987000,
  "isFraud": 0,
  "TransactionDT": 86400,
  "TransactionAmt": 68.5,
  "ProductCD": "W",
  "card": {
    "card1": 13926, "card2": null, "card3": 150.0,
    "card4": "discover", "card5": 142.0, "card6": "credit"
  },
  "billing": {
    "addr1": 315.0, "addr2": 87.0,
    "dist1": 19.0, "dist2": null
  },
  "email": {
    "P_emaildomain": null,
    "R_emaildomain": null
  },
  "counts": {
    "C1": 1.0, "C2": 1.0, "C4": 0.0, "C6": 1.0, "C8": 0.0, "C13": 1.0, "C14": 1.0
  },
  "deltas": {
    "D1": 14.0, "D2": null, "D3": 13.0, "D4": null, "D10": 13.0, "D15": 0.0
  },
  "matches": {
    "M1": "T", "M2": "T", "M3": "T", "M4": "M2", "M6": "T"
  },
  "identity": {
    "DeviceType": "desktop",
    "DeviceInfo": "Windows",
    "id_12": "NotFound",
    "id_15": "New",
    "id_23": null,
    "id_30": "Windows 10",
    "id_31": "chrome 63.0",
    "id_33": "1920x1080",
    "id_34": "match_status:2",
    "id_35": "T",
    "id_36": "F",
    "id_37": "T",
    "id_38": "T"
  }
}
```
- **Index**: `TransactionID` (unique), `isFraud`, `ProductCD`, `TransactionDT`.
- **Ước lượng dung lượng**: ~40 trường / document (~350–450 bytes BSON/doc × 590.540 docs ≈ 210–265 MB uncompressed; bật nén zstd/snappy của WiredTiger trên Atlas còn < 120 MB trên đĩa, nằm gọn trong giới hạn 512 MB).

### 3.2. Collection `repaired_transactions`
Lưu kết quả sau khi PySpark thực thi Data Repair và chấm điểm rủi ro:
- Giữ toàn bộ định danh + các trường đã chuẩn hóa/điền khuyết.
- Bổ sung metadata phục vụ audit & Prototype:
  - `missing_count` (int): số trường bị khuyết ở bản ghi gốc.
  - `repair_flags` (array of strings): danh sách tên bước/trường đã được sửa (ví dụ `["norm_os", "impute_card2", "clip_amt"]`).
  - `fraud_score` (float, `[0, 1]`): xác suất dự đoán gian lận từ mô hình tốt nhất.
  - `risk_level` (`"high" | "medium" | "low"`).
  - `review_status` (`"pending" | "confirmed_fraud" | "false_positive" | "needs_review"`).
  - `reviewed_at` (ISO datetime, nullable) & `reviewer_note` (string, nullable).

### 3.3. Collection `review_audit_logs`
Ghi nhật ký bất biến mỗi lần chuyên viên cập nhật kết quả qua Prototype (phục vụ Sequence Diagram thứ 3):
```json
{
  "TransactionID": 2987000,
  "previous_status": "pending",
  "new_status": "confirmed_fraud",
  "reviewer": "analyst_01",
  "note": "Trùng thiết bị bất thường và giá trị giao dịch vượt ngưỡng",
  "updated_at": "2026-12-16T08:00:00Z"
}
```

---

## 4. Quy trình Data Repair 5 bước (PySpark)

1. **Bước 1 — Khử trùng lặp (Deduplication)**: Phát hiện và loại bỏ bản ghi trùng `TransactionID` hoặc trùng tổ hợp `(TransactionDT, TransactionAmt, card.card1, ProductCD)` trong cùng cửa sổ thời gian ngắn.
2. **Bước 2 — Chuẩn hóa chuỗi & phân loại (Canonicalization)**:
   - Chuẩn hóa `email.P_emaildomain` & `R_emaildomain` (lowercase, gộp biến thể như `gmail.com`/`googlemail.com`, gắn nhãn `"unknown"` khi null).
   - Chuẩn hóa `identity.id_30` (OS family: `Windows`, `iOS`, `Android`, `macOS`, `Linux`, `Unknown`), `identity.id_31` (Browser family: `Chrome`, `Safari`, `Firefox`, `Edge`, `MobileBrowser`, `Unknown`), `identity.DeviceInfo` (trim, lowercase, bỏ ký tự thừa).
3. **Bước 3 — Kiểm tra & xử lý ngoại lệ miền giá trị (Range & Outlier Repair)**:
   - Kiểm tra `TransactionAmt <= 0` hoặc giá trị cực đoan vượt phân vị `P99.9` theo từng `ProductCD` (winsorization/clip có gắn cờ `clip_amt` thay vì xóa mù, tránh mất giao dịch gian lận giá trị lớn).
   - Kiểm tra giá trị âm bất hợp lý ở các trường `C*`, `D*` (ví dụ `D* < 0` sửa về `0` hoặc `null` kèm cờ `fix_negative_delta`).
4. **Bước 4 — Điền khuyết có điều kiện (Conditional Group Imputation)**:
   - Lưu `missing_count` trước khi sửa (tín hiệu quan trọng cho bài toán gian lận).
   - Số thực (`card2`, `card3`, `card5`, `addr1`, `dist1`, `D*`): điền bằng **median theo nhóm `(ProductCD, card4)`** (fallback global median).
   - Phân loại (`card4`, `card6`, `M*`, `DeviceType`): điền bằng `"missing"` hoặc mode theo nhóm `ProductCD`.
   - Ghi lại mảng `repair_flags` cho mỗi bản ghi.
5. **Bước 5 — Kiểm chứng chất lượng sửa dữ liệu (Repair Audit)**:
   - **Đánh giá nội tại (Intrinsic)**: Tạo lát cắt kiểm định từ tập bản ghi sạch, bơm nhiễu có kiểm soát (5%–10% missing, sai chính tả OS/browser, ngoại lệ âm/cực đại, trùng lặp) rồi đo khả năng khôi phục (`MAE`, `RMSE` cho biến số; `Accuracy` khôi phục nhãn cho biến phân loại).
   - **Kiểm định R (Statistical Audit)**: Chạy Kolmogorov-Smirnov (KS-test) so sánh phân phối biến số trước–sau sửa để đảm bảo không làm biến dạng phân phối gốc.

---

## 5. Kế hoạch kiểm định thống kê bằng R (`r_scripts/statistical_analysis.R`)

1. **Thống kê mô tả (Descriptive Statistics)**: Mean, Median, IQR, Min, Max, tỷ lệ missing của `TransactionAmt`, `missing_count`, `isFraud` theo `ProductCD` và `DeviceType`.
2. **Kiểm định giả thuyết phi tham số & phân loại**:
   - **Mann-Whitney U (Wilcoxon rank-sum)**: Kiểm định sự khác biệt phân phối `TransactionAmt` và `missing_count` giữa nhóm gian lận (`isFraud = 1`) và hợp lệ (`isFraud = 0`).
   - **Chi-square test ($\chi^2$)**: Kiểm định mối liên hệ độc lập giữa `ProductCD`, `DeviceType`, `card4` với `isFraud`.
   - **Kolmogorov-Smirnov (KS-test)**: Kiểm chứng tính bảo toàn phân phối trước và sau Data Repair.
3. **Trực quan hóa `ggplot2`** (xuất PDF/PNG 300 DPI vào `report/figures/`):
   - `fig_missing_and_fraud_by_product.png`: Tỷ lệ gian lận và tỷ lệ khuyết dữ liệu theo `ProductCD`.
   - `fig_amt_distribution_repair.png`: So sánh phân phối `log10(TransactionAmt)` trước và sau Repair theo `isFraud`.
   - `fig_model_benchmark.png`: Biểu đồ tổng hợp so sánh Raw vs Repaired và 4 mô hình.

---

## 6. Thiết kế đánh giá 2 tầng ("Evaluation with others" — Chương 4)

### Tầng 1: Tác động Data Repair & So sánh 4 mô hình
- Chia tập dữ liệu theo thời gian (`TransactionDT` 80% đầu làm train, 20% cuối làm test — tránh data leakage thời gian).
- So sánh hai phiên bản đầu vào:
  - **Baseline Raw/Naive**: Chỉ ép kiểu tối thiểu + điền 0/global mean, giữ nguyên chuỗi thô.
  - **Repaired Pipeline**: Qua đủ 5 bước Data Repair + feature `missing_count`.
- So sánh 4 mô hình:
  1. `LogisticRegression` (PySpark MLlib)
  2. `RandomForestClassifier` (PySpark MLlib)
  3. `GBTClassifier` (PySpark MLlib)
  4. `LightGBM` (baseline ngoài Spark trên cùng lát cắt dữ liệu)
- Độ đo chính cho dữ liệu mất cân bằng (~3.5% fraud): **PR-AUC**, **ROC-AUC**, **F1-score**, **Recall@Top-K (1%, 5%)**.

### Tầng 2: Benchmark hiệu năng xử lý Big Data
- Đo thời gian thực thi (Wall-clock latency, giây) và thông lượng (records/s) cho 3 tác vụ điển hình (lọc + join/chuẩn hóa + gom nhóm `groupBy(ProductCD, card4)`) tại 3 quy mô dữ liệu: **100.000**, **300.000**, và **590.540 bản ghi** trên:
  1. **PySpark (kết nối MongoDB Atlas / Parquet)**
  2. **Pandas (đơn luồng trong bộ nhớ)**
  3. **MongoDB Aggregation Pipeline**
