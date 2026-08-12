#!/usr/bin/env python3
"""GTO Serverless 业务 handler：转发到本机 llama-server。"""

from __future__ import annotations

import os
import time
from typing import Any, Dict

import httpx

from input_normalize import normalize_chat_body

LLAMA_INTERNAL_URL = (
    os.getenv("LLAMA_INTERNAL_URL") or "http://127.0.0.1:8080"
).rstrip("/")
LLAMA_INTERNAL_KEY = os.getenv("LLAMA_INTERNAL_KEY") or "gto-local"
HTTP_TIMEOUT = float(os.getenv("HANDLER_HTTP_TIMEOUT") or "120")


def call_llama_chat(body: Dict[str, Any]) -> Dict[str, Any]:
    url = f"{LLAMA_INTERNAL_URL}/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {LLAMA_INTERNAL_KEY}",
        "Content-Type": "application/json",
    }
    with httpx.Client(timeout=HTTP_TIMEOUT) as client:
        resp = client.post(url, headers=headers, json=body)
        try:
            data = resp.json()
        except Exception:
            raise RuntimeError(
                f"llama-server bad json HTTP {resp.status_code}: {(resp.text or '')[:300]}"
            )
        if resp.status_code >= 400:
            err = data.get("error") if isinstance(data, dict) else data
            if isinstance(err, dict):
                msg = err.get("message") or err
            else:
                msg = err
            raise RuntimeError(f"llama-server HTTP {resp.status_code}: {msg}")
        if not isinstance(data, dict):
            raise RuntimeError("llama-server returned non-object")
        return data


def handler(event: Dict[str, Any]) -> Any:
    t0 = time.perf_counter()
    job_input = event.get("input") if isinstance(event, dict) else None
    if job_input is None and isinstance(event, dict):
        job_input = event
    job_input = job_input or {}
    try:
        body = normalize_chat_body(job_input if isinstance(job_input, dict) else {})
        data = call_llama_chat(body)
        if isinstance(data, dict):
            data.setdefault("_gto_serverless", True)
            data["_elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)
        return data
    except Exception as e:
        return {
            "error": str(e),
            "choices": [],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            "_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            "_gto_serverless": True,
        }
