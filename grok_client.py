from __future__ import annotations

import os
import time
from typing import Any, Dict, List

import requests
from dotenv import load_dotenv


load_dotenv()


API_URL = "https://api.x.ai/v1/chat/completions"


def _get_api_key() -> str:
    api_key = os.getenv("GROK_API_KEY")
    if not api_key:
        raise RuntimeError("GROK_API_KEY is not set in the environment")
    return api_key


def chat(messages: List[Dict[str, Any]], temperature: float = 0.2, model: str = "grok-4-latest") -> str:
    """Call the Grok chat completions API and return the assistant content.

    Retries up to 2 times on request/HTTP failures with exponential backoff.
    """

    api_key = _get_api_key()
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    payload: Dict[str, Any] = {
        "model": model,
        "messages": messages,
        "stream": False,
        "temperature": temperature,
    }

    max_attempts = 3
    backoff_seconds = 0.5

    last_error: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            response = requests.post(API_URL, headers=headers, json=payload, timeout=60)
            if response.status_code >= 400:
                # Raise a clear error including response body (trim to keep message readable)
                body_text = response.text
                snippet = body_text[:1000]
                raise RuntimeError(f"HTTP {response.status_code} from Grok API: {snippet}")

            data = response.json()
            choices = data.get("choices")
            if not choices or not isinstance(choices, list):
                raise RuntimeError("Unexpected response: missing 'choices' array")

            message = choices[0].get("message") or {}
            content = message.get("content")
            if not isinstance(content, str):
                raise RuntimeError("Unexpected response: missing assistant 'content'")
            return content

        except (requests.RequestException, ValueError, RuntimeError) as exc:
            last_error = exc
            if attempt >= max_attempts:
                break
            time.sleep(backoff_seconds)
            backoff_seconds *= 2

    # If we get here, all attempts failed
    raise RuntimeError(f"Failed to call Grok chat API after {max_attempts} attempts: {last_error}")


