# Hướng dẫn Triển khai Công khai Miễn phí 24/7 (Zero-Cost Public Deployment)

Tài liệu này hướng dẫn triển khai Prototype **Big Data Fraud Detection & Automated Data Repair** (FastAPI + Streamlit + MongoDB Atlas) lên môi trường công khai miễn phí, phục vụ demo trực tiếp và đính kèm URL vào Chương 4 báo cáo tiểu luận.

## Trạng thái Triển khai Thực tế (Live Production URLs)

| Thành phần | Nền tảng | Địa chỉ công khai (HTTPS) |
| :--- | :--- | :--- |
| **Demo Dashboard (5 Tabs)** | Streamlit Community Cloud | `https://bigdata-fraud-detection-eab3zxntnobu42ic5rgyyy.streamlit.app/` |
| **Live REST API & Swagger UI** | Render Free (Auto-Deploy) | `https://bigdata-fraud-detection.onrender.com` (`/docs`, `/health`) |
| **Mã nguồn & Báo cáo LaTeX** | GitHub Public Repository | `https://github.com/Do-Phan/bigdata-fraud-detection` |

> *Cơ chế cập nhật*: Cả Streamlit Community Cloud và Render đều tự động redeploy khi đẩy commit mới lên nhánh `main` của repo `Do-Phan/bigdata-fraud-detection`. Container Docker (`Dockerfile` + `docker/start.sh`) tự động lắng nghe `${PORT:-7860}` và chờ cả FastAPI (`:8000`) lẫn Streamlit (`:8501`) sẵn sàng trước khi khởi chạy Nginx, đảm bảo không phát sinh lỗi `502` lúc khởi động trên cả Render lẫn Hugging Face Spaces.

---

## 0. Cấu hình MongoDB Atlas & Bảo mật (Bắt buộc cho cả 2 phương án)

Cả **Render Free** và **Hugging Face Spaces** đều dùng IP outbound động (dynamic egress IP), do đó bạn **bắt buộc** mở Network Access trên MongoDB Atlas và áp dụng bảo mật bù trừ:

1. **Mở Network Access (`0.0.0.0/0`)**:
   - Đăng nhập [MongoDB Atlas](https://cloud.mongodb.com/) -> chọn Project -> **Network Access** -> **Add IP Address** -> chọn **Allow Access From Anywhere** (`0.0.0.0/0`) -> Confirm.
2. **Tạo tài khoản Database phân quyền tối thiểu (Least Privilege)**:
   - Vào **Database Access** -> **Add New Database User** (Password authentication).
   - Đặt mật khẩu mạnh (không chứa ký tự đặc biệt chưa URL-encode).
   - Ở mục **Database User Privileges**, chọn **Specific Privileges**: chỉ cấp quyền `readWrite` cho duy nhất database `bigdata_fraud` (tuyệt đối không dùng `atlasAdmin` cho ứng dụng công khai).
3. **Bảo vệ endpoint ghi (`PATCH /api/v1/transactions/{id}/review`) bằng `X-API-Key`**:
   - Đặt biến môi trường `REVIEW_API_KEY` (ví dụ chuỗi ngẫu nhiên hoặc mã demo riêng) ở cả Backend FastAPI và Frontend Streamlit Secrets.
   - Khi `REVIEW_API_KEY` được bật, mọi request `PATCH` thiếu hoặc sai header `X-API-Key` sẽ bị từ chối với HTTP `401`, ngăn người lạ ghi rác vào cluster M0 (giới hạn 512 MB).
4. **Kiểm tra an toàn trước khi đẩy Git**:
   - Xác nhận `.env`, `.env.*`, `.streamlit/secrets.toml`, `.venv/`, `data/` (~97 MB), `exports/*.csv` và `.pytest_cache/` đều nằm trong `.gitignore`.
   - Giữ lại `report/figures/*.png` (~1.5 MB) và `prototype/api/*.json` vì Prototype đọc trực tiếp các tệp này.

---

## Phương án 1 (Khuyến nghị — Nhanh nhất, Không cần Docker): Render Free + Streamlit Community Cloud

Phù hợp nhất khi muốn triển khai nhanh trong **10–12 phút**, tận dụng tài khoản GitHub (`Do-Phan`) đã đăng nhập sẵn, không cần thẻ tín dụng, và nhận **2 URL HTTPS tách biệt** (Swagger API `/docs` + Dashboard Streamlit).

### Bước 1: Tạo repo GitHub và đẩy mã nguồn
```powershell
cd g:\BigData
git status --short   # Kiểm tra tuyệt đối không có .env, .venv/, data/
git add .
git commit -m "feat: prepare prototype and free cloud deployment package"
gh repo create Do-Phan/bigdata-fraud-detection --public --source=. --push
```
> *Lưu ý*: Repo `public` cho phép tạo không giới hạn ứng dụng miễn phí trên Streamlit Community Cloud (repo `private` chỉ miễn phí 1 ứng dụng).

### Bước 2: Triển khai FastAPI Backend lên Render Free (`render.yaml`)
1. Đăng nhập [render.com](https://render.com/) bằng tài khoản GitHub **`Do-Phan`**.
2. Chọn **New +** -> **Blueprint** -> chọn repo `Do-Phan/bigdata-fraud-detection`.
3. Render tự đọc tệp `render.yaml` (`runtime: python`, `PYTHON_VERSION=3.12.8`, `region: singapore`, `healthCheckPath: /health`).
4. Điền giá trị cho 2 biến bí mật (`sync: false`):
   - `MONGODB_URI`: chuỗi `mongodb+srv://...` của tài khoản least-privilege ở Mục 0.
   - `REVIEW_API_KEY`: khóa bí mật bảo vệ thao tác kiểm duyệt (lưu lại để nhập sang Streamlit ở Bước 3).
5. Nhấn **Apply** và chờ ~3–5 phút build hoàn tất.
6. Kiểm tra các URL Backend:
   - `https://<ten-service>.onrender.com/health` -> trả về `{"status": "ok", "database": "bigdata_fraud"}`.
   - `https://<ten-service>.onrender.com/docs` -> giao diện Swagger UI kiểm thử API trực tiếp.

### Bước 3: Triển khai Streamlit UI lên Streamlit Community Cloud
1. Đăng nhập [share.streamlit.io](https://share.streamlit.io/) bằng GitHub **`Do-Phan`**.
2. Nhấn **Create app** -> **Deploy a public app from GitHub**:
   - **Repository**: `Do-Phan/bigdata-fraud-detection`
   - **Branch**: `main`
   - **Main file path**: `prototype/app/streamlit_app.py`
3. Mở **Advanced settings**:
   - **Python version**: chọn **`3.12`** (khớp với `runtime.txt`).
   - **Secrets** (định dạng TOML):
     ```toml
     API_BASE_URL = "https://<ten-service>.onrender.com"
     REVIEW_API_KEY = "<khoa-bi-mat-trung-voi-Render>"
     ```
4. Nhấn **Deploy** (Streamlit tự đọc root `requirements.txt` -> `-r prototype/requirements.txt`). Chờ ~2–3 phút là có URL công khai `https://<ten-app>.streamlit.app`.

### Lưu ý vận hành & Giữ ấm (Warm-up) Phương án 1
- **Render Free**: tự ngủ sau **15 phút** không có truy cập; cold-start mất **30–60 giây** (Streamlit đã cấu hình timeout 45s+ để chờ).
- **Mẹo giữ ấm miễn phí trong tuần bảo vệ**: Render Free cấp **750 giờ/tháng** (1 tháng 31 ngày = 744 giờ). Nếu chỉ chạy 1 Web Service trên tài khoản, bạn có thể tạo một cron job miễn phí trên [cron-job.org](https://cron-job.org/) hoặc [UptimeRobot](https://uptimerobot.com/) gọi `GET https://<ten-service>.onrender.com/health` mỗi **14 phút** để API gần như không bao giờ ngủ!
- **Streamlit Community Cloud**: tự ngủ sau ~12–24 giờ không truy cập và đánh thức lại sau ~15–30 giây khi mở trình duyệt.

---

## Phương án 2 (Ổn định nhất — All-in-One 1 Container, 16 GB RAM, 48h mới ngủ): Hugging Face Spaces (Docker SDK)

Phù hợp khi muốn **gộp FastAPI + Streamlit vào duy nhất 1 container miễn phí** (2 vCPU, 16 GB RAM, không cần thẻ tín dụng, không cần cài Docker trên máy Windows vì HF build từ xa). Streamlit gọi FastAPI qua `127.0.0.1:8000` (<1 ms), loại bỏ hoàn toàn lỗi timeout khi cold-start giữa 2 dịch vụ, và **chỉ ngủ sau 48 giờ** không có truy cập.

### Kiến trúc nội bộ container (`Dockerfile` + `docker/nginx.conf` + `docker/start.sh`)
- Cổng công khai duy nhất `:7860` do **Nginx** lắng nghe (chạy non-root UID `1000` tương thích HF Spaces):
  - `/` -> Proxy (kèm WebSocket upgrade) tới **Streamlit** (`127.0.0.1:8501`).
  - `/api/`, `/docs`, `/redoc`, `/openapi.json`, `/health` -> Proxy tới **FastAPI** (`127.0.0.1:8000`).

### Các bước triển khai (~12–15 phút)
1. Đăng nhập tài khoản Hugging Face miễn phí tại [huggingface.co](https://huggingface.co/) -> tạo Access Token quyền **Write** tại *Settings -> Access Tokens*.
2. Tạo Space mới: **New Space** -> đặt tên (ví dụ `bigdata-fraud-demo`) -> chọn **SDK: Docker (Blank)** -> **Hardware: CPU basic (2 vCPU · 16 GB · FREE)** -> Public.
3. Trong Space vừa tạo, vào **Settings -> Variables and secrets**:
   - Thêm **Repository Secrets**:
     - `MONGODB_URI` = chuỗi `mongodb+srv://...`
     - `REVIEW_API_KEY` = khóa bí mật bảo vệ `PATCH /review`
   - Thêm **Repository Variable**:
     - `MONGODB_DB` = `bigdata_fraud`
4. Cấu hình tiêu đề YAML cho `README.md` của Space (trên nhánh HF Space) chứa dòng:
   ```yaml
   ---
   title: Big Data Fraud Detection & Data Repair
   sdk: docker
   app_port: 7860
   ---
   ```
5. Đăng nhập CLI một lần và đẩy mã nguồn từ `g:\BigData\`:
   ```powershell
   hf auth login
   git remote add hf https://huggingface.co/spaces/<hf-username>/bigdata-fraud-demo
   git push hf main
   ```
   *(Hoặc dùng giao diện web / GitHub Actions đồng bộ từ repo `Do-Phan/bigdata-fraud-detection`.)*
6. Sau ~5–8 phút build trên HF, kiểm tra trên cùng một tên miền HTTPS:
   - Dashboard Streamlit: `https://<hf-username>-bigdata-fraud-demo.hf.space/`
   - Swagger UI FastAPI: `https://<hf-username>-bigdata-fraud-demo.hf.space/docs`
   - Health check: `https://<hf-username>-bigdata-fraud-demo.hf.space/health`

---

## So sánh nhanh 2 phương án

| Tiêu chí | Phương án 1: Render + Streamlit Cloud | Phương án 2: HF Spaces (Docker All-in-One) |
| :--- | :--- | :--- |
| Chi phí & Thẻ tín dụng | $0 — Không cần thẻ | $0 — Không cần thẻ |
| Tài nguyên | Render 512 MB RAM + Streamlit Cloud | **2 vCPU / 16 GB RAM** (1 container) |
| Thời gian triển khai | **~10–12 phút** (0 Dockerfile) | ~12–15 phút (build Docker từ xa) |
| Tự ngủ (Sleep) | Render 15 phút (giữ ấm bằng cron 14 phút) | **48 giờ** không truy cập |
| Cold start | 30–60s (Render) + 15–30s (Streamlit) | 20–40s (đánh thức cả 2 cùng lúc) |
| Số URL công khai | 2 URL (API `/docs` + UI) | **1 URL duy nhất** cho cả UI và `/docs` |
| Atlas `0.0.0.0/0` | Bắt buộc | Bắt buộc |

---

## Checklist kiểm thử nhanh sau khi Deploy
1. `GET /health` trả về HTTP `200` với `"status": "ok"`.
2. Mở Dashboard Tab 1: hiển thị đủ 4 KPI từ Atlas, biểu đồ tương tác Altair và đủ 12 biểu đồ `fig_*.png` (không có lỗi ảnh hoặc logo bị lẫn).
3. Tab 2 & Tab 3: lọc giao dịch, mở `TransactionID = 3128430`, xác nhận hiển thị đối chiếu Trước/Sau Repair và các cờ `repair_flags` khác `null`.
4. Tab 4 (Sandbox): thử preset giao dịch bẩn và kéo thanh trượt ngưỡng chi phí.
5. Kiểm tra bảo mật `PATCH`: gọi thử không có `X-API-Key` phải nhận HTTP `401`; nhập đúng khóa ở sidebar sẽ cập nhật thành công và ghi nhận ở Tab 5 (`review_audit_logs`).
