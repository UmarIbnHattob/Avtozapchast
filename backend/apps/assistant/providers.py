"""Provayderdan mustaqil AI klienti: OpenAI-mos Chat Completions API (`POST {base_url}/chat/completions`).

Bir xil kod bilan ishlaydi: OpenAI, Google Gemini (OpenAI-mos endpoint), DeepSeek, OpenRouter, Groq,
Cloudflare Workers AI (OpenAI-mos endpoint), Mistral, Qwen. Provayder faqat `.env` orqali tanlanadi (conf.py).
Tashqi kutubxona kerak emas — standart `urllib`. Testlarda `urlopen` almashtiriladi (tarmoqqa murojaat yo'q).

Javob strukturali JSON: avval `response_format: json_schema` (strict), provayder qo'llamasa (400) —
`json_object` rejimi bilan bir marta qayta urinish. Fikrlash rejimi ishlatilmaydi, `temperature=0`.
"""

import json
import socket
import time
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class ProviderError(Exception):
    """AI provayderi bilan har qanday muammo. `usage` — agar provayder token hisobini qaytargan bo'lsa."""

    code = "error"

    def __init__(self, message: str = "", *, input_tokens: int = 0, output_tokens: int = 0, latency_ms: int = 0):
        super().__init__(message or self.code)
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.latency_ms = latency_ms


class ProviderTimeout(ProviderError):
    code = "timeout"


class ProviderRateLimited(ProviderError):
    code = "rate_limited"


class ProviderHTTPError(ProviderError):
    code = "http_error"

    def __init__(self, message="", *, status: int = 0, **kwargs):
        super().__init__(message, **kwargs)
        self.status = status


class ProviderBadResponse(ProviderError):
    """Javob keldi (token sarflandi), lekin JSON yoki tuzilma noto'g'ri."""

    code = "bad_response"


@dataclass
class ChatResult:
    data: dict
    input_tokens: int
    output_tokens: int
    latency_ms: int
    model: str


class OpenAICompatibleClient:
    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 15.0):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    @property
    def endpoint(self) -> str:
        return f"{self.base_url}/chat/completions"

    def _post(self, payload: dict) -> tuple[dict, int]:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = Request(
            self.endpoint,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Authorization": f"Bearer {self.api_key}",
                "User-Agent": "zapchast-assistant/1.0",
            },
        )
        started = time.monotonic()
        try:
            with urlopen(request, timeout=self.timeout) as response:  # noqa: S310 — manzil faqat .env dan
                raw = response.read()
        except HTTPError as exc:
            latency = int((time.monotonic() - started) * 1000)
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "replace")[:200]
            except Exception:  # noqa: BLE001
                pass
            if exc.code == 429:
                raise ProviderRateLimited(f"429 {detail}", latency_ms=latency) from exc
            raise ProviderHTTPError(f"{exc.code} {detail}", status=exc.code, latency_ms=latency) from exc
        except (TimeoutError, socket.timeout) as exc:
            raise ProviderTimeout("timeout", latency_ms=int((time.monotonic() - started) * 1000)) from exc
        except URLError as exc:
            latency = int((time.monotonic() - started) * 1000)
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise ProviderTimeout("timeout", latency_ms=latency) from exc
            raise ProviderHTTPError(f"connection: {exc.reason}", latency_ms=latency) from exc
        latency = int((time.monotonic() - started) * 1000)
        try:
            return json.loads(raw.decode("utf-8")), latency
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProviderBadResponse("response is not JSON", latency_ms=latency) from exc

    def chat_json(self, system: str, user: str, schema: dict, *, schema_name: str = "result",
                  max_tokens: int = 600) -> ChatResult:
        """Bitta so'rov: tizim ko'rsatmasi + matn → JSON obyekt. Xatolar `ProviderError` sifatida."""
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0,
            "max_tokens": max_tokens,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": schema_name, "strict": True, "schema": schema},
            },
        }
        try:
            response, latency = self._post(payload)
        except ProviderHTTPError as exc:
            if exc.status != 400:
                raise
            # Provayder json_schema'ni qo'llamaydi — oddiy JSON rejimi (sxema ko'rsatmada bor)
            payload["response_format"] = {"type": "json_object"}
            response, latency = self._post(payload)
        usage = response.get("usage") or {} if isinstance(response, dict) else {}
        input_tokens = _int(usage.get("prompt_tokens"))
        output_tokens = _int(usage.get("completion_tokens"))
        try:
            content = response["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderBadResponse(
                "no choices", input_tokens=input_tokens, output_tokens=output_tokens, latency_ms=latency
            ) from exc
        data = parse_json_content(content)
        if data is None:
            raise ProviderBadResponse(
                "content is not a JSON object", input_tokens=input_tokens, output_tokens=output_tokens,
                latency_ms=latency,
            )
        return ChatResult(
            data=data, input_tokens=input_tokens, output_tokens=output_tokens, latency_ms=latency,
            model=str(response.get("model") or self.model),
        )


def _int(value) -> int:
    try:
        return max(int(value), 0)
    except (TypeError, ValueError):
        return 0


def parse_json_content(content) -> dict | None:
    """Model javobidan JSON obyekt: ba'zi modellar ```json ... ``` ichida qaytaradi."""
    if isinstance(content, dict):
        return content
    if not isinstance(content, str):
        return None
    text = content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None
