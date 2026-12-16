#!/usr/bin/env bash
# Kunlik zaxira (docker-compose `backup` xizmati): baza (pg_dump custom format, siqilgan)
# va ochiq media fayllar arxivi ./backups papkasiga. BACKUP_KEEP_DAYS (standart 14) kundan eskilari o'chiriladi.
# Ulanish: PGHOST, PGUSER, PGPASSWORD, PGDATABASE muhit o'zgaruvchilari.
set -u

KEEP_DAYS="${BACKUP_KEEP_DAYS:-14}"
INTERVAL="${BACKUP_INTERVAL_SECONDS:-86400}"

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
    sleep "${INTERVAL}"
done
