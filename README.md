# GTO-Serverless

独立 **RunPod Serverless** 项目：容器内起 `llama-server`（本机 8080），再由 `handler.py` 接 RunPod job。

与 [`GTO-llamacpp`](../GTO-llamacpp)（Dedicated Pod + 公网 `/v1`）互补：

| | GTO-llamacpp (Pod) | GTO-Serverless |
|---|---|---|
| 入口 | HTTP `…-8000.proxy.runpod.net/v1` | `api.runpod.ai/v2/<ENDPOINT>/run` |
| 进程 | 常驻 OpenAI 服务 | Worker + 本机 llama-server |
| 桌面后端 | `GTO_OPENAI_BASE_URL` | `RUNPOD_ENDPOINT_ID_GTO`（清空 OpenAI Base） |
| 冷启动 | 无（Pod 常开） | 有（加载 GGUF） |

## 镜像

推送到 GHCR（仓库：https://github.com/andrewdidi/GTO-Serverless）：

```text
ghcr.io/andrewdidi/gto-serverless:latest
```

本地构建：

```bash
cd Backend/GTO-Serverless
docker build -t gto-serverless:cuda .
```

### 拉镜像失败 `IMAGE_AUTH_ERROR` / `denied`

1. 先等 GitHub Actions 构建成功：https://github.com/andrewdidi/GTO-Serverless/actions  
2. GHCR 包设为 **Public**，或 Endpoint 填 Registry credentials（PAT `read:packages`）  
3. 镜像名：`ghcr.io/andrewdidi/gto-serverless:latest`  
4. 修复后 **Redeploy** Endpoint

### 黄色警告 `Could not find runpod.serverless.start()`

RunPod 在 **Import Git Repository** 时会静态扫描仓库，须根目录有 `rp_handler.py` 且含模块级：

```python
runpod.serverless.start({"handler": handler})
```

本仓库已提供 `rp_handler.py`。推送最新 `main` 后刷新 Endpoint 配置页，警告应消失。

若只用 **Docker 镜像** 部署、不绑 Git 构建，该提示可忽略（不影响 Worker 运行）。

## RunPod 部署

1. **Serverless → New Endpoint → Docker image**（推荐；或 Import Git + 本仓库 `main`）
2. Container image：`ghcr.io/andrewdidi/gto-serverless:latest`
3. GPU：建议 24GB+（Qwen3.5-9B Q4）
4. **Network Volume** 挂到 `/runpod-volume`（或 `/models`），并设：

```text
HF_TOKEN=你的HF令牌
VOLUME_ROOT=/runpod-volume
MODEL_PATH=/runpod-volume/gguf/Qwen3.5-9B-Q4_K_M.gguf
HF_GGUF_REPO=unsloth/Qwen3.5-9B-GGUF
HF_GGUF_FILE=Qwen3.5-9B-Q4_K_M.gguf
AUTO_CONVERT=0
MODEL_ALIAS=Qwen3.5-9B
```

5. 记下 Endpoint ID → 填入 `Backend/fastapi-GTO-dev`：

```text
RUNPOD_API_KEY=...
RUNPOD_ENDPOINT_ID_GTO=<本 Endpoint ID>
RUNPOD_GTO_MODEL=Qwen3.5-9B
# 走 Serverless 时请清空 Pod 直连：
GTO_OPENAI_BASE_URL=
```

现有 `runpod_client` 的 **legacy** payload（`messages` + `sampling_params`）已兼容；worker 会补 `chat_template_kwargs.enable_thinking=false`。

## Job input 示例

```json
{
  "input": {
    "model": "Qwen3.5-9B",
    "messages": [
      {"role": "system", "content": "…"},
      {"role": "user", "content": "…"}
    ],
    "sampling_params": {"max_tokens": 128, "temperature": 0.2}
  }
}
```

简写：

```json
{ "input": { "prompt": "BUTTON only.\n…", "max_tokens": 64 } }
```

`output` 为 OpenAI `chat.completion` JSON（含 `choices[0].message.content`）。

## 目录

```
GTO-Serverless/
├── Dockerfile
├── start_worker.sh      # 模型 → llama-server → rp_handler
├── rp_handler.py        # RunPod 入口（含 serverless.start）
├── handler.py           # 业务 handler
├── input_normalize.py
├── requirements.txt
├── config/config.env.example
├── runpod.env.example
├── scripts/
│   ├── ensure_model.sh
│   ├── volume_layout.sh
│   └── smoke_handler.py
└── .github/workflows/docker-publish.yml
```

## 本地 smoke（不启 RunPod）

需本机已有可访问的 OpenAI 兼容服务，或 mock：

```bash
# 仅测 normalize + 假响应结构
python3 scripts/smoke_handler.py
```

## 注意

- 冷启动：首次下 GGUF ≈ 5–6GB + 加载显存，可能数十秒～数分钟；Volume 热启动会快很多。
- 实时牌局优先用 **Pod**；Serverless 适合按量、可接受排队的场景。
- 本仓库**不要**提交真实 `HF_TOKEN` / `config.env`。
