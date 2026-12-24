FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp FASTEMBED_CACHE_PATH=/models
RUN mkdir /models && chown 10001 /models
COPY *.py *.sql index.html ./
COPY docs/ docs/
USER 10001
ENTRYPOINT ["python", "app.py"]
CMD ["serve"]
