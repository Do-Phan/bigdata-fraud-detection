#!/usr/bin/env bash
set -euo pipefail

export API_BASE_URL="${API_BASE_URL:-http://127.0.0.1:8000}"

cleanup() {
    kill "${UVICORN_PID:-}" "${STREAMLIT_PID:-}" "${NGINX_PID:-}" 2>/dev/null || true
}
trap cleanup INT TERM EXIT

# 1. Start FastAPI backend on internal loopback :8000
uvicorn prototype.api.main:app \
    --host 127.0.0.1 \
    --port 8000 &
UVICORN_PID=$!

# Brief readiness wait so initial Streamlit requests see listening socket
python -c '
import socket, time
for _ in range(30):
    try:
        with socket.create_connection(("127.0.0.1", 8000), timeout=0.5):
            break
    except OSError:
        time.sleep(0.5)
'

# 2. Start Streamlit frontend on internal loopback :8501
streamlit run prototype/app/streamlit_app.py \
    --server.address 127.0.0.1 \
    --server.port 8501 \
    --server.headless true \
    --server.enableCORS false \
    --server.enableXsrfProtection false \
    --browser.gatherUsageStats false &
STREAMLIT_PID=$!

# 3. Start Nginx reverse proxy on public port :7860
nginx -c /app/docker/nginx.conf -g "daemon off;" &
NGINX_PID=$!

# Exit container if any core process terminates so host restarts cleanly
wait -n "$UVICORN_PID" "$STREAMLIT_PID" "$NGINX_PID"
