#!/usr/bin/env bash
# Kunlik zaxira (docker-compose `backup` xizmati): baza (pg_dump custom format, siqilgan)
# va ochiq media fayllar arxivi ./backups papkasiga. BACKUP_KEEP_DAYS (standart 14) kundan eskilari o'chiriladi.
# Ulanish: PGHOST, PGUSER, PGPASSWORD, PGDATABASE muhit o'zgaruvchilari.
# Vaqt: konteyner ishga tushganda bir marta, keyin har kuni BACKUP_AT da (TZ bo'yicha, standart 03:00 Toshkent) —
# zaxira sayt eng kam ishlatiladigan paytda olinadi va konteyner qayta ishga tushsa ham jadval siljimaydi.
set -u
# Zaxirada shaxsiy ma'lumot bor: fayllar faqat egasiga (root) o'qiladigan bo'ladi
umask 077

KEEP_DAYS="${BACKUP_KEEP_DAYS:-14}"
BACKUP_AT="${BACKUP_AT:-03:00}"

seconds_until_next() {
    local now next
    now="$(date +%s)"
    next="$(date -d "today ${BACKUP_AT}" +%s 2>/dev/null)" || next=$((now + 86400))
    if [ "${next}" -le "$((now + 60))" ]; then
        next="$(date -d "tomorrow ${BACKUP_AT}" +%s 2>/dev/null)" || next=$((now + 86400))
    fi
    echo $((next - now))
}

chmod 700 /backups 2>/dev/null || true

while true; do
    stamp="$(date +%Y-%m-%d_%H%M)"
    if pg_dump --no-owner --format=custom --file="/backups/db-${stamp}.dump.part"; then
        mv "/backups/db-${stamp}.dump.part" "/backups/db-${stamp}.dump"
        echo "Zaxira tayyor: db-${stamp}.dump"
    else
        echo "XATO: baza zaxirasi olinmadi" >&2
    fi
    if [ -d /media ]; then
        tar -czf "/backups/media-${stamp}.tar.gz" -C /media . || echo "XATO: media arxivi olinmadi" >&2
    fi
    # Eski zaxiralarni aylantirish (rotation)
    find /backups -maxdepth 1 -type f \( -name 'db-*.dump*' -o -name 'media-*.tar.gz' \) \
        -mtime "+$((KEEP_DAYS - 1))" -delete
    wait_s="$(seconds_until_next)"
    echo "Keyingi zaxira: $(date -d "@$(( $(date +%s) + wait_s ))" '+%Y-%m-%d %H:%M %Z')"
    sleep "${wait_s}"
done
