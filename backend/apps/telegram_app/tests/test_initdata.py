"""initData imzosini tekshirish (Telegram hujjatidagi algoritm)."""

import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import pytest

from apps.telegram_app.initdata import InitDataError, sign, validate_init_data

TOKEN = "123456:TEST-token"
USER = {"id": 5550001, "first_name": "Vali", "username": "vali", "language_code": "ru", "allows_write_to_pm": True}


def make_init_data(token=TOKEN, auth_date=None, user=None, extra=None, drop_hash=False):
    """Telegram mijozi yuboradigan initData satri (to'g'ri imzo bilan)."""
    pairs = {
        "query_id": "AAHdF6IQAAAAAN0XohDhrOrc",
        "user": json.dumps(user or USER, separators=(",", ":"), ensure_ascii=False),
        "auth_date": str(int(time.time()) if auth_date is None else auth_date),
        "signature": "c2lnbmF0dXJl",
    }
    pairs.update(extra or {})
    if not drop_hash:
        pairs["hash"] = sign(pairs, token)
    return urlencode(pairs)


def test_valid_init_data():
    data = validate_init_data(make_init_data(extra={"start_param": "catalog"}), TOKEN, 86400)
    assert data.user_id == USER["id"]
    assert data.language_code == "ru"
    assert data.username == "vali"
    assert data.start_param == "catalog"


def test_hash_matches_documented_algorithm():
    """Hujjatdagi formula bilan mustaqil hisoblangan imzo: secret = HMAC("WebAppData", token)."""
    init_data = make_init_data()
    pairs = dict(item.split("=", 1) for item in init_data.split("&"))
    from urllib.parse import unquote_plus

    pairs = {k: unquote_plus(v) for k, v in pairs.items()}
    received = pairs.pop("hash")
    check = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
    secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    assert hmac.new(secret, check.encode(), hashlib.sha256).hexdigest() == received


@pytest.mark.parametrize(
    "init_data, token, reason",
    [
        # Ma'lumot o'zgartirilgan (boshqa foydalanuvchi ID si) — imzo mos kelmaydi
        (make_init_data().replace("5550001", "5550002"), TOKEN, "bad_hash"),
        (make_init_data(drop_hash=True), TOKEN, "missing_hash"),
        (make_init_data(token="999:OTHER"), TOKEN, "bad_hash"),
        (make_init_data(), "", "no_token"),
        ("", TOKEN, "empty"),
        ("user=%7B&&&", TOKEN, "malformed"),
        (make_init_data() + "&auth_date=1", TOKEN, "duplicate_key"),
        ("x" * 9000, TOKEN, "too_long"),
    ],
)
def test_rejected_init_data(init_data, token, reason):
    with pytest.raises(InitDataError) as exc:
        validate_init_data(init_data, token, 86400)
    assert exc.value.reason == reason


def test_expired_and_future_auth_date():
    now = time.time()
    with pytest.raises(InitDataError) as exc:
        validate_init_data(make_init_data(auth_date=int(now) - 86401), TOKEN, 86400, now=now)
    assert exc.value.reason == "expired"
    # Chegaradagi qiymat qabul qilinadi
    assert validate_init_data(make_init_data(auth_date=int(now) - 86000), TOKEN, 86400, now=now)
    with pytest.raises(InitDataError) as exc:
        validate_init_data(make_init_data(auth_date=int(now) + 3600), TOKEN, 86400, now=now)
    assert exc.value.reason == "future"


def test_user_is_required():
    with pytest.raises(InitDataError) as exc:
        validate_init_data(make_init_data(user={"first_name": "No id"}), TOKEN, 86400)
    assert exc.value.reason == "bad_user"
    with pytest.raises(InitDataError) as exc:
        validate_init_data(make_init_data(user={"id": 7, "is_bot": True}), TOKEN, 86400)
    assert exc.value.reason == "bot_user"
