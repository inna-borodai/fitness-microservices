FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY common ./common
COPY analytics/ .
RUN useradd --uid 10001 --no-create-home app
USER 10001
EXPOSE 8000
# Один процес: метрики та споживач черги живуть у його пам'яті.
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "8", "app:app"]
