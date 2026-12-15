FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 DOGEAR_DB=/data/dogear.db
COPY pyproject.toml README.md ./
COPY dogear ./dogear
RUN pip install --no-cache-dir .
VOLUME ["/data"]
EXPOSE 8000
CMD ["python", "-m", "dogear", "--db", "/data/dogear.db", "serve", "--host", "0.0.0.0", "--port", "8000"]
