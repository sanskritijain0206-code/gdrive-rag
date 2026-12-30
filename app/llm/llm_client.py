"""Sends a prompt to any LLM with an OpenAI-style chat API."""
import logging
import time

import httpx

logger = logging.getLogger(__name__)


class LLMError(Exception):
    """The LLM could not give an answer."""


class TemporaryLLMError(LLMError):
    """The LLM is busy or slow, so it is worth trying again."""


class LLMClient:
    def __init__(self, base_url: str, model: str, api_key: str, reasoning_effort: str = "",
                 fallback_model: str = "", transport=None):
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.api_key = api_key
        self.reasoning_effort = reasoning_effort
        # Try the main model first. If it is busy, use the backup model.
        backup = fallback_model or model
        self.models_to_try = [model, backup, backup]
        self._http = httpx.Client(timeout=httpx.Timeout(75, connect=15), transport=transport)

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def ask(self, system_prompt: str, user_prompt: str) -> str:
        last_error = None
        for attempt, model in enumerate(self.models_to_try):
            if attempt:
                time.sleep(2 ** attempt)   # wait 2s, then 4s
            try:
                return self._call(model, system_prompt, user_prompt)
            except TemporaryLLMError as error:
                logger.warning("%s: %s", model, error)
                last_error = error
        raise last_error

    def _call(self, model: str, system_prompt: str, user_prompt: str) -> str:
        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort   # "low" gives faster answers
        try:
            response = self._http.post(self.url, json=body,
                                       headers={"Authorization": f"Bearer {self.api_key}"})
        except httpx.HTTPError as error:
            reason = type(error).__name__   # for example ConnectTimeout or ReadTimeout
            raise TemporaryLLMError(f"Could not reach the LLM service ({reason})") from error

        if response.status_code == 429:
            raise TemporaryLLMError("LLM rate limit reached. Try again in a minute.")
        if response.status_code >= 500:
            raise TemporaryLLMError(f"LLM service is busy (error {response.status_code})")
        if response.status_code != 200:
            raise LLMError(f"LLM returned error {response.status_code}. "
                           "Check LLM_API_KEY, LLM_MODEL and LLM_BASE_URL.")
        try:
            answer = response.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise LLMError("LLM sent an unexpected reply") from error
        if not answer or not answer.strip():
            raise LLMError("LLM sent an empty reply")
        return answer.strip()
