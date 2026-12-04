"""Bounded, structured prioritization of deterministic findings."""

import json
import os
import re
from time import perf_counter

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class PrioritySelection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    ids: list[str] = Field(min_length=1, max_length=3)


def settings():
    return [
        (name, os.getenv(f"{name.upper()}_MODEL", ""), os.getenv(f"{name.upper()}_API_KEY", ""))
        for name in ("gemini", "groq")
    ]


def provider_call(provider, model, key, priorities):
    prompt = (
        "Choose up to three finding IDs in order of management attention. "
        "Use only the supplied IDs, favor high priority, return JSON with an ids array. "
        "There are no tools or other allowed output fields.\n" + json.dumps(priorities)
    )
    schema = PrioritySelection.model_json_schema()
    with httpx.Client(timeout=8, trust_env=False) as client:
        if provider == "gemini":
            response = client.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": key},
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "responseMimeType": "application/json", "responseJsonSchema": schema,
                        "maxOutputTokens": 256, "thinkingConfig": {"thinkingBudget": 0},
                    },
                },
            )
            response.raise_for_status()
            payload = response.json()
            usage = payload.get("usageMetadata", {})
            raw = payload["candidates"][0]["content"]["parts"][0]["text"]
            return raw, usage.get("promptTokenCount"), usage.get("candidatesTokenCount")
        response = client.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": model, "messages": [{"role": "user", "content": prompt}],
                "response_format": {"type": "json_object"}, "max_completion_tokens": 256,
            },
        )
        response.raise_for_status()
        payload = response.json()
        usage = payload.get("usage", {})
        return payload["choices"][0]["message"]["content"], usage.get("prompt_tokens"), usage.get("completion_tokens")


def prioritize(content, enabled, call=provider_call):
    attempts = []
    if not enabled:
        return attempts
    priorities = [
        {"id": row["id"], "priority": row["priority"]}
        for row in content["findings"] if row["status"] != "insufficient_data"
    ]
    allowed = {row["id"] for row in priorities}
    if not allowed:
        return attempts
    for provider, model, key in settings():
        if not key or not re.fullmatch(r"[a-zA-Z0-9_.-]+(?:/[a-zA-Z0-9_.-]+)?", model):
            continue
        if provider == "gemini" and "/" in model:
            continue
        start = perf_counter()
        attempt = {"provider": provider, "model": model, "input_tokens": None, "output_tokens": None}
        attempts.append(attempt)
        try:
            raw, attempt["input_tokens"], attempt["output_tokens"] = call(provider, model, key, priorities)
            selected = PrioritySelection.model_validate_json(raw).ids
            if set(selected) - allowed or len(set(selected)) != len(selected):
                raise ValueError("Unexpected IDs")
        except httpx.TimeoutException:
            attempt["outcome"] = "timeout"
        except httpx.HTTPStatusError as error:
            attempt["outcome"] = f"http_{error.response.status_code}"
        except httpx.RequestError:
            attempt["outcome"] = "network"
        except (ValidationError, ValueError, TypeError, KeyError, IndexError):
            attempt["outcome"] = "schema"
        else:
            attempt["outcome"] = "ok"
            content["narration"] = provider
            content["ordered_findings"] = selected + [key for key in content["ordered_findings"] if key not in selected]
            break
        finally:
            attempt["latency_ms"] = round((perf_counter() - start) * 1000)
    return attempts
