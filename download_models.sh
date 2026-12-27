#!/usr/bin/env bash
set -euo pipefail
ROOT=${TELA_MODELS:-$HOME/.tela/models}
mkdir -p "$ROOT/diffusion_models" "$ROOT/vae"
cd "$ROOT"
wget -c https://huggingface.co/Comfy-Org/RelayVSR/resolve/main/diffusion_models/relayvsr_x2_lightx2v_int8_convrot.safetensors \
  -O diffusion_models/relayvsr_x2_lightx2v_int8_convrot.safetensors
wget -c https://huggingface.co/Comfy-Org/RelayVSR/resolve/main/vae/relayvsr_flash_vae_x2_fp32.safetensors \
  -O vae/relayvsr_flash_vae_x2_fp32.safetensors
wget -c https://huggingface.co/Comfy-Org/RelayVSR/resolve/main/diffusion_models/relayvsr_x4_int8_convrot.safetensors \
  -O diffusion_models/relayvsr_x4_int8_convrot.safetensors
wget -c https://huggingface.co/Comfy-Org/RelayVSR/resolve/main/vae/relayvsr_flash_vae_x4_fp32.safetensors \
  -O vae/relayvsr_flash_vae_x4_fp32.safetensors
