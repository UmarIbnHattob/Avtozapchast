#!/usr/bin/env bash
# Yangi serverni bir buyruq bilan tayyorlash (Ubuntu 24.04, root). Qayta ishga tushirish xavfsiz.
#   git clone https://github.com/UmarIbnHattob/Avtozapchast.git /opt/autozapchast
#   bash /opt/autozapchast/deploy/bootstrap.sh
# Nima qiladi: devor (ufw) → Docker → umumiy proksi (/opt/edge) → .env (tasodifiy kalitlar bilan) → sayt.
# SSH sozlamalariga tegmaydi (parol bilan kirishni o'chirish — alohida, kalit tekshirilgandan keyin).
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EDGE_DIR=/opt/edge
DOMAIN=autozapchast.uz

say() { printf '\n\033[1;36m=== %s\033[0m\n' "$*"; }
[ "$(id -u)" -eq 0 ] || { echo "root sifatida ishga tushiring"; exit 1; }

# 1. Bot tokeni — boshida bir marta so'raladi (bo'sh qoldirsa bo'ladi, keyin .env da to'ldiriladi)
BOT_TOKEN=""; BOT_USERNAME=""
if [ ! -f "$APP_DIR/.env" ] && [ -t 0 ]; then
  say "Telegram bot (bo'sh qoldirib Enter bossangiz — keyinroq .env da)"
  read -rsp "Bot tokeni (yozilgani ko'rinmaydi): " BOT_TOKEN; echo
  read -rp "Bot username (@ siz, masalan autozapchast_bot): " BOT_USERNAME
  BOT_USERNAME="${BOT_USERNAME#@}"
fi

say "Devor (ufw): 22, 80, 443"
ufw allow OpenSSH >/dev/null
ufw allow 80/tcp >/dev/null
ufw allow 443/tcp >/dev/null
ufw allow 443/udp >/dev/null
ufw --force enable >/dev/null
ufw status | head -12

say "Docker"
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sh
fi
systemctl enable --now docker >/dev/null
docker --version; docker compose version

say "Umumiy proksi: $EDGE_DIR"
mkdir -p "$EDGE_DIR/sites"
[ -f "$EDGE_DIR/Caddyfile" ] || cp "$APP_DIR/deploy/edge/Caddyfile" "$EDGE_DIR/Caddyfile"
[ -f "$EDGE_DIR/docker-compose.yml" ] || cp "$APP_DIR/deploy/edge/docker-compose.yml" "$EDGE_DIR/docker-compose.yml"
cp -n "$APP_DIR/deploy/edge/sites/"* "$EDGE_DIR/sites/" 2>/dev/null || true
(cd "$EDGE_DIR" && docker compose up -d)

say ".env"
if [ ! -f "$APP_DIR/.env" ]; then
  cp "$APP_DIR/.env.example" "$APP_DIR/.env"
  chmod 600 "$APP_DIR/.env"
  BOT_TOKEN="$BOT_TOKEN" BOT_USERNAME="$BOT_USERNAME" python3 - "$APP_DIR/.env" <<'PY'
import os, re, secrets, string, sys
p = sys.argv[1]
s = open(p).read()
alnum = string.ascii_letters + string.digits
def put(key, value, commented=False):
    global s
    pat = rf"^#?\s*{key}=.*$" if commented else rf"^{key}=.*$"
    s, n = re.subn(pat, lambda m: f"{key}={value}", s, count=1, flags=re.M)
    if not n:
        s += f"\n{key}={value}\n"
put("DJANGO_SECRET_KEY", secrets.token_urlsafe(50))
put("POSTGRES_PASSWORD", "".join(secrets.choice(alnum) for _ in range(32)))
put("COMPOSE_FILE", "docker-compose.yml:docker-compose.edge.yml", commented=True)
put("GUNICORN_WORKERS", "2")
put("CELERY_CONCURRENCY", "1")
if os.environ.get("BOT_TOKEN"):
    put("TELEGRAM_BOT_TOKEN", os.environ["BOT_TOKEN"])
if os.environ.get("BOT_USERNAME"):
    put("TELEGRAM_BOT_USERNAME", os.environ["BOT_USERNAME"])
open(p, "w").write(s)
PY
  echo ".env yaratildi (maxfiy kalit va baza paroli tasodifiy)."
else
  echo ".env bor — o'zgartirilmadi."
fi

say "Sayt yig'ilmoqda va ishga tushmoqda (birinchi marta 5–10 daqiqa)"
cd "$APP_DIR"
docker compose up -d --build

say "web tayyor bo'lishini kutish"
for _ in $(seq 1 60); do
  state="$(docker inspect -f '{{.State.Health.Status}}' "$(docker compose ps -q web)" 2>/dev/null || true)"
  [ "$state" = "healthy" ] && break
  sleep 10
done
docker compose ps --format 'table {{.Service}}\t{{.Status}}'

say "HTTPS tekshiruvi (sertifikat 1–2 daqiqada olinadi)"
code=000
for _ in $(seq 1 18); do
  code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "https://$DOMAIN/" || true)"
  case "$code" in 2*|3*) break ;; esac
  sleep 10
done
echo "https://$DOMAIN/ → $code"

say "TAYYOR"
grep -q '^TELEGRAM_BOT_TOKEN=$' .env && echo "Eslatma: bot tokeni bo'sh — nano $APP_DIR/.env, keyin: cd $APP_DIR && docker compose up -d"
echo "Keyingi qadam: boshlang'ich ma'lumotlar va egasi hisobi (README, 6-bo'lim)."
