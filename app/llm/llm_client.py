"""Sends a prompt to any LLM with an OpenAI-style chat API."""
import logging
import time

import httpx


logger = logging.getLogger(__name__)
ATTEMPTS = 3


class LLMError(Exception):
    """The LLM could not give an answer."""


class LLMClient:
    def __init__(self, base_url: str, model: str, api_key: str,
                 reasoning_effort: str = "", transport=None):
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.model = model
        self.api_key = api_key
        self.reasoning_effort = reasoning_effort
        self._http = httpx.Client(timeout=httpx.Timeout(120, connect=15), transport=transport)

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def ask(self, system_prompt: str, user_prompt: str) -> str:
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort   # "low" gives faster answers
        headers = {"Authorization": f"Bearer {self.api_key}"}
        for attempt in range(1, ATTEMPTS + 1):
            try:
                response = self._http.post(self.url, json=body, headers=headers)
            except httpx.HTTPError as error:
                reason = type(error).__name__   # for example ConnectTimeout or ReadTimeout
                logger.warning("LLM call %d of %d failed: %s", attempt, ATTEMPTS, reason)
                if attempt == ATTEMPTS:
                    raise LLMError(f"Could not reach the LLM service ({reason})") from error
                continue
            is_temporary = response.status_code == 429 or response.status_code >= 500
            if not is_temporary or attempt == ATTEMPTS:
                break
            time.sleep(2 ** attempt)   # wait 2s, then 4s

        if response.status_code == 429:
            raise LLMError("LLM rate limit reached. Try again in a minute.")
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
