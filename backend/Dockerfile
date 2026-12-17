FROM python:3.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    MPLCONFIGDIR=/tmp/matplotlib XDG_CACHE_HOME=/tmp/.cache
# WeasyPrint (Pango/HarfBuzz), Noto fonts incl. Ethiopic (Amharic), Ghostscript (PDF compression)
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-noto-core fonts-dejavu-core \
        ghostscript postgresql-client curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --home /app jca

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY --chown=jca:jca . .
RUN JCA_TESTING=1 python manage.py collectstatic --noinput && JCA_TESTING=1 python manage.py compile_po \
    && mkdir -p /data/objects && chown jca:jca /data/objects   # encrypted file storage (volume)

USER jca
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD curl -fsS http://127.0.0.1:8000/api/auth/csrf/ \
    -H "Host: ${DJANGO_ALLOWED_HOSTS%%,*}" -H "X-Forwarded-Proto: https" || exit 1
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "4", "--timeout", "120", \
     "--max-requests", "2000", "--max-requests-jitter", "200", "--access-logfile", "-", "--no-control-socket"]
