#!/usr/bin/env python3
"""Generate a multi-segment story and concatenate the segments."""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def run(command, **kwargs):
    print("+ " + " ".join(str(part) for part in command), file=sys.stderr, flush=True)
    return subprocess.run(command, text=True, capture_output=True, **kwargs)


def parse_last_json(stdout: str) -> dict:
    lines = [line for line in stdout.splitlines() if line.strip()]
    if not lines:
        raise RuntimeError("命令没有输出 JSON")
    return json.loads(lines[-1])


def ffprobe_json(path: Path) -> dict:
    proc = run([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate,duration",
        "-of", "json", str(path),
    ])
    return json.loads(proc.stdout) if proc.returncode == 0 else {}


def concat_videos(inputs, output: Path) -> None:
    concat_file = output.with_suffix(".concat.txt")
    concat_file.write_text("".join(f"file '{path.resolve()}'\n" for path in inputs), encoding="utf-8")
    proc = run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_file), "-c", "copy", str(output)])
    if proc.returncode == 0:
        return

    filter_inputs = []
    for path in inputs:
        filter_inputs += ["-i", str(path)]
    video_chain = "".join(f"[{i}:v:0]" for i in range(len(inputs)))
    audio_chain = "".join(f"[{i}:a:0]" for i in range(len(inputs)))
    filter_graph = (
        f"{video_chain}concat=n={len(inputs)}:v=1:a=0[v];"
        f"{audio_chain}concat=n={len(inputs)}:v=0:a=1[a]"
    )
    proc = run([
        "ffmpeg", "-y", "-v", "error", *filter_inputs,
        "-filter_complex", filter_graph,
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k", str(output),
    ])
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "ffmpeg 拼接失败")


def main() -> int:
    parser = argparse.ArgumentParser(description="批量生成分段故事并拼接")
    parser.add_argument("story_json", help="分段故事 JSON")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--resolution", default="720p", choices=["720p", "360p"])
    parser.add_argument("--aspect", default="16:9", choices=["16:9", "9:16"])
    parser.add_argument("--project-url")
    parser.add_argument("--cdp-url")
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--concat-name", default="story-full.mp4")
    args = parser.parse_args()

    story_path = Path(args.story_json).expanduser().resolve()
    story = json.loads(story_path.read_text(encoding="utf-8"))
    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    started = time.time()
    segments = []
    results = []
    for index, segment in enumerate(story["segments"], 1):
        output = output_dir / f"{index:02d}-{segment['id']}.mp4"
        if output.exists() and output.stat().st_size > 0:
            print(f"跳过已存在片段: {output}", file=sys.stderr, flush=True)
        else:
            command = [
                sys.executable, str(ROOT / "generate_flow_video.py"), segment["prompt"],
                "-o", str(output),
                "--duration", str(segment.get("seconds", 15)),
                "--resolution", args.resolution,
                "--aspect", args.aspect,
                "--count", "1",
                "--timeout", str(args.timeout),
            ]
            if args.project_url:
                command += ["--project-url", args.project_url]
            if args.cdp_url:
                command += ["--cdp-url", args.cdp_url]
            proc = run(command)
            if proc.returncode != 0:
                raise RuntimeError(f"片段 {index} 生成失败: {proc.stderr.strip()}")
            results.append(parse_last_json(proc.stdout))
        segments.append(output)

    concat_path = output_dir / args.concat_name
    concat_videos(segments, concat_path)
    result = {
        "ok": True,
        "title": story.get("title"),
        "segments": [str(path) for path in segments],
        "concat_output": str(concat_path),
        "concat_probe": ffprobe_json(concat_path),
        "generated": results,
        "elapsed_seconds": round(time.time() - started, 1),
    }
    (output_dir / "story-result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1)
