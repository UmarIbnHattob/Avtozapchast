"""autozapchast.uz — Django sozlamalari.

Maxfiy qiymatlar faqat `.env` faylidan o'qiladi (namuna: `.env.example`).
Biznes qoidalari (oldindan to'lov foizlari, komissiya, muddatlar) bu yerda emas —
ular bazadagi `core.BusinessSettings` yozuvida saqlanadi va admin panelda o'zgartiriladi.
"""

import sys
from pathlib import Path

import django.conf.locale
import environ
from celery.schedules import crontab
from django.core.exceptions import ImproperlyConfigured
from django.utils.translation import gettext_lazy as _

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/
REPO_DIR = BASE_DIR.parent

env = environ.Env()
environ.Env.read_env(REPO_DIR / ".env", overwrite=False)

SECRET_KEY = env("DJANGO_SECRET_KEY", default="dev-insecure-key-change-me")
DEBUG = env.bool("DJANGO_DEBUG", default=False)

# Production'da (DEBUG=0) hammaga ma'lum yoki qisqa kalit bilan ishga tushmaymiz — sessiya va CSRF
# imzolarini soxtalashtirish mumkin bo'lardi. Testlar (pytest) bundan mustasno.
INSECURE_SECRET_KEYS = {"", "change-me", "dev-insecure-key-change-me", "build-only", "dummy"}
if (
    not DEBUG
    and "pytest" not in sys.modules
    and (SECRET_KEY in INSECURE_SECRET_KEYS or SECRET_KEY.startswith("change-me") or len(SECRET_KEY) < 32)
):
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY .env da o'rnatilmagan yoki xavfsiz emas (kamida 32 belgi, tasodifiy). "
        "Yaratish: python -c \"import secrets; print(secrets.token_urlsafe(50))\""
    )

SITE_DOMAIN = env("SITE_DOMAIN", default="autozapchast.uz")
ALLOWED_HOSTS = env.list(
    "DJANGO_ALLOWED_HOSTS", default=[SITE_DOMAIN, f"www.{SITE_DOMAIN}"]
)
CSRF_TRUSTED_ORIGINS = env.list(
    "DJANGO_CSRF_TRUSTED_ORIGINS",
    default=[f"https://{SITE_DOMAIN}", f"https://www.{SITE_DOMAIN}"],
)
# Saytning to'liq manzili — xabarlardagi havolalar uchun (masalan, https://autozapchast.uz)
SITE_URL = env("SITE_URL", default=f"https://{SITE_DOMAIN}").rstrip("/")

INSTALLED_APPS = [
    # modeltranslation admin'dan oldin bo'lishi shart
    "modeltranslation",
    "apps.core.admin_config.PanelAdminConfig",  # django.contrib.admin — menejer paneli ichida (core/admin_site.py)
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "whitenoise.runserver_nostatic",
    "django.contrib.staticfiles",
    "django.contrib.sitemaps",
    "django.contrib.humanize",
    "django.contrib.postgres",
    # loyiha ilovalari
    "apps.core",
    "apps.accounts",
    "apps.vehicles",
    "apps.catalog",
    "apps.suppliers",
    "apps.customers",
    "apps.inquiries",
    "apps.orders",
    "apps.notifications",
    "apps.pages",
    "apps.manager",
    "apps.mobile",
    "apps.telegram_app",
    "apps.assistant",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    # Mini App (Telegram Web iframe): sessiya/CSRF cookie'lari SameSite=None — Session/Csrf dan oldin turishi shart
    "apps.telegram_app.middleware.MiniAppCookieMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # CSP frame-ancestors: mijoz sahifalari faqat Telegram iframe'ida; /manager/ va /admin/ — DENY
    "apps.telegram_app.middleware.FrameAncestorsMiddleware",
    "apps.customers.middleware.CustomerMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "django.template.context_processors.i18n",
                "apps.core.context_processors.site",
                "apps.mobile.context_processors.mobile",
                "apps.telegram_app.context_processors.mini_app",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": env.db(
        "DATABASE_URL", default="postgres://zapchast:zapchast@localhost:5432/zapchast"
    )
}
# Ulanish so'rovlar orasida saqlanadi (qayta ulanish ~5–20 ms); uzilgan bo'lsa Django o'zi qayta ulanadi
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=600)
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
# Bir nechta test jarayoni parallel ishlashi uchun test bazasi nomini o'zgartirish mumkin
DATABASES["default"]["TEST"] = {"NAME": env("TEST_DB_NAME", default="test_zapchast")}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.User"
LOGIN_URL = "manager:login"
LOGIN_REDIRECT_URL = "manager:dashboard"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Tillar -------------------------------------------------------------------
# O'zbek kirill alifbosi Django'da standart til emas — LANG_INFO ga qo'shamiz.
django.conf.locale.LANG_INFO.update(
    {
        "uz-cyrl": {
            "bidi": False,
            "code": "uz-cyrl",
            "name": "Uzbek (Cyrillic)",
            "name_local": "Ўзбекча",
        },
    }
)
django.conf.locale.LANG_INFO["uz"]["name_local"] = "O‘zbekcha"

LANGUAGE_CODE = "uz"
LANGUAGES = [
    ("uz", _("Uzbek (Latin)")),
    ("uz-cyrl", _("Uzbek (Cyrillic)")),
    ("ru", _("Russian")),
    ("en", _("English")),
]
# Til almashtirgichda ko'rsatiladigan qisqa nomlar
LANGUAGE_SHORT_NAMES = {"uz": "O‘z", "uz-cyrl": "Ўз", "ru": "Ру", "en": "En"}
LOCALE_PATHS = [BASE_DIR / "locale"]
MODELTRANSLATION_DEFAULT_LANGUAGE = "uz"
MODELTRANSLATION_LANGUAGES = ("uz", "uz-cyrl", "ru", "en")
MODELTRANSLATION_FALLBACK_LANGUAGES = {"default": ("uz", "ru", "en"), "uz-cyrl": ("uz", "ru")}

TIME_ZONE = "Asia/Tashkent"
USE_I18N = True
USE_TZ = True

# --- Statik va media fayllar -------------------------------------------------------
STATIC_URL = "/static/"
STATIC_ROOT = env("STATIC_ROOT", default=str(BASE_DIR / "staticfiles"))
STATICFILES_DIRS = [BASE_DIR / "static"]

MEDIA_URL = "/media/"
MEDIA_ROOT = env("MEDIA_ROOT", default=str(BASE_DIR / "media"))
# Mijozlarning rasmlari (texpasport, eski qism) ochiq /media/ orqali berilmaydi —
# faqat menejer kirgan holda maxsus ko'rinish orqali ko'rsatiladi.
PRIVATE_MEDIA_ROOT = env("PRIVATE_MEDIA_ROOT", default=str(BASE_DIR / "private_media"))

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "private": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
        "OPTIONS": {"location": PRIVATE_MEDIA_ROOT, "base_url": None},
    },
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG
            else "apps.core.storage.MinifiedManifestStaticFilesStorage"
        )
    },
}

# --- Mobil ilova (PWA + Capacitor native ilovalar) ------------------------------------
# Native ilova WebView'i User-Agent oxiriga shu belgini qo'shadi (mobile/capacitor.config.ts → appendUserAgent)
MOBILE_APP_UA_TOKEN = "AutozapchastApp/"
# Service worker keshini majburan yangilash uchun (sw.js shablonini o'zgartirganda oshiring)
MOBILE_SW_REVISION = 2
# Android App Links (/.well-known/assetlinks.json) — imzo kaliti SHA-256 barmoq izlari (vergul bilan):
# Google Play Console → Setup → App integrity → "App signing key certificate" + yuklash kaliti.
MOBILE_ANDROID_PACKAGE = env("MOBILE_ANDROID_PACKAGE", default="uz.autozapchast.app")
MOBILE_ANDROID_MANAGER_PACKAGE = env("MOBILE_ANDROID_MANAGER_PACKAGE", default="uz.autozapchast.manager")
MOBILE_ANDROID_SHA256_FINGERPRINTS = env.list("MOBILE_ANDROID_SHA256_FINGERPRINTS", default=[])
# iOS Universal Links (/.well-known/apple-app-site-association) — Apple Developer Team ID (10 belgi)
MOBILE_APPLE_TEAM_ID = env("MOBILE_APPLE_TEAM_ID", default="")
MOBILE_IOS_BUNDLE_ID = env("MOBILE_IOS_BUNDLE_ID", default="uz.autozapchast.app")
MOBILE_IOS_MANAGER_BUNDLE_ID = env("MOBILE_IOS_MANAGER_BUNDLE_ID", default="uz.autozapchast.manager")
# Saytdan yuklab olinadigan Android ilova (APK, do'konlarsiz): admin'da yuklanadigan faylning eng katta hajmi (MB).
# docker/caddy/site.caddy dagi request_body chegarasi bundan katta bo'lishi shart. Katta fayl Django'da vaqtinchalik faylga yoziladi
# (FILE_UPLOAD_MAX_MEMORY_SIZE dan katta yuklamalar xotiraga olinmaydi).
MOBILE_APK_MAX_MB = env.int("MOBILE_APK_MAX_MB", default=150)

# Yuklanadigan rasm cheklovlari
UPLOAD_MAX_IMAGE_MB = env.int("UPLOAD_MAX_IMAGE_MB", default=10)
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FILES = 30

# --- Kesh, sessiya ----------------------------------------------------------------
REDIS_URL = env("REDIS_URL", default="redis://localhost:6379/0")
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": env("CACHE_URL", default="redis://localhost:6379/1"),
    }
}
SESSION_ENGINE = "django.contrib.sessions.backends.db"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 60  # 60 kun

# --- Celery -------------------------------------------------------------------------
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default=REDIS_URL)
CELERY_RESULT_BACKEND = None
CELERY_TASK_IGNORE_RESULT = True
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_TASK_ALWAYS_EAGER", default=False)
CELERY_BEAT_SCHEDULE = {
    "purge-expired-customer-photos": {
        "task": "apps.notifications.tasks.purge_expired_photos",
        "schedule": crontab(hour=3, minute=17),
    },
    "expire-login-tokens": {
        "task": "apps.notifications.tasks.cleanup_login_tokens",
        "schedule": crontab(hour=4, minute=7),
    },
    "update-currency-rates": {
        "task": "apps.notifications.tasks.update_currency_rates",
        "schedule": crontab(hour=9, minute=23),
    },
    # Javobsiz so'rov, tasdiqlanmagan buyurtma/to'lov va javobsiz narxlar bo'yicha eslatmalar (vaqti — sozlamada)
    "send-reminders": {
        "task": "apps.notifications.tasks.send_reminders",
        "schedule": crontab(minute="*/10"),
    },
    # Har yili 1-dekabrda keyingi yilning sanasi o'zgarmas bayramlari qo'shiladi (hayitlar — admin qo'lda)
    "seed-next-year-holidays": {
        "task": "apps.notifications.tasks.seed_next_year_holidays",
        "schedule": crontab(month_of_year=12, day_of_month=1, hour=5, minute=11),
    },
}

# --- Telegram va SMS ---------------------------------------------------------------
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN", default="")
# "@bot", "https://t.me/bot" ko'rinishida yozilsa ham faqat foydalanuvchi nomi olinadi (havola buzilmasin)
TELEGRAM_BOT_USERNAME = (
    env("TELEGRAM_BOT_USERNAME", default="").strip().removeprefix("https://").removeprefix("http://")
    .removeprefix("t.me/").removeprefix("telegram.me/").strip("/").lstrip("@").strip()
)
# console — xabarlar faqat logga yoziladi (ishlab chiqish uchun); eskiz — Eskiz.uz orqali
SMS_BACKEND = env("SMS_BACKEND", default="console")
ESKIZ_EMAIL = env("ESKIZ_EMAIL", default="")
ESKIZ_PASSWORD = env("ESKIZ_PASSWORD", default="")
ESKIZ_FROM = env("ESKIZ_FROM", default="4546")
# Telegram Mini App: bot menyusi va "🛒 Ilovani ochish" tugmasi ochadigan manzil (faqat HTTPS domen; localhost emas)
MINI_APP_URL = env("MINI_APP_URL", default="") or SITE_URL + "/tg/"
# initData necha soniyagacha qabul qilinadi (auth_date dan; standart 24 soat)
TELEGRAM_INITDATA_MAX_AGE = env.int("TELEGRAM_INITDATA_MAX_AGE", default=60 * 60 * 24)

# --- Xavfsizlik (production) -----------------------------------------------------------
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env.bool("DJANGO_SECURE_SSL_REDIRECT", default=True)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = env.int("DJANGO_HSTS_SECONDS", default=60 * 60 * 24 * 30)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"
# Standart: DENY. Mijoz sahifalarida apps.telegram_app.middleware CSP frame-ancestors (faqat Telegram) qo'yadi
X_FRAME_OPTIONS = "DENY"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
    "loggers": {"django.db.backends": {"level": "WARNING"}},
}
