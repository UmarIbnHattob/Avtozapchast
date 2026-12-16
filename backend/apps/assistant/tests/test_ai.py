"""AI qatlami: provayder klienti (HTTP almashtirilgan — tarmoqqa murojaat yo'q), byudjet, kesh, jurnal, o'chiq rejim."""

import io
import json
import socket
from decimal import Decimal
from urllib.error import HTTPError, URLError

import pytest

from apps.assistant import providers, services
from apps.assistant.conf import get_config
from apps.assistant.models import AITask, AIUsage
from apps.assistant.providers import (
    OpenAICompatibleClient, ProviderBadResponse, ProviderHTTPError, ProviderRateLimited, ProviderTimeout,
    parse_json_content,
)

pytestmark = pytest.mark.django_db

# Qoidalar uchun qiyin xabar (raqam yo'q, narx yo'q) — AI chaqirilishi kerak bo'lgan holat
HARD_TEXT = "амортизатор перед левый оригинал есть, восемьдесят пять долларов, отправка неделя, номер 48510 60320"


class FakeResponse:
    def __init__(self, payload):
        self._raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def chat_payload(content, prompt_tokens=400, completion_tokens=120, model="test-model"):
    return {
        "model": model,
        "choices": [{"message": {"role": "assistant", "content": content}}],
        "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens},
    }


GOOD_ITEMS = {"items": [{
    "part_number": "48510 60320", "brand": "toyota", "price": 85, "currency": "USD", "quantity": None,
    "lead_time_min": 7, "lead_time_max": 7, "condition": "original", "country": None, "note": None,
}]}


class Recorder:
    """`urlopen` o'rniga: navbatdagi javoblarni qaytaradi va so'rovlarni yozib boradi."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, request, timeout=None):
        self.requests.append({"url": request.full_url, "body": json.loads(request.data), "timeout": timeout,
                              "headers": dict(request.header_items())})
        item = self.responses.pop(0)
        if isinstance(item, BaseException):
            raise item
        return FakeResponse(item)


@pytest.fixture
def no_network(monkeypatch):
    """Har qanday haqiqiy HTTP chaqiruvi testni yiqitadi."""

    def fail(*args, **kwargs):
        raise AssertionError("network call in test")

    monkeypatch.setattr(providers, "urlopen", fail)


@pytest.fixture
def ai_on(settings):
    settings.AI_ENABLED = "1"
    settings.AI_BASE_URL = "https://api.example-ai.test/v1/"
    settings.AI_API_KEY = "sk-test"
    settings.AI_MODEL = "test-model"
    settings.AI_TIMEOUT = "5"
    settings.AI_MONTHLY_BUDGET_USD = "5"
    settings.AI_DAILY_LIMIT = "300"
    settings.AI_PRICE_INPUT_PER_M = "0.10"
    settings.AI_PRICE_OUTPUT_PER_M = "0.50"
    settings.AI_CACHE_DAYS = "30"
    return settings


def http_error(code, body=b"{}"):
    return HTTPError("https://api.example-ai.test/v1/chat/completions", code, "err", {}, io.BytesIO(body))


# --- Sozlamalar ------------------------------------------------------------------------------------


def test_config_defaults_disabled(settings, monkeypatch):
    for name in ("AI_ENABLED", "AI_BASE_URL", "AI_API_KEY", "AI_MODEL", "AI_MONTHLY_BUDGET_USD"):
        monkeypatch.delenv(name, raising=False)
        if hasattr(settings, name):
            delattr(settings, name)
    config = get_config()
    assert config.enabled is False and config.is_configured is False
    assert config.monthly_budget_usd == Decimal("5")
    assert config.daily_limit == 300


def test_config_from_env(monkeypatch, settings):
    monkeypatch.setenv("AI_ENABLED", "true")
    monkeypatch.setenv("AI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
    monkeypatch.setenv("AI_API_KEY", "key")
    monkeypatch.setenv("AI_MODEL", "gemini-2.5-flash-lite")
    monkeypatch.setenv("AI_TIMEOUT", "bad")
    config = get_config()
    assert config.is_configured
    assert config.provider == "generativelanguage.googleapis.com"
    assert config.base_url.endswith("/openai")
    assert config.timeout == 15.0
    assert config.estimate_cost(1_000_000, 0) == Decimal(0)


def test_estimate_cost(ai_on):
    assert get_config().estimate_cost(2_000_000, 500_000) == Decimal("0.450000")


# --- Provayder klienti ------------------------------------------------------------------------------


def client():
    return OpenAICompatibleClient("https://api.example-ai.test/v1", "sk-test", "test-model", timeout=3)


def test_client_success_sends_json_schema(monkeypatch):
    recorder = Recorder(chat_payload(json.dumps(GOOD_ITEMS)))
    monkeypatch.setattr(providers, "urlopen", recorder)
    result = client().chat_json("system", "user text", services.SUPPLIER_SCHEMA, schema_name="supplier_parse")
    assert result.data == GOOD_ITEMS
    assert (result.input_tokens, result.output_tokens) == (400, 120)
    sent = recorder.requests[0]
    assert sent["url"] == "https://api.example-ai.test/v1/chat/completions"
    assert sent["timeout"] == 3
    assert sent["headers"]["Authorization"] == "Bearer sk-test"
    assert sent["body"]["temperature"] == 0
    assert sent["body"]["response_format"]["type"] == "json_schema"
    assert sent["body"]["response_format"]["json_schema"]["strict"] is True
    assert sent["body"]["messages"][1] == {"role": "user", "content": "user text"}


def test_client_falls_back_to_json_object_on_400(monkeypatch):
    recorder = Recorder(http_error(400, b'{"error": "response_format not supported"}'),
                        chat_payload("```json\n" + json.dumps(GOOD_ITEMS) + "\n```"))
    monkeypatch.setattr(providers, "urlopen", recorder)
    result = client().chat_json("s", "u", {"type": "object"})
    assert result.data == GOOD_ITEMS
    assert recorder.requests[1]["body"]["response_format"] == {"type": "json_object"}


def test_client_malformed_json(monkeypatch):
    monkeypatch.setattr(providers, "urlopen", Recorder(chat_payload("Sorry, I cannot help with that")))
    with pytest.raises(ProviderBadResponse) as exc:
        client().chat_json("s", "u", {})
    assert (exc.value.input_tokens, exc.value.output_tokens) == (400, 120)


def test_client_non_json_body(monkeypatch):
    monkeypatch.setattr(providers, "urlopen", Recorder(b"<html>gateway</html>"))
    with pytest.raises(ProviderBadResponse):
        client().chat_json("s", "u", {})


def test_client_timeout(monkeypatch):
    monkeypatch.setattr(providers, "urlopen", Recorder(socket.timeout("timed out")))
    with pytest.raises(ProviderTimeout):
        client().chat_json("s", "u", {})
    monkeypatch.setattr(providers, "urlopen", Recorder(URLError(TimeoutError("timed out"))))
    with pytest.raises(ProviderTimeout):
        client().chat_json("s", "u", {})


def test_client_rate_limited(monkeypatch):
    monkeypatch.setattr(providers, "urlopen", Recorder(http_error(429)))
    with pytest.raises(ProviderRateLimited):
        client().chat_json("s", "u", {})


def test_client_server_error(monkeypatch):
    monkeypatch.setattr(providers, "urlopen", Recorder(http_error(503)))
    with pytest.raises(ProviderHTTPError) as exc:
        client().chat_json("s", "u", {})
    assert exc.value.status == 503


def test_parse_json_content():
    assert parse_json_content('{"a": 1}') == {"a": 1}
    assert parse_json_content('Here: {"a": 1} done') == {"a": 1}
    assert parse_json_content("[1, 2]") is None
    assert parse_json_content(None) is None


# --- Servis: qoidalar → AI ---------------------------------------------------------------------------


def test_disabled_mode_never_calls_http(no_network, settings):
    settings.AI_ENABLED = "0"
    settings.AI_BASE_URL = "https://api.example-ai.test/v1"
    settings.AI_API_KEY = "sk"
    settings.AI_MODEL = "m"
    outcome = services.parse_message(HARD_TEXT)
    assert outcome.source == "rules" and outcome.ai_error == ""
    assert AIUsage.objects.count() == 0


def test_enabled_but_not_configured_never_calls_http(no_network, settings):
    settings.AI_ENABLED = "1"
    settings.AI_API_KEY = ""
    outcome = services.parse_message(HARD_TEXT)
    assert outcome.source == "rules"


def test_confident_rules_skip_ai(no_network, ai_on):
    outcome = services.parse_message("48510-60320 Toyota 85$ 7-10 days")
    assert outcome.source == "rules"
    assert outcome.candidates[0].price == Decimal("85")
    assert AIUsage.objects.count() == 0


def test_ai_used_when_rules_are_weak_and_usage_logged(monkeypatch, ai_on):
    recorder = Recorder(chat_payload(json.dumps(GOOD_ITEMS)))
    monkeypatch.setattr(providers, "urlopen", recorder)
    outcome = services.parse_message(HARD_TEXT)
    assert outcome.source == "ai"
    cand = outcome.candidates[0]
    assert (cand.part_number, cand.brand, cand.price, cand.currency) == ("48510 60320", "Toyota", Decimal(85), "USD")
    assert (cand.lead_time_min, cand.kind) == (7, "original")
    usage = AIUsage.objects.get()
    assert usage.success and usage.task == AITask.SUPPLIER_PARSE
    assert (usage.input_tokens, usage.output_tokens) == (400, 120)
    assert usage.estimated_cost_usd == Decimal("0.000100")  # 400×0.10/1M + 120×0.50/1M
    assert usage.provider == "api.example-ai.test" and usage.model == "test-model"


def test_personal_data_is_never_sent(monkeypatch, ai_on, inquiry):
    recorder = Recorder(chat_payload(json.dumps(GOOD_ITEMS)))
    monkeypatch.setattr(providers, "urlopen", recorder)
    text = (
        "Alisher +998 90 123 45 67, karta 8600 1234 5678 9012, @ali_buyer, ali@mail.uz, "
        "VIN JTMHV05J604123456\n" + HARD_TEXT
    )
    customer = inquiry.customer
    services.parse_message(text, known_values=[customer.name, customer.phone, inquiry.vin])
    sent = json.dumps(recorder.requests[0]["body"], ensure_ascii=False)
    for secret in ("Alisher", "123 45 67", "8600", "ali_buyer", "ali@mail.uz", "JTMHV05J604123456"):
        assert secret not in sent
    assert "48510 60320" in sent


def test_cache_prevents_repeat_calls(monkeypatch, ai_on):
    recorder = Recorder(chat_payload(json.dumps(GOOD_ITEMS)))
    monkeypatch.setattr(providers, "urlopen", recorder)
    first = services.parse_message(HARD_TEXT)
    second = services.parse_message("  " + HARD_TEXT.upper() + "  ")  # normallashtirilgan matn bir xil
    assert first.source == "ai" and second.source == "cache"
    assert len(recorder.requests) == 1
    assert AIUsage.objects.count() == 1
    assert second.candidates[0].price == Decimal(85)


@pytest.mark.parametrize("failure, code", [
    (socket.timeout("timed out"), "timeout"),
    (http_error(429), "rate_limited"),
    (http_error(500), "http_error"),
])
def test_provider_errors_fall_back_to_rules(monkeypatch, ai_on, failure, code):
    monkeypatch.setattr(providers, "urlopen", Recorder(failure))
    outcome = services.parse_message(HARD_TEXT)
    assert outcome.source == "rules"
    assert outcome.ai_error == code
    usage = AIUsage.objects.get()
    assert not usage.success and usage.error.startswith(code)


def test_malformed_json_falls_back_and_counts_tokens(monkeypatch, ai_on):
    monkeypatch.setattr(providers, "urlopen", Recorder(chat_payload("not json at all")))
    outcome = services.parse_message(HARD_TEXT)
    assert outcome.source == "rules" and outcome.ai_error == "bad_response"
    usage = AIUsage.objects.get()
    assert not usage.success and usage.estimated_cost_usd > 0  # tokenlar baribir sarflangan


def test_invalid_structure_falls_back(monkeypatch, ai_on):
    bad = {"items": [{"part_number": "99999-INVENTED", "price": -5, "currency": "XXX"}]}
    monkeypatch.setattr(providers, "urlopen", Recorder(chat_payload(json.dumps(bad))))
    outcome = services.parse_message(HARD_TEXT)
    assert outcome.source == "rules" and outcome.ai_error == "invalid"
    assert AIUsage.objects.get().error.startswith("invalid")


def test_budget_cap_blocks_calls(no_network, ai_on):
    AIUsage.objects.create(task=AITask.SUPPLIER_PARSE, model="m", estimated_cost_usd=Decimal("5.000001"),
                           success=True)
    outcome = services.parse_message(HARD_TEXT)
    assert outcome.source == "rules" and outcome.ai_error == "budget"
    assert AIUsage.objects.count() == 1
    assert services.ai_status()["budget_exceeded"] is True


def test_budget_counts_only_current_month(monkeypatch, ai_on):
    import datetime as dt

    from django.utils import timezone

    old = timezone.localdate().replace(day=1) - dt.timedelta(days=1)
    AIUsage.objects.create(task=AITask.SUPPLIER_PARSE, date=old, estimated_cost_usd=Decimal("50"), success=True)
    monkeypatch.setattr(providers, "urlopen", Recorder(chat_payload(json.dumps(GOOD_ITEMS))))
    assert services.parse_message(HARD_TEXT).source == "ai"


def test_daily_limit(no_network, ai_on):
    ai_on.AI_DAILY_LIMIT = "2"
    for _ in range(2):
        AIUsage.objects.create(task=AITask.SUPPLIER_PARSE, success=True)
    outcome = services.parse_message(HARD_TEXT)
    assert outcome.ai_error == "daily_limit"


def test_validation_drops_invented_numbers():
    data = {"items": [
        {"part_number": "48510-60320", "price": "85.5", "currency": "usd", "condition": "analog",
         "lead_time_min": 10, "lead_time_max": 7, "country": "ae", "brand": "kayaba", "note": "x" * 300},
        {"part_number": "11111-22222", "price": 10, "currency": "USD"},
        {"part_number": None, "price": None},
        "garbage",
    ]}
    result = services.validate_supplier_items(data, "48510-60320 ...")
    assert len(result) == 2
    first, second = result
    assert (first.part_number, first.price, first.currency, first.kind) == ("48510-60320", Decimal("85.5"), "USD",
                                                                          "analog")
    assert (first.lead_time_min, first.lead_time_max, first.country, first.brand) == (7, 10, "AE", "KYB")
    assert len(first.notes[0]) == 120
    assert second.part_number == "" and second.suspicious
    assert services.validate_supplier_items({"items": "x"}, "") is None
    assert services.validate_supplier_items([], "") is None


def test_normalize_task_uses_ai_only_when_rules_find_nothing(monkeypatch, ai_on):
    recorder = Recorder(chat_payload(json.dumps({"concepts": ["radiator", "nonsense"], "terms": ["радиатор", "x1"]})))
    monkeypatch.setattr(providers, "urlopen", recorder)
    known = services.normalize_description("амортизатор", allow_ai=True)
    assert [c["key"] for c in known.concepts] == ["amortizator"]
    assert recorder.requests == []
    unknown = services.normalize_description("sovutgich qurilmasi +998901234567", allow_ai=True)
    assert [c["key"] for c in unknown.concepts] == ["radiator"]
    assert "радиатор" in unknown.search_terms
    assert "998901234567" not in json.dumps(recorder.requests[0]["body"])
    assert AIUsage.objects.get().task == AITask.PART_NORMALIZE


def test_ai_status_disabled(settings):
    settings.AI_ENABLED = "0"
    status = services.ai_status()
    assert status["enabled"] is False and status["configured"] is False
    assert status["spent"] == 0 and status["calls"] == 0
