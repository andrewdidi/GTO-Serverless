#!/usr/bin/env bash
# RunPod Serverless worker：准备模型 → 本机 llama-server → handler.py
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CFG="${ROOT}/config/config.env"
if [[ ! -f "$CFG" && -f /gto/config/config.env ]]; then
  CFG=/gto/config/config.env
fi

_SAVED_HF_TOKEN="${HF_TOKEN-}"
_SAVED_HF_HUB_TOKEN="${HUGGING_FACE_HUB_TOKEN-}"
_SAVED_MODEL_PATH="${MODEL_PATH-}"
_SAVED_MODEL_URL="${MODEL_URL-}"
_SAVED_MODEL_ALIAS="${MODEL_ALIAS-}"
_SAVED_N_GPU_LAYERS="${N_GPU_LAYERS-}"
_SAVED_CTX_SIZE="${CTX_SIZE-}"
_SAVED_VOLUME_ROOT="${VOLUME_ROOT-}"
_SAVED_CACHE_ROOT="${CACHE_ROOT-}"
_SAVED_LLAMA_INTERNAL_KEY="${LLAMA_INTERNAL_KEY-}"
_SAVED_LLAMA_PORT="${LLAMA_PORT-}"

if [[ -f "$CFG" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "$CFG"
  set +a
fi

[[ -n "${_SAVED_HF_TOKEN}" ]] && HF_TOKEN="$_SAVED_HF_TOKEN"
[[ -n "${_SAVED_HF_HUB_TOKEN}" ]] && HUGGING_FACE_HUB_TOKEN="$_SAVED_HF_HUB_TOKEN"
[[ -n "${_SAVED_MODEL_PATH}" ]] && MODEL_PATH="$_SAVED_MODEL_PATH"
[[ -n "${_SAVED_MODEL_URL}" ]] && MODEL_URL="$_SAVED_MODEL_URL"
[[ -n "${_SAVED_MODEL_ALIAS}" ]] && MODEL_ALIAS="$_SAVED_MODEL_ALIAS"
[[ -n "${_SAVED_N_GPU_LAYERS}" ]] && N_GPU_LAYERS="$_SAVED_N_GPU_LAYERS"
[[ -n "${_SAVED_CTX_SIZE}" ]] && CTX_SIZE="$_SAVED_CTX_SIZE"
[[ -n "${_SAVED_VOLUME_ROOT}" ]] && VOLUME_ROOT="$_SAVED_VOLUME_ROOT"
[[ -n "${_SAVED_CACHE_ROOT}" ]] && CACHE_ROOT="$_SAVED_CACHE_ROOT"
[[ -n "${_SAVED_LLAMA_INTERNAL_KEY}" ]] && LLAMA_INTERNAL_KEY="$_SAVED_LLAMA_INTERNAL_KEY"
[[ -n "${_SAVED_LLAMA_PORT}" ]] && LLAMA_PORT="$_SAVED_LLAMA_PORT"

MODEL_ALIAS="${MODEL_ALIAS:-Qwen3.5-9B}"
N_GPU_LAYERS="${N_GPU_LAYERS:-999}"
CTX_SIZE="${CTX_SIZE:-8192}"
THREADS="${THREADS:-0}"
FLASH_ATTN="${FLASH_ATTN:-0}"
CONT_BATCHING="${CONT_BATCHING:-1}"
EXTRA_ARGS="${EXTRA_ARGS:-}"
LLAMA_SERVER_BIN="${LLAMA_SERVER_BIN:-/app/llama-server}"
VOLUME_ROOT="${VOLUME_ROOT:-/models}"
LLAMA_PORT="${LLAMA_PORT:-8080}"
LLAMA_HOST="${LLAMA_HOST:-127.0.0.1}"
LLAMA_INTERNAL_KEY="${LLAMA_INTERNAL_KEY:-gto-local}"
LLAMA_INTERNAL_URL="${LLAMA_INTERNAL_URL:-http://${LLAMA_HOST}:${LLAMA_PORT}}"

# shellcheck disable=SC1091
source "${ROOT}/scripts/volume_layout.sh"
prepare_volume_layout || exit 1

export HF_TOKEN="${HF_TOKEN:-${HUGGING_FACE_HUB_TOKEN:-}}"
export HUGGING_FACE_HUB_TOKEN="${HUGGING_FACE_HUB_TOKEN:-$HF_TOKEN}"
export MODEL_PATH MODEL_URL VOLUME_ROOT CACHE_ROOT LOG_DIR
export HF_GGUF_REPO="${HF_GGUF_REPO:-unsloth/Qwen3.5-9B-GGUF}"
export HF_GGUF_FILE="${HF_GGUF_FILE:-Qwen3.5-9B-Q4_K_M.gguf}"
export AUTO_CONVERT="${AUTO_CONVERT:-0}"
export HF_HUB_ENABLE_HF_TRANSFER="${HF_HUB_ENABLE_HF_TRANSFER:-1}"
export LD_LIBRARY_PATH="/app${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export LLAMA_INTERNAL_URL LLAMA_INTERNAL_KEY MODEL_ALIAS

log() { echo "[gto-serverless] $*"; }

if [[ ! -x "$LLAMA_SERVER_BIN" ]]; then
  log "ERROR: llama-server not found: $LLAMA_SERVER_BIN"
  exit 1
fi

ENSURE="${ROOT}/scripts/ensure_model.sh"
if [[ -x "$ENSURE" ]]; then
  bash "$ENSURE"
else
  log "ERROR: missing $ENSURE"
  exit 1
fi

ARGS=(
  -m "$MODEL_PATH"
  --host "$LLAMA_HOST"
  --port "$LLAMA_PORT"
  --api-key "$LLAMA_INTERNAL_KEY"
  -ngl "$N_GPU_LAYERS"
  -c "$CTX_SIZE"
  --alias "$MODEL_ALIAS"
)

if [[ "$THREADS" != "0" && -n "$THREADS" ]]; then
  ARGS+=(-t "$THREADS")
fi
if [[ "$FLASH_ATTN" == "1" || "$FLASH_ATTN" == "true" ]]; then
  ARGS+=(-fa)
fi
if [[ "$CONT_BATCHING" == "1" || "$CONT_BATCHING" == "true" ]]; then
  ARGS+=(-cb)
fi
# shellcheck disable=SC2206
if [[ -n "$EXTRA_ARGS" ]]; then
  EXTRA_ARR=($EXTRA_ARGS)
  ARGS+=("${EXTRA_ARR[@]}")
fi

LOG_FILE="${LOG_DIR}/llama-server.log"
log "starting llama-server ${LLAMA_HOST}:${LLAMA_PORT} model=$MODEL_PATH"
"$LLAMA_SERVER_BIN" "${ARGS[@]}" >"$LOG_FILE" 2>&1 &
LLAMA_PID=$!

cleanup() {
  if kill -0 "$LLAMA_PID" 2>/dev/null; then
    log "stopping llama-server pid=$LLAMA_PID"
    kill "$LLAMA_PID" 2>/dev/null || true
    wait "$LLAMA_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT

# 等本地 OpenAI 就绪
READY_URL="${LLAMA_INTERNAL_URL}/v1/models"
ATTEMPTS="${LLAMA_READY_ATTEMPTS:-120}"
for i in $(seq 1 "$ATTEMPTS"); do
  if ! kill -0 "$LLAMA_PID" 2>/dev/null; then
    log "ERROR: llama-server exited early; tail log:"
    tail -n 80 "$LOG_FILE" || true
    exit 1
  fi
  if curl -fsS -H "Authorization: Bearer ${LLAMA_INTERNAL_KEY}" "$READY_URL" >/dev/null 2>&1; then
    log "llama-server ready (${i}s)"
    break
  fi
  if [[ "$i" -eq "$ATTEMPTS" ]]; then
    log "ERROR: llama-server not ready after ${ATTEMPTS}s"
    tail -n 80 "$LOG_FILE" || true
    exit 1
  fi
  sleep 1
done

log "starting RunPod serverless handler"
cd "$ROOT"
exec python3 -u rp_handler.py
