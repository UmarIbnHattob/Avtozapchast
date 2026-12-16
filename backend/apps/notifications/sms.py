"""SMS yuborish. Backend sozlamada tanlanadi: `console` (faqat log) yoki `eskiz` (Eskiz.uz).

⚠️ SMS provayder hali tanlanmagan. Eskiz.uz bilan ulanishdan oldin: shartnoma, jo'natuvchi nomi (from)
va SMS matn shablonlarini provayderda tasdiqlatish kerak; API manzillari provayder hujjatida qayta tekshirilsin.
"""

import json
import logging
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)


class SmsError(Exception):
    pass


class ConsoleBackend:
    def send(self, phone: str, text: str):
        logger.info("SMS → %s: %s", phone, text)
        return True


class EskizBackend:
    BASE = "https://notify.eskiz.uz/api"
    TOKEN_CACHE_KEY = "sms:eskiz:token"

    def _request(self, path, data: dict, token: str | None = None, method="POST"):
        body = urllib.parse.urlencode(data).encode()
        request = urllib.request.Request(f"{self.BASE}{path}", data=body, method=method)
        if token:
            request.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return json.loads(response.read().decode() or "{}")
        except urllib.error.HTTPError as exc:
            if exc.code == 401:
                cache.delete(self.TOKEN_CACHE_KEY)
            raise SmsError(f"Eskiz {exc.code}: {exc.read().decode()[:300]}") from exc
        except urllib.error.URLError as exc:
            raise SmsError(str(exc)) from exc

    def _token(self) -> str:
        token = cache.get(self.TOKEN_CACHE_KEY)
        if token:
            return token
        if not settings.ESKIZ_EMAIL or not settings.ESKIZ_PASSWORD:
            raise SmsError("ESKIZ_EMAIL / ESKIZ_PASSWORD sozlanmagan")
        data = self._request("/auth/login", {"email": settings.ESKIZ_EMAIL, "password": settings.ESKIZ_PASSWORD})
        token = (data.get("data") or {}).get("token")
        if not token:
            raise SmsError("Eskiz token olinmadi")
        cache.set(self.TOKEN_CACHE_KEY, token, 60 * 60 * 24 * 20)  # token 30 kun amal qiladi
        return token

    def send(self, phone: str, text: str):
        number = phone.lstrip("+")
        self._request(
            "/message/sms/send",
            {"mobile_phone": number, "message": text, "from": settings.ESKIZ_FROM},
            token=self._token(),
        )
        return True


def get_backend():
    if settings.SMS_BACKEND == "eskiz":
        return EskizBackend()
    return ConsoleBackend()


def send_sms(phone: str, text: str) -> bool:
    return get_backend().send(phone, text)


def is_configured() -> bool:
    return settings.SMS_BACKEND == "eskiz" and bool(settings.ESKIZ_EMAIL)
