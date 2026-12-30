"""Provider-neutral planning. The live provider can never write a booking."""

from pathlib import Path

import httpx

from voxpilot.language import parse

from .contracts import CalendarIntent, Intent
from .resilience import ProviderBusy, ProviderGate


class ProviderUnavailable(Exception):
    pass


class Rules:
    def interpret(self, text):
        c = parse(text)
        return Intent(
            intent=c.action, language=c.lang, slot=c.slot, needs_clarification=c.action == "unknown"
        )


class Groq:
    URL = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(self, key, model, transport=None):
        self.key, self.model, self.transport = key, model, transport
        self.gate = ProviderGate()
        self.prompt = (Path(__file__).parent / "prompts" / "intent.txt").read_text(encoding="utf-8")

    def interpret(self, text):
        return self._interpret(text, self.prompt, Intent)

    def interpret_service(self, text):
        prompt = (Path(__file__).parent / "prompts" / "service_intent.txt").read_text(
            encoding="utf-8"
        )
        return self._interpret(text, prompt, CalendarIntent)

    def _interpret(self, text, prompt, contract):
        try:
            return self.gate.run(lambda: self._request(text, prompt, contract))
        except ProviderBusy:
            raise ProviderUnavailable("Provider temporarily unavailable; clarify locally.") from None

    def _request(self, text, prompt, contract):
        try:
            with httpx.Client(timeout=12, transport=self.transport, follow_redirects=False) as c:
                r = c.post(
                    self.URL,
                    headers={"Authorization": f"Bearer {self.key}"},
                    json={
                        "model": self.model,
                        "messages": [
                            {"role": "system", "content": prompt},
                            {"role": "user", "content": text},
                        ],
                        "temperature": 0,
                        "max_completion_tokens": 768,
                        **(
                            {"reasoning_effort": "low", "include_reasoning": False}
                            if self.model.startswith("openai/gpt-oss-")
                            else {}
                        ),
                        "response_format": {"type": "json_object"},
                    },
                )
                r.raise_for_status()
                value = r.json()["choices"][0]["message"]["content"]
                return contract.model_validate_json(value)
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
            raise ProviderUnavailable("Intent provider unavailable or malformed.") from None
