FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY backend/requirements.txt .
RUN pip install --no-cache-dir --default-timeout=120 --retries 10 -r requirements.txt

COPY backend/app ./app
COPY backend/scripts ./scripts
COPY backend/tests ./tests
COPY backend/pytest.ini .
COPY sample_data /sample_data
COPY eval /eval

ENV SAMPLE_DATA_DIR=/sample_data \
    EVAL_DIR=/eval

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
