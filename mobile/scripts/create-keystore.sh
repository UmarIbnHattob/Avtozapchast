#!/usr/bin/env bash
# Android ilovalar uchun imzo kaliti (keystore) yaratish — BIR MARTA, loyiha egasining kompyuterida.
#
#   bash mobile/scripts/create-keystore.sh                 # standart: ~/autozapchast-keys/autozapchast-release.jks
#   bash mobile/scripts/create-keystore.sh /yo'l/kalit.jks  # boshqa joyga
#
# Kerak: Java JDK (keytool). Windows'da — "Git Bash" ichida ishga tushiring (JDK ning bin papkasi PATH da bo'lsin).
#
# Natija: kalit fayli (repozitoriy TASHQARISIDA), SHA-256 barmoq izi (.env → MOBILE_ANDROID_SHA256_FINGERPRINTS)
# va GitHub secrets uchun qiymatlar (ANDROID_KEYSTORE_BASE64, ANDROID_KEYSTORE_PASSWORD, ANDROID_KEY_ALIAS,
# ANDROID_KEY_PASSWORD).
#
# MUHIM: kalit faylini va parolni zaxiralang (fleshka + parollar menejeri). Kalit yo'qolsa, yangi versiyani eski
# ilova ustiga o'rnatib bo'lmaydi — har bir mijoz ilovani o'chirib, qaytadan o'rnatishi kerak bo'ladi.
#
# Parolni so'ramasdan (masalan, sinov uchun): KEYSTORE_PASSWORD muhit o'zgaruvchisi.
set -euo pipefail

ALIAS="${ANDROID_KEY_ALIAS:-autozapchast}"
DEFAULT_OUT="${HOME}/autozapchast-keys/autozapchast-release.jks"
OUT="${1:-$DEFAULT_OUT}"
DNAME="${KEYSTORE_DNAME:-CN=Autozapchast, O=Autozapchast, L=Tashkent, C=UZ}"

say() { printf '%s\n' "$*"; }
die() { printf 'XATO: %s\n' "$*" >&2; exit 1; }

command -v keytool >/dev/null 2>&1 || die "keytool topilmadi. Java JDK o'rnating (masalan, https://adoptium.net — Temurin 21) va qayta urinib ko'ring."

# Kalit repozitoriy ichida yaratilmasin (tasodifan commit qilinmasin)
out_dir="$(dirname "$OUT")"
mkdir -p "$out_dir"
out_dir_abs="$(cd "$out_dir" && pwd -P)"
OUT="${out_dir_abs}/$(basename "$OUT")"
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
case "$OUT" in
  "$repo_root"/*) die "kalitni repozitoriy ichida yaratmang ($OUT). Boshqa papkani ko'rsating, masalan: $DEFAULT_OUT" ;;
esac
git_root="$(cd "$out_dir_abs" && git rev-parse --show-toplevel 2>/dev/null || true)"
[ -z "$git_root" ] || die "$out_dir_abs — git repozitoriy ichida ($git_root). Kalitni repozitoriydan tashqarida saqlang."

[ ! -e "$OUT" ] || die "$OUT allaqachon bor — ustidan yozilmaydi (eski kalit yo'qolsa, ilovalarni yangilab bo'lmaydi)."

if [ -n "${KEYSTORE_PASSWORD:-}" ]; then
  PASS="$KEYSTORE_PASSWORD"
else
  say "Kalit paroli (kamida 8 belgi; ekranda ko'rinmaydi):"
  read -r -s PASS; echo
  say "Parolni qayta kiriting:"
  read -r -s PASS2; echo
  [ "$PASS" = "$PASS2" ] || die "parollar mos kelmadi."
fi
[ "${#PASS}" -ge 8 ] || die "parol juda qisqa (kamida 8 belgi)."
export AZ_KEYSTORE_PASS="$PASS"

umask 077
# PKCS12: kalit paroli = ombor paroli (ANDROID_KEYSTORE_PASSWORD va ANDROID_KEY_PASSWORD bir xil)
keytool -genkeypair -v \
  -keystore "$OUT" -storetype PKCS12 -alias "$ALIAS" \
  -keyalg RSA -keysize 4096 -validity 10000 \
  -dname "$DNAME" \
  -storepass:env AZ_KEYSTORE_PASS -keypass:env AZ_KEYSTORE_PASS >/dev/null 2>&1 \
  || die "keytool kalitni yarata olmadi."
chmod 600 "$OUT"

FINGERPRINT="$(keytool -list -v -keystore "$OUT" -alias "$ALIAS" -storepass:env AZ_KEYSTORE_PASS 2>/dev/null \
  | sed -n 's/^[[:space:]]*SHA256:[[:space:]]*//p' | head -n1)"
[ -n "$FINGERPRINT" ] || die "SHA-256 barmoq izini o'qib bo'lmadi."
BASE64="$(base64 < "$OUT" | tr -d '\n\r')"
unset AZ_KEYSTORE_PASS

cat <<EOF

========================================================================
Kalit yaratildi: $OUT
Alias:          $ALIAS

1) SHA-256 barmoq izi — serverdagi .env ga (Android App Links uchun):

   MOBILE_ANDROID_SHA256_FINGERPRINTS=$FINGERPRINT

2) GitHub → repozitoriy → Settings → Secrets and variables → Actions → New repository secret:

   ANDROID_KEY_ALIAS          = $ALIAS
   ANDROID_KEYSTORE_PASSWORD  = (siz kiritgan parol)
   ANDROID_KEY_PASSWORD       = (o'sha parol)
   ANDROID_KEYSTORE_BASE64    = quyidagi uzun qator (boshidan oxirigacha, bo'sh joysiz):

$BASE64

   GitHub CLI bilan (qatorni nusxalamasdan):
   base64 < "$OUT" | tr -d '\\n' | gh secret set ANDROID_KEYSTORE_BASE64

3) ZAXIRALANG: $OUT faylini va parolni kamida ikki joyda saqlang (fleshka, parollar menejeri).
   Kalit yo'qolsa — yangi versiyalarni eski ilova ustiga o'rnatib bo'lmaydi, mijozlar ilovani
   o'chirib, qaytadan o'rnatishi kerak bo'ladi. Faylni hech kimga bermang va repozitoriyga qo'shmang.
========================================================================
EOF
