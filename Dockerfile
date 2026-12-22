FROM python:3.11-slim-bookworm
# Same versions the replay and the analysis cross-check ran with
RUN pip install --no-cache-dir pandas==2.3.3 numpy==2.4.6 "psycopg[binary]==3.3.4" pyyaml==6.0.3 \
    fastapi==0.136.1 pydantic==2.13.4 scipy==1.17.1 uvicorn==0.46.0
WORKDIR /app
COPY src ./src
COPY config ./config
ENV PYTHONPATH=/app/src PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER nobody
CMD ["python", "-m", "leakdetect_ai.service.service_api", "--host", "0.0.0.0", "--port", "8090"]
