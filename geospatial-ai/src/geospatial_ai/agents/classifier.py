"""Optional server-side intent classification. Only the supplied text is sent."""

import os
from typing import TypeVar

import httpx

from geospatial_ai.schemas._base import Contract

Choice = TypeVar("Choice", bound=Contract)


def model_choice(text: str, prompt: str, schema: type[Choice]) -> Choice | None:
    url = os.getenv("GIS_LLM_CHAT_URL")
    model = os.getenv("GIS_LLM_MODEL")
    key = os.getenv("GIS_LLM_API_KEY")
    if not (url and model and key):
        return None
    try:
        endpoint = httpx.URL(url)
        if endpoint.scheme != "https" and endpoint.host not in {"localhost", "127.0.0.1", "::1"}:
            return None
        response = httpx.post(
            url, headers={"Authorization": f"Bearer {key}"}, timeout=3, trust_env=False,
            json={"model": model, "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": text},
            ]},
        )
        response.raise_for_status()
        return schema.model_validate_json(response.json()["choices"][0]["message"]["content"])
    except (httpx.HTTPError, httpx.InvalidURL, ValueError, KeyError, IndexError, TypeError):
        return None
