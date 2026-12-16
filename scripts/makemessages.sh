#!/usr/bin/env bash
# Tarjima satrlarini yig'ish (repozitoriy ildizidan ishga tushiring: bash scripts/makemessages.sh).
# Diqqat: "--ignore=mobile" yozmang — u backend/apps/mobile va templates/mobile ni ham chiqarib tashlaydi.
set -euo pipefail
cd "$(dirname "$0")/.."
python backend/manage.py makemessages -l uz -l uz_Cyrl -l ru -l en -e html,py,txt \
  --ignore=docs --ignore=design --ignore=scripts --ignore=backups \
  --ignore='mobile/customer/*' --ignore='mobile/manager/*' --ignore='mobile/shared/*' \
  --ignore='mobile/scripts/*' --ignore='*/node_modules/*' \
  --ignore='backend/staticfiles/*' --ignore='backend/media/*' --ignore='backend/private_media/*' \
  --no-obsolete
python backend/manage.py compilemessages
