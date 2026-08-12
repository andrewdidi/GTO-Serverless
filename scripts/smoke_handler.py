#!/usr/bin/env python3
"""本地冒烟：不启 RunPod / GPU，只测 input 归一化。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from input_normalize import normalize_chat_body  # noqa: E402


def main() -> int:
    legacy = {
        "model": "Qwen3.5-9B",
        "messages": [
            {"role": "system", "content": "Pick BUTTON."},
            {"role": "user", "content": "fold or call?"},
            {"role": "assistant", "content": "BUTTON btn_"},
        ],
        "sampling_params": {"max_tokens": 64, "temperature": 0.1},
    }
    body = normalize_chat_body(legacy)
    assert body["messages"][0]["role"] == "system"
    assert body["max_tokens"] == 64
    assert body["chat_template_kwargs"]["enable_thinking"] is False

    proxy = {
        "method": "POST",
        "path": "/v1/chat/completions",
        "body": {
            "model": "Qwen3.5-9B",
            "messages": [{"role": "user", "content": "hi"}],
            "max_tokens": 32,
        },
    }
    body2 = normalize_chat_body(proxy)
    assert body2["max_tokens"] == 32
    assert body2["chat_template_kwargs"]["enable_thinking"] is False

    body3 = normalize_chat_body({"prompt": "hello", "max_tokens": 16})
    assert body3["messages"][0]["content"] == "hello"

    # rp_handler 须含 runpod.serverless.start（RunPod Git 扫描）
    rp = (ROOT / "rp_handler.py").read_text(encoding="utf-8")
    assert "runpod.serverless.start" in rp

    print("OK smoke_handler normalize")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
