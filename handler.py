#!/usr/bin/env python3
"""RunPod Serverless handler：转发到本机 llama-server（OpenAI 兼容）。

兼容 fastapi-GTO-dev `runpod_client` 的 legacy input：
  { model, messages, sampling_params, reasoning_effort? }

也接受：
  - OpenAI 代理体：{ method, path, body: {messages,...} }
  - 简写：{ prompt, max_tokens?, temperature? }

返回值直接作为 RunPod job `output`（OpenAI chat.completion JSON），
供客户端 `extract_text` / `parse_decision` 解析。
"""

from __future__ import annotations

import os
import time
from typing import Any, Dict, List, Optional

import httpx

# runpod 仅在 worker 入口导入（本地 smoke 可不装）

LLAMA_INTERNAL_URL = (
    os.getenv("LLAMA_INTERNAL_URL") or "http://127.0.0.1:8080"
).rstrip("/")
LLAMA_INTERNAL_KEY = os.getenv("LLAMA_INTERNAL_KEY") or "gto-local"
MODEL_ALIAS = os.getenv("MODEL_ALIAS") or "Qwen3.5-9B"
DEFAULT_MAX_TOKENS = int(os.getenv("DEFAULT_MAX_TOKENS") or "128")
DEFAULT_TEMPERATURE = float(os.getenv("DEFAULT_TEMPERATURE") or "0.2")
HTTP_TIMEOUT = float(os.getenv("HANDLER_HTTP_TIMEOUT") or "120")


def _as_messages(prompt: str) -> List[Dict[str, str]]:
    return [{"role": "user", "content": str(prompt or "")}]


def normalize_chat_body(job_input: Dict[str, Any]) -> Dict[str, Any]:
    """把 RunPod job.input 归一成 /v1/chat/completions body。"""
    if not isinstance(job_input, dict):
        raise ValueError("input must be object")

    # OpenAI 代理模板（部分 vLLM Endpoint）
    body = job_input.get("body")
    if isinstance(body, dict) and (
        body.get("messages") is not None or body.get("prompt") is not None
    ):
        out = dict(body)
    elif "messages" in job_input:
        out = {
            "model": job_input.get("model") or MODEL_ALIAS,
            "messages": list(job_input.get("messages") or []),
        }
        sp = job_input.get("sampling_params") or {}
        if isinstance(sp, dict):
            if "max_tokens" in sp:
                out["max_tokens"] = sp["max_tokens"]
            if "temperature" in sp:
                out["temperature"] = sp["temperature"]
        if job_input.get("max_tokens") is not None:
            out["max_tokens"] = job_input["max_tokens"]
        if job_input.get("temperature") is not None:
            out["temperature"] = job_input["temperature"]
        if isinstance(job_input.get("chat_template_kwargs"), dict):
            out["chat_template_kwargs"] = job_input["chat_template_kwargs"]
    elif "prompt" in job_input:
        out = {
            "model": job_input.get("model") or MODEL_ALIAS,
            "messages": _as_messages(job_input.get("prompt") or ""),
        }
        if job_input.get("max_tokens") is not None:
            out["max_tokens"] = job_input["max_tokens"]
        if job_input.get("temperature") is not None:
            out["temperature"] = job_input["temperature"]
    else:
        raise ValueError("input needs messages, body.messages, or prompt")

    out.setdefault("model", MODEL_ALIAS)
    out.setdefault("max_tokens", DEFAULT_MAX_TOKENS)
    out.setdefault("temperature", DEFAULT_TEMPERATURE)
    # Qwen3.5：默认关 thinking（与 Pod 实测一致）
    ctk = out.get("chat_template_kwargs")
    if not isinstance(ctk, dict):
        out["chat_template_kwargs"] = {"enable_thinking": False}
    else:
        ctk = dict(ctk)
        ctk.setdefault("enable_thinking", False)
        out["chat_template_kwargs"] = ctk

    msgs = out.get("messages")
    if not isinstance(msgs, list) or not msgs:
        raise ValueError("messages empty")
    return out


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
        # 附带一点 worker 元数据，不影响 extract_text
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


if __name__ == "__main__":
    import runpod

    runpod.serverless.start({"handler": handler})
