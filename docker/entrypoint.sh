#!/bin/sh
# Konteyner ishga tushishi: bazani kutish, (faqat web'da) migratsiya, tarjimalar, statik fayllar → CMD.
# Import yo'li: PYTHONPATH=/app:/app/backend (Dockerfile) — `python -m bot.main` istalgan papkadan ishlaydi.
set -e

cd /app/backend
export PYTHONPATH="/app:/app/backend${PYTHONPATH:+:$PYTHONPATH}"

echo "Baza kutilmoqda..."
python - <<'PY'
import os, sys, time
import psycopg
import environ

url = os.environ.get("DATABASE_URL", "")
cfg = environ.Env.db_url_config(url) if url else {}
for attempt in range(60):
    try:
        psycopg.connect(
            host=cfg.get("HOST") or "db", port=cfg.get("PORT") or 5432, user=cfg.get("USER"),
            password=cfg.get("PASSWORD"), dbname=cfg.get("NAME"), connect_timeout=3,
        ).close()
        print("Baza tayyor.")
        sys.exit(0)
    except Exception as exc:  # noqa: BLE001
        print(f"  baza hali tayyor emas ({exc.__class__.__name__}), {attempt + 1}/60")
        time.sleep(2)
print("Bazaga ulanib bo'lmadi.", file=sys.stderr)
sys.exit(1)
PY

# Migratsiya va statik fayllar faqat bitta xizmatda (web) bajariladi — RUN_SETUP=1
if [ "${RUN_SETUP:-0}" = "1" ]; then
    python manage.py migrate --noinput
    python manage.py compilemessages --verbosity 0
    python manage.py collectstatic --noinput --verbosity 0
    # Eski ko'rinishdagi qism rasmlari (masalan, logosiz) fonda qayta ishlanadi — sayt kutib turmaydi
    (python manage.py rebuild_part_images --missing || true) &
fi

# Buyruq o'z ishchi papkasida bajariladi (compose `working_dir`, masalan bot uchun /app)
cd "${APP_WORKDIR:-/app/backend}"
exec "$@"
