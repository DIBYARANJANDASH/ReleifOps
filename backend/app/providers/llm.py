"""LLM providers. A provider only turns text into text: it has no tools and no database."""

import json
import re
from typing import Any, Protocol

import httpx

from app.config import Settings


class LLMError(Exception):
    """The provider could not answer. Messages never contain report text or the key."""


class LLMTimeout(LLMError):
    pass


class LLM(Protocol):
    name: str

    def complete(self, system: str, user: str) -> str: ...


class _HttpLLM:
    name: str

    def __init__(
        self, api_key: str, model: str, timeout: float, transport: httpx.BaseTransport | None = None
    ) -> None:
        self._key = api_key
        self.model = model
        self._client = httpx.Client(timeout=timeout, transport=transport)

    def _post(self, url: str, headers: dict[str, str], body: dict[str, Any]) -> Any:
        try:
            response = self._client.post(url, headers=headers, json=body)
            response.raise_for_status()
            return response.json()
        except httpx.TimeoutException as error:
            raise LLMTimeout("the provider timed out") from error
        except httpx.HTTPStatusError as error:
            raise LLMError(f"provider returned HTTP {error.response.status_code}") from error
        except (httpx.HTTPError, ValueError) as error:
            raise LLMError(f"provider request failed: {type(error).__name__}") from error


class GeminiLLM(_HttpLLM):
    def complete(self, system: str, user: str) -> str:
        data = self._post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            {"x-goog-api-key": self._key},  # a header, so the key is not part of any URL
            {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {"responseMimeType": "application/json"},
            },
        )
        try:
            return "".join(p["text"] for p in data["candidates"][0]["content"]["parts"])
        except (KeyError, IndexError, TypeError) as error:
            raise LLMError("provider response had no text") from error


class OpenAILLM(_HttpLLM):
    def complete(self, system: str, user: str) -> str:
        data = self._post(
            "https://api.openai.com/v1/chat/completions",
            {"Authorization": f"Bearer {self._key}"},
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "response_format": {"type": "json_object"},
            },
        )
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise LLMError("provider response had no text") from error
        if not isinstance(content, str):
            raise LLMError("provider response had no text")
        return content


class FakeLLM:
    """Stands in for a model in tests and demos. English keyword matching, nothing more."""

    name = "fake:keywords"

    _TYPES = {
        "building_collapse": r"building.{0,20}collaps",
        "flood": r"flood|water (is )?rising",
        "fire": r"\bfire\b",
        "earthquake": r"earthquake|tremor",
        "landslide": r"landslide",
        "storm": r"storm|cyclone",
        "medical": r"injur|outbreak|medical emergency",
    }
    _NEEDS = {
        "drinking_water": r"drinking water",
        "food": r"\bfood\b",
        "medical_supplies": r"medicine|medical (supplies|kit)",
        "temporary_shelter": r"shelter|tent",
        "rescue_equipment": r"rescue|\bboats?\b",
    }

    def complete(self, system: str, user: str) -> str:
        data = json.loads(user)
        text = " ".join([data["report_text"], *data["evidence_texts"]]).lower()

        def first(patterns: dict[str, str]) -> str | None:
            return next((key for key, p in patterns.items() if re.search(p, text)), None)

        people = re.search(r"(\d[\d,]{0,6})\s*(people|persons|residents|villagers)", text)
        draft = {
            "incident_type": first(self._TYPES),
            "description": data["report_text"],
            "location_description": data["location_description"],
            "people_affected": int(people[1].replace(",", "")) if people else None,
            "urgency": first(
                {"life_threatening": r"trapped|drowning|life.threatening", "high": r"urgent"}
            ),
            "damage": first({"destroyed": r"destroyed|collapsed", "major": r"badly damaged"}),
            "access": first({"cut_off": r"cut off", "limited": r"road.{0,20}blocked"}),
            "needs": [{"resource_type": k} for k, p in self._NEEDS.items() if re.search(p, text)],
        }
        return json.dumps(draft)


def build_llm(settings: Settings) -> LLM:
    if settings.llm_provider == "fake":
        return FakeLLM()
    key = settings.llm_api_key.get_secret_value()
    if not key or not settings.llm_model:
        raise ValueError(
            "Set RELIEFOPS_LLM_API_KEY and RELIEFOPS_LLM_MODEL to use "
            f"the {settings.llm_provider} provider, or set the provider back to fake."
        )
    provider = GeminiLLM if settings.llm_provider == "gemini" else OpenAILLM
    llm = provider(key, settings.llm_model, settings.llm_timeout_seconds)
    llm.name = f"{settings.llm_provider}:{settings.llm_model}"
    return llm
