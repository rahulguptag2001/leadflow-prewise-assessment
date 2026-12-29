from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from pydantic import ValidationError
from leadflow.models import EvidenceQualification
from leadflow.prompts import PROMPTS


class ExtractionError(RuntimeError):
    def __init__(self, reason: str, attempts: int = 0):
        super().__init__(reason)
        self.attempts = attempts


@dataclass(frozen=True)
class Extraction:
    data: EvidenceQualification
    model: str
    prompt_version: str
    input_tokens: int
    output_tokens: int
    attempts: int = 1


class Qualifier(Protocol):
    def qualify(self, message: str) -> Extraction: ...


def strict_schema() -> dict:
    # Strict Responses schemas require every field and prohibit extra properties.
    schema = EvidenceQualification.model_json_schema()
    schema["required"] = list(schema["properties"])
    schema["additionalProperties"] = False
    # Bounds are enforced locally by Pydantic, avoiding model-dependent
    # JSON Schema keyword restrictions.
    for field in schema["properties"].values():
        for key in ("minimum", "maximum", "default", "title"):
            field.pop(key, None)
    schema.pop("title", None)
    return schema


class OpenAIQualifier:
    def __init__(self, model: str, prompt_version: str = "v2-evidence",
                 timeout: float = 25, max_attempts: int = 3):
        self.key = os.getenv("OPENAI_API_KEY")
        if not self.key:
            raise ValueError("Set OPENAI_API_KEY in your local environment")
        if prompt_version not in PROMPTS:
            raise ValueError("Unknown prompt version")
        self.model, self.version = model, prompt_version
        self.timeout, self.max_attempts = timeout, max_attempts

    def _request(self, payload: dict) -> dict:
        request = Request("https://api.openai.com/v1/responses",
                          data=json.dumps(payload).encode(),
                          headers={"Authorization": f"Bearer {self.key}",
                                   "Content-Type": "application/json"},
                          method="POST")
        with urlopen(request, timeout=self.timeout) as response:
            return json.load(response)

    def qualify(self, message: str) -> Extraction:
        total_in = total_out = 0
        repair = ""
        last_reason = "unknown"
        for attempt in range(1, self.max_attempts + 1):
            payload = {"model": self.model, "instructions": PROMPTS[self.version] + repair,
                       "input": json.dumps({"untrusted_enquiry": message}, ensure_ascii=False),
                       "text": {"format": {"type": "json_schema", "name": "qualification",
                                           "schema": strict_schema(), "strict": True}},
                       "store": False, "max_output_tokens": 1600}
            try:
                response = self._request(payload)
                usage = response.get("usage") or {}
                total_in += usage.get("input_tokens", 0)
                total_out += usage.get("output_tokens", 0)
                texts = [part["text"] for item in response.get("output", [])
                         if item.get("type") == "message"
                         for part in item.get("content", []) if part.get("type") == "output_text"]
                if not texts:
                    reason = (response.get("incomplete_details") or {}).get("reason")
                    last_reason = "response_no_text" + (":" + reason if reason in {"max_output_tokens","content_filter"} else "")
                    raise ValueError("No output text")
                data = EvidenceQualification.model_validate_json("".join(texts))
                return Extraction(data, self.model, self.version, total_in, total_out, attempt)
            except (ValidationError, ValueError, KeyError, TypeError):
                if not last_reason.startswith("response_no_text"):
                    last_reason = "invalid_schema_output"
                repair = "\nYour earlier output was invalid. Return only schema-valid JSON with all fields; use null for unknown spans."
            except HTTPError as exc:
                # Preserve only status and a known code, never log API response bodies.
                try:
                    error = json.loads(exc.read()).get("error", {})
                    code = error.get("code")
                except (ValueError,AttributeError,OSError):
                    code = None
                allowed_codes = {"insufficient_quota","invalid_api_key","model_not_found","rate_limit_exceeded","invalid_json_schema","invalid_request_error"}
                last_reason = f"OpenAI HTTP {exc.code}" + (f" ({code})" if code in allowed_codes else "")
                if exc.code not in {408, 409, 429, 500, 502, 503, 504} or code=="insufficient_quota":
                    raise ExtractionError(last_reason, attempt) from None
            except (URLError, TimeoutError, OSError):
                last_reason = "network_or_timeout"
            if attempt < self.max_attempts:
                time.sleep(min(2 ** (attempt - 1), 4))
        raise ExtractionError(f"LLM extraction failed after retries: {last_reason}", self.max_attempts)
