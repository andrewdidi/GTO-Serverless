# GTO-Serverless: RunPod Serverless worker = llama-server(本机) + handler.py
# 镜像: ghcr.io/ggml-org/llama.cpp:full-cuda + runpod

ARG LLAMA_BASE=ghcr.io/ggml-org/llama.cpp:full-cuda
FROM ${LLAMA_BASE}

USER root
ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends curl \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --break-system-packages --no-cache-dir \
      "huggingface_hub[cli,hf_transfer]" \
      "hf_transfer" \
      "runpod" \
      "httpx" \
 || pip3 install --break-system-packages --no-cache-dir \
      "huggingface_hub[cli,hf_transfer]" \
      "hf_transfer" \
      "runpod" \
      "httpx"

WORKDIR /gto
COPY start_worker.sh /gto/start_worker.sh
COPY handler.py /gto/handler.py
COPY input_normalize.py /gto/input_normalize.py
COPY rp_handler.py /gto/rp_handler.py
COPY requirements.txt /gto/requirements.txt
COPY scripts /gto/scripts
COPY config/config.env.example /gto/config/config.env.example
RUN chmod +x /gto/start_worker.sh /gto/scripts/*.sh \
 && mkdir -p /gto/config /models/hf /models/gguf

ENV VOLUME_ROOT=/models \
    HF_GGUF_REPO=unsloth/Qwen3.5-9B-GGUF \
    HF_GGUF_FILE=Qwen3.5-9B-Q4_K_M.gguf \
    MODEL_PATH=/models/gguf/Qwen3.5-9B-Q4_K_M.gguf \
    MODEL_ALIAS=Qwen3.5-9B \
    AUTO_CONVERT=0 \
    HF_HUB_ENABLE_HF_TRANSFER=1 \
    LLAMA_SERVER_BIN=/app/llama-server \
    LLAMA_QUANTIZE_BIN=/app/llama-quantize \
    CONVERT_SCRIPT=/app/convert_hf_to_gguf.py \
    LLAMA_HOST=127.0.0.1 \
    LLAMA_PORT=8080 \
    LLAMA_INTERNAL_URL=http://127.0.0.1:8080 \
    LLAMA_INTERNAL_KEY=gto-local \
    LD_LIBRARY_PATH=/app

# Serverless 不对外暴露 HTTP；RunPod 调 handler
ENTRYPOINT ["/gto/start_worker.sh"]
