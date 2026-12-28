FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    API_BASE_URL=http://127.0.0.1:8000

RUN apt-get update && \
    apt-get install -y --no-install-recommends nginx ca-certificates && \
    rm -rf /var/lib/apt/lists/* && \
    useradd -m -u 1000 appuser

WORKDIR /app

COPY prototype/requirements.txt ./prototype/requirements.txt
RUN pip install --upgrade pip && \
    pip install -r prototype/requirements.txt

COPY prototype/ ./prototype/
COPY report/figures/ ./report/figures/
COPY docker/ ./docker/
COPY .streamlit/config.toml ./.streamlit/config.toml

RUN find /app/prototype -type d \( -name '__pycache__' -o -name '.pytest_cache' \) -exec rm -rf {} + && \
    sed -i 's/\r$//' /app/docker/start.sh && \
    chmod +x /app/docker/start.sh && \
    chown -R appuser:appuser /app

USER appuser
ENV HOME=/home/appuser

EXPOSE 7860

CMD ["/app/docker/start.sh"]
