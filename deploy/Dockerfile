FROM python:3.12-slim
WORKDIR /srv
COPY requirements*.txt ./
RUN pip install --no-cache-dir -r requirements-prod.txt && useradd -m srdp && install -d -o srdp -g srdp /uploads
COPY app ./app
COPY scripts ./scripts
COPY db ./db
COPY wsgi.py .
USER srdp
ENV SRDP_UPLOAD_DIR=/uploads SRDP_MAX_UPLOAD_MB=25 PYTHONUNBUFFERED=1
CMD ["sh","-ec","python scripts/bootstrap_db.py && exec gunicorn wsgi:app --bind 0.0.0.0:8000 --workers 1 --threads 4 --timeout 120"]
