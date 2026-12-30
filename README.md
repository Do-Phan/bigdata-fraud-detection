# Bài tiểu luận cuối kỳ — Xử lý dữ liệu lớn (HUFLIT)

**Đề tài:** Hệ thống Phát hiện Gian lận Giao dịch và Làm sạch Dữ liệu Thương mại Điện tử Quy mô Lớn *(Big Data Fraud Detection & Automated Data Repair Pipeline)*  
**Học phần:** Xử lý dữ liệu lớn — Lớp **IT252BIDA\_10\_2026**  
**Học viên:** Phan Anh Đô (`MIT26202`)  
**Giảng viên hướng dẫn:** TS. Võ Thị Hồng Tuyết  
**Trường:** Đại học Ngoại ngữ - Tin học TP. Hồ Chí Minh (HUFLIT)  
**Kho mã nguồn công khai:** <https://github.com/Do-Phan/bigdata-fraud-detection>  
**Demo Dashboard trực tuyến (Streamlit Community Cloud):** <https://bigdata-fraud-detection-eab3zxntnobu42ic5rgyyy.streamlit.app/>  
**Live REST API & Swagger Docs (Render):** <https://bigdata-fraud-detection.onrender.com> (`/docs`, `/health`)

Hệ thống kết hợp đồng bộ bốn trụ cột công nghệ: **MongoDB Atlas (M0)** + **PySpark (MongoDB Spark Connector 10.4.0)** + **Ngôn ngữ R** + **Prototype FastAPI & Streamlit**, thực nghiệm trên toàn bộ **590.540 giao dịch** và **144.233 hồ sơ thiết bị** (48 trường lõi: khóa chính `TransactionID` + 47 thuộc tính) từ bộ dữ liệu **IEEE-CIS Fraud Detection** (OpenML 46858).

## Cấu trúc thư mục

```text
BigData/
├── PROJECT_SPEC.md                              # Đặc tả đề tài, ánh xạ yêu cầu, schema Atlas & kế hoạch thực nghiệm
├── REPORT_OUTLINE.md                            # Khung cấu trúc báo cáo 5 chương
├── README.md                                    # Hướng dẫn khởi chạy và tái lập
├── DEPLOYMENT.md                                # Hướng dẫn deploy miễn phí (Render + Streamlit Cloud / HF Spaces)
├── requirements.txt                             # Root requirements (-r prototype/requirements.txt)
├── runtime.txt                                  # Phiên bản Python cho cloud hosting
├── render.yaml                                  # Render Blueprint cho FastAPI backend
├── Dockerfile & docker/                         # All-in-one container cho Hugging Face Spaces
├── .env.example                                 # Mẫu biến môi trường (không commit .env thật)
├── .streamlit/config.toml                       # Cấu hình giao diện Streamlit
├── scripts/
│   ├── prepare_dataset.py                       # Tải OpenML 46858 & tách train_transaction.csv / train_identity.csv
│   ├── ingest_mongodb.py                        # ETL đóng gói BSON lồng nhau nạp 590.540 docs + 4 B-Tree index
│   ├── eda_full_dataset.py                      # EDA toàn tập 590.540 dòng & xuất 3 biểu đồ 300 DPI
│   └── backfill_atlas_repair_flags.py           # Tính & cập nhật mảng repair_flags + chỉ mục bổ sung trên Atlas
├── notebooks/                                   # Chạy trên Google Colab (không train nặng trên máy cục bộ)
│   ├── 01_ingest_and_explore_mongodb.ipynb      # Nạp & khám phá dữ liệu trên MongoDB Atlas
│   ├── 02_pyspark_repair_and_ml_benchmark.ipynb # Data Repair 5 bước, 4 ML models, Benchmark, xuất mẫu R
│   └── 03_extended_experiments_and_ablation.ipynb # Ablation M0–M5, 5 ML (+XGBoost), Cost-Sensitive, Index & Partitions
├── r_scripts/
│   ├── statistical_analysis.R                   # Mann-Whitney U, Chi-square, KS-test & 3 biểu đồ 300 DPI
│   └── extended_statistical_analysis.R          # Kruskal-Wallis, Cramér's V, Spearman & 6 biểu đồ 300 DPI
├── exports/                                     # 20 tệp CSV/JSON kết quả thực nghiệm (không commit file lớn)
├── prototype/
│   ├── requirements.txt
│   ├── api/main.py                              # FastAPI REST backend (10 endpoints: CRUD, compare, sandbox, analytics)
│   ├── app/streamlit_app.py                     # Giao diện Streamlit Pro 5 tab (Altair, diff trước/sau, sandbox)
│   └── tests/test_api.py                        # Bộ kiểm thử tự động 16 unit tests (pytest, FakeDB độc lập mạng)
└── report/                                      # Mã nguồn báo cáo LaTeX chuẩn HUFLIT (XeLaTeX + BibTeX IEEE)
    ├── main.tex, metadata.tex, bia.tex, nhanxet.tex, camdoan.tex, camon.tex, tomtat.tex, viettat.tex
    ├── chuong1.tex ... chuong5.tex, sequence_diagrams.tex, phuluc.tex, references.bib
    ├── figures/                                 # 12 biểu đồ 300 DPI + logo HUFLIT + ảnh chụp Prototype UI
    └── main.pdf                                 # Bản PDF hoàn chỉnh
```

## Thứ tự tái lập thực nghiệm

### 1. Tải dữ liệu & Nạp lên MongoDB Atlas M0
```powershell
copy .env.example .env
# Điền MONGODB_URI và MONGODB_DB=bigdata_fraud vào .env

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r prototype\requirements.txt

# Tải dữ liệu IEEE-CIS (OpenML 46858), chạy EDA 590.540 dòng và nạp MongoDB Atlas
python scripts\prepare_dataset.py
python scripts\eda_full_dataset.py
python scripts\ingest_mongodb.py --drop
```

### 2. Chạy PySpark Data Repair, Ablation M0–M5 & Kiểm định R (trên Google Colab)
1. Mở lần lượt `notebooks/02_pyspark_repair_and_ml_benchmark.ipynb` và `notebooks/03_extended_experiments_and_ablation.ipynb` trên Google Colab (đảm bảo Atlas mở IP `0.0.0.0/0`).
2. Chạy `r_scripts/statistical_analysis.R` và `r_scripts/extended_statistical_analysis.R` trên thư mục `exports/` để xuất 9 biểu đồ 300 DPI và các bảng kiểm định thống kê R.

### 3. Chạy Kiểm thử & Prototype cục bộ (FastAPI + Streamlit)
```powershell
# Chạy toàn bộ unit tests (không phụ thuộc mạng)
pytest -v prototype\tests\test_api.py

# Khởi chạy FastAPI backend (cổng 8000, Swagger UI tại /docs)
uvicorn prototype.api.main:app --reload --port 8000

# Khởi chạy Streamlit Dashboard 5 tab (cổng 8501)
streamlit run prototype\app\streamlit_app.py
```

### 4. Triển khai công khai miễn phí (Cloud Hosting)
Hệ thống đã được triển khai công khai và hoạt động trực tuyến:
- **Streamlit Pro Dashboard (5 tab):** <https://bigdata-fraud-detection-eab3zxntnobu42ic5rgyyy.streamlit.app/>
- **FastAPI v2 REST API & Swagger UI (Render):** <https://bigdata-fraud-detection.onrender.com/docs> (kiểm tra sức khỏe tại `/health`)

Xem hướng dẫn chi tiết từng bước tại [`DEPLOYMENT.md`](DEPLOYMENT.md) cho cả hai kiến trúc miễn phí:
- **Phương án 1:** Render Free (FastAPI) + Streamlit Community Cloud (Dashboard)
- **Phương án 2:** Hugging Face Spaces Free Docker (All-in-One FastAPI + Streamlit + Nginx)

### 5. Biên dịch báo cáo LaTeX (chuẩn HUFLIT)
Báo cáo đã điền đầy đủ thông tin học viên (`PHAN ANH ĐÔ` — `MIT26202`) tại `report/metadata.tex`.

```powershell
cd report
xelatex --disable-installer -interaction=nonstopmode main.tex
bibtex main
xelatex --disable-installer -interaction=nonstopmode main.tex
xelatex --disable-installer -interaction=nonstopmode main.tex
```
Kết quả đầu ra là `report/main.pdf`.
