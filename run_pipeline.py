#!/usr/bin/env python3
"""Run the full Flow generation + optional Tela superresolution pipeline."""

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def slugify(text: str, limit: int = 32) -> str:
    slug = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", text, flags=re.UNICODE).strip("-")
    return (slug or "flow-video")[:limit]


def run_json_command(command):
    proc = subprocess.run(command, text=True, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or f"命令失败: {' '.join(command)}")
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    return json.loads(lines[-1])


def ffprobe_json(path: Path) -> dict:
    proc = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate,duration",
            "-of", "json", str(path),
        ],
        text=True,
        capture_output=True,
    )
    if proc.returncode != 0:
        return {}
    return json.loads(proc.stdout)


def parse_args():
    parser = argparse.ArgumentParser(description="Flow 生成 + Tela 超分流水线")
    parser.add_argument("prompt", help="视频提示词")
    parser.add_argument("--name", help="输出文件名前缀")
    parser.add_argument("--output-dir", default=str(ROOT / "output"))
    parser.add_argument("--duration", type=int, default=15, choices=range(3, 16), metavar="3-15")
    parser.add_argument("--resolution", default="720p", choices=["720p", "360p"])
    parser.add_argument("--aspect", default="16:9", choices=["16:9", "9:16"])
    parser.add_argument("--count", type=int, default=1, choices=[1, 2, 3, 4])
    parser.add_argument("--project-url")
    parser.add_argument("--cdp-url")
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--upscale", default="x2", choices=["x2", "x4", "none"])
    parser.add_argument("--vram-budget", default="10gb")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    started = time.time()
    stamp = time.strftime("%Y%m%d-%H%M%S")
    base = args.name or f"{stamp}-{slugify(args.prompt)}"
    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    generated = output_dir / f"{base}-flow.mp4"

    generate_cmd = [
        sys.executable,
        str(ROOT / "generate_flow_video.py"),
        args.prompt,
        "-o", str(generated),
        "--duration", str(args.duration),
        "--resolution", args.resolution,
        "--aspect", args.aspect,
        "--count", str(args.count),
        "--timeout", str(args.timeout),
    ]
    if args.project_url:
        generate_cmd += ["--project-url", args.project_url]
    if args.cdp_url:
        generate_cmd += ["--cdp-url", args.cdp_url]

    result = run_json_command(generate_cmd)
    final = dict(result)
    final["generated_probe"] = ffprobe_json(generated)

    if args.upscale != "none":
        upscaled = output_dir / f"{base}-tela-{args.upscale}.mp4"
        upscale_cmd = [
            str(ROOT / "upscale.sh"),
            str(generated),
            str(upscaled),
            args.upscale,
            args.vram_budget,
        ]
        proc = subprocess.run(upscale_cmd, text=True, capture_output=True)
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or "Tela 超分失败")
        final["upscaled_output"] = str(upscaled)
        final["upscaled_probe"] = ffprobe_json(upscaled)

    final["total_elapsed_seconds"] = round(time.time() - started, 1)
    print(json.dumps(final, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1)
