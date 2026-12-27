#!/usr/bin/env bash
set -euo pipefail
# 适配 Tesla T4 / sm_75；依赖 CUDA 12.8+、CMake 3.28+、Ninja、g++-13。
SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
TELA_SRC=${TELA_SRC:-/home/ubuntu/repos/tela}
cd "$TELA_SRC"
# ffmpeg 4.4 在“stdin rawvideo + 外部音频输入 + -shortest”组合下会提前终止，导致输出只有音频。
# 当前补丁去掉这个不必要的 -shortest；帧数由 Tela 精确控制。
if git apply --check "$SCRIPT_DIR/fix-live-pipe-audio-shortest.patch" 2>/dev/null; then
  git apply "$SCRIPT_DIR/fix-live-pipe-audio-shortest.patch"
fi
export PATH="$HOME/.local/bin:/usr/local/cuda/bin:$PATH"
cmake -S native -B build -G Ninja \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_CUDA_ARCHITECTURES=75 \
  -DCMAKE_CXX_COMPILER=g++-13 \
  -DCMAKE_C_COMPILER=gcc-13 \
  -DCMAKE_CUDA_HOST_COMPILER=g++-13 \
  -DTELA_TESTS=OFF \
  -DTELA_ROOFLINE_BENCH=OFF
cmake --build build --parallel "${BUILD_JOBS:-8}"
cmake --install build --prefix "$HOME/.local"
