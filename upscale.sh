#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -lt 2 ]; then
  echo "用法: $0 input.mp4 output.mp4 [x2|x4] [vram_budget]" >&2
  echo "示例: $0 in.mp4 out_4k.mp4 x2 6gb" >&2
  exit 2
fi

INPUT=$1
OUTPUT=$2
SCALE=${3:-x2}
VRAM_BUDGET=${4:-}
export TELA_MODELS="${TELA_MODELS:-$HOME/.tela/models}"
TELA_BIN="${TELA_BIN:-$HOME/.local/bin/tela}"

if [ ! -x "$TELA_BIN" ]; then
  echo "找不到可执行的 tela: $TELA_BIN" >&2
  exit 1
fi

ARGS=(render -i "$INPUT" --upscaler "relayvsr-$SCALE:$SCALE" -o "$OUTPUT")
if [ -n "$VRAM_BUDGET" ]; then
  ARGS+=(--vram-budget "$VRAM_BUDGET")
fi

exec "$TELA_BIN" "${ARGS[@]}"
