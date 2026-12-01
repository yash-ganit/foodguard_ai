FROM python:3.12-slim

WORKDIR /app

COPY backend/foodguard_apis/requirements.txt /app/requirements.txt
RUN python -m pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
    && python -m pip install --no-cache-dir -r /app/requirements.txt

COPY backend/foodguard_apis /app/backend/foodguard_apis
COPY kafka /app/kafka
COPY ai /app/ai
COPY backend/foodguard_apis/docker_entrypoint.sh /usr/local/bin/foodguard-entrypoint

ENV PYTHONPATH=/app:/app/backend/foodguard_apis

ENTRYPOINT ["/usr/local/bin/foodguard-entrypoint"]
CMD ["uvicorn", "app:app", "--app-dir", "/app/backend/foodguard_apis", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
