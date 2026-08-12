"""Job input → OpenAI chat body（无 runpod 依赖，供 smoke 与 handler 共用）。"""

from __future__ import annotations

import os
from typing import Any, Dict, List

MODEL_ALIAS = os.getenv("MODEL_ALIAS") or "Qwen3.5-9B"
DEFAULT_MAX_TOKENS = int(os.getenv("DEFAULT_MAX_TOKENS") or "128")
DEFAULT_TEMPERATURE = float(os.getenv("DEFAULT_TEMPERATURE") or "0.2")


def _as_messages(prompt: str) -> List[Dict[str, str]]:
    return [{"role": "user", "content": str(prompt or "")}]


def normalize_chat_body(job_input: Dict[str, Any]) -> Dict[str, Any]:
    """把 RunPod job.input 归一成 /v1/chat/completions body。"""
    if not isinstance(job_input, dict):
        raise ValueError("input must be object")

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
