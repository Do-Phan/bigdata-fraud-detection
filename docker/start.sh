#!/usr/bin/env bash
set -euo pipefail

export API_BASE_URL="${API_BASE_URL:-http://127.0.0.1:8000}"
LISTEN_PORT="${PORT:-7860}"

if ! [[ "${LISTEN_PORT}" =~ ^[0-9]+$ ]]; then
    echo "Invalid PORT value: ${LISTEN_PORT}, falling back to 7860" >&2
    LISTEN_PORT="7860"
fi

cleanup() {
    kill "${UVICORN_PID:-}" "${STREAMLIT_PID:-}" "${NGINX_PID:-}" 2>/dev/null || true
}
trap cleanup INT TERM EXIT

wait_for_port() {
    local target_port="$1"
    local max_seconds="$2"
    python -c '
import socket, sys, time
port, max_s = int(sys.argv[1]), float(sys.argv[2])
deadline = time.monotonic() + max_s
while time.monotonic() < deadline:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            sys.exit(0)
    except OSError:
        time.sleep(0.5)
print(f"Warning: port {port} not ready after {max_s:.0f}s, continuing.", file=sys.stderr)
' "${target_port}" "${max_seconds}"
}

# 1. Start FastAPI backend on internal loopback :8000 and wait until ready
uvicorn prototype.api.main:app \
    --host 127.0.0.1 \
    --port 8000 &
UVICORN_PID=$!
wait_for_port 8000 15

# 2. Start Streamlit frontend on internal loopback :8501 and wait until ready (avoids 502 during boot)
streamlit run prototype/app/streamlit_app.py \
    --server.address 127.0.0.1 \
    --server.port 8501 \
    --server.headless true \
    --server.enableCORS false \
    --server.enableXsrfProtection false \
    --browser.gatherUsageStats false &
STREAMLIT_PID=$!
wait_for_port 8501 30

# 3. Render runtime Nginx config for ${PORT:-7860} (Render $PORT or HF Spaces 7860) and start Nginx
sed "s/listen 7860;/listen ${LISTEN_PORT};/" /app/docker/nginx.conf > /tmp/nginx.conf
nginx -c /tmp/nginx.conf -g "daemon off;" &
NGINX_PID=$!

# Exit container if any core process terminates so host restarts cleanly
wait -n "$UVICORN_PID" "$STREAMLIT_PID" "$NGINX_PID"
