# autozapchast.uz — Django sayti, Celery va Telegram bot uchun yagona obraz.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    STATIC_ROOT=/app/data/static \
    MEDIA_ROOT=/app/data/media \
    PRIVATE_MEDIA_ROOT=/app/data/private_media

# gettext — tarjimalarni kompilyatsiya qilish (compilemessages) uchun
RUN apt-get update \
    && apt-get install -y --no-install-recommends gettext \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --system app && useradd --system --gid app --home-dir /app --no-create-home app

WORKDIR /app
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install -r /app/backend/requirements.txt

COPY backend /app/backend
COPY bot /app/bot
COPY docker/entrypoint.sh /usr/local/bin/entrypoint.sh

WORKDIR /app/backend
# Tarjimalar obrazning o'zida kompilyatsiya qilinadi (web, worker va bot uchun bir xil)
RUN mkdir -p locale /app/data/static /app/data/media /app/data/private_media \
    && DJANGO_SECRET_KEY=build-only python manage.py compilemessages \
    && chmod +x /usr/local/bin/entrypoint.sh \
    && chown -R app:app /app

USER app

ENTRYPOINT ["entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "60", "--access-logfile", "-"]
