FROM python:3.12-slim

WORKDIR /app

RUN useradd --system --uid 10001 --home-dir /app app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Application files stay owned by root, so the running service cannot rewrite them.
COPY backend ./backend
COPY tests/fixtures ./tests/fixtures

RUN mkdir -p /data && chown app /data

ENV ONCOTARGET_ENV=production
ENV ONCOTARGET_DB=/data/oncotarget.db
ENV PYTHONDONTWRITEBYTECODE=1

USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD ["python", "-c", "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"]

CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
