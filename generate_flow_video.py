#!/usr/bin/env python3
"""Generate a Google Flow video through the existing signed-in Chrome session."""

import argparse
import asyncio
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

from playwright.async_api import async_playwright

# set FLOW_PROJECT_URL to your own Flow project URL, or pass --project-url
DEFAULT_PROJECT_URL = os.environ.get("FLOW_PROJECT_URL", "")


def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


async def click_overlay_text(page, text: str) -> bool:
    return await page.evaluate(
        """(text) => {
            const root = document.querySelector('.cdk-overlay-pane');
            if (!root) return false;
            const button = Array.from(root.querySelectorAll('button'))
              .find((item) => item.innerText.includes(text));
            if (!button) return false;
            button.click();
            return true;
        }""",
        text,
    )


async def click_settings_trigger(page) -> bool:
    return await page.evaluate(
        """() => {
            const buttons = Array.from(document.querySelectorAll('button[aria-label="设置触发器"]'));
            const visible = buttons.find((button) => {
              const rect = button.getBoundingClientRect();
              return rect.width > 0 && rect.height > 0;
            });
            const button = visible || buttons[0];
            if (!button) return false;
            button.click();
            return true;
        }"""
    )


async def select_omni_if_needed(page) -> None:
    model = await page.evaluate(
        """() => Array.from(document.querySelectorAll('.cdk-overlay-pane button'))
            .find((button) => button.getAttribute('aria-label') === '选择模型系列')?.innerText || ''"""
    )
    if "Omni" in model:
        return
    await page.evaluate(
        """() => Array.from(document.querySelectorAll('.cdk-overlay-pane button'))
            .find((button) => button.getAttribute('aria-label') === '选择模型系列')?.click()"""
    )
    await page.wait_for_timeout(500)
    await page.evaluate(
        """() => Array.from(document.querySelectorAll('[role=menuitem]'))
            .find((item) => item.innerText.includes('Omni'))?.click()"""
    )
    await page.wait_for_timeout(700)


async def disable_flow_agent(page) -> None:
    state = await page.evaluate(
        """() => document.querySelector('button[aria-label="Flow 智能体"]')?.innerText || null"""
    )
    if state and "spark_off" not in state:
        await page.evaluate(
            """() => document.querySelector('button[aria-label="Flow 智能体"]')?.click()"""
        )
        await page.wait_for_timeout(800)


async def configure_video_settings(page, duration: int, resolution: str, aspect: str, count: int) -> str:
    if not await click_settings_trigger(page):
        raise RuntimeError("找不到生成设置按钮")
    await page.wait_for_timeout(900)

    for text in ("视频", "素材", aspect, resolution, f"x{count}"):
        if not await click_overlay_text(page, text):
            raise RuntimeError(f"设置项不存在或不可点击: {text}")
        await page.wait_for_timeout(250)

    await select_omni_if_needed(page)

    slider_value = duration - 3
    await page.evaluate(
        """(value) => {
            const input = document.querySelector('flow-duration-slider input[type=range]');
            if (!input) return;
            const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
            setter.call(input, String(value));
            input.dispatchEvent(new Event('input', {bubbles: true}));
            input.dispatchEvent(new Event('change', {bubbles: true}));
        }""",
        slider_value,
    )
    await page.wait_for_timeout(900)
    overlay = await page.locator(".cdk-overlay-pane").first.inner_text()

    required = ["Omni 1.2 Flash", resolution, f"{duration} 秒"]
    missing = [item for item in required if item not in overlay]
    if missing:
        raise RuntimeError(f"生成设置未生效，缺少: {', '.join(missing)}\n{overlay}")

    if not await click_settings_trigger(page):
        raise RuntimeError("无法关闭生成设置")
    await page.wait_for_timeout(700)
    return overlay


async def wait_for_completion(page, initial_thumb_count: int, timeout: int) -> float:
    start = time.monotonic()
    last_progress = None
    while time.monotonic() - start < timeout:
        body = await page.locator("body").inner_text()
        thumb_count = await page.locator('img[alt="生成的视频缩略图"]').count()
        progress = re.findall(r"(\d+)%", body)
        if progress and progress[-1] != last_progress:
            last_progress = progress[-1]
            log(f"生成进度: {last_progress}%")
        if thumb_count > initial_thumb_count:
            return time.monotonic() - start
        if "生成失败" in body or "无法生成" in body:
            raise RuntimeError("Flow 报告生成失败")
        await asyncio.sleep(5)
    raise TimeoutError(f"等待生成完成超时（{timeout} 秒）")


async def download_latest(page, output: Path) -> str:
    output.parent.mkdir(parents=True, exist_ok=True)
    async with page.expect_download(timeout=30000) as download_info:
        clicked = await page.evaluate(
            """() => {
                const button = Array.from(document.querySelectorAll('button'))
                  .find((item) => item.getAttribute('aria-label') === '下载');
                if (!button) return false;
                button.click();
                return true;
            }"""
        )
        if not clicked:
            raise RuntimeError("找不到生成视频的下载按钮")
    download = await download_info.value
    suggested = download.suggested_filename
    try:
        await download.save_as(str(output))
    except Exception as exc:
        # Devin's Chrome also writes normal browser downloads to ~/Downloads. In some
        # sessions the temporary Playwright artifact disappears before save_as copies it,
        # so fall back to the concrete browser download with the same unique filename.
        browser_file = Path.home() / "Downloads" / suggested
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and not (browser_file.exists() and browser_file.stat().st_size > 0):
            await asyncio.sleep(0.5)
        if browser_file.exists() and browser_file.stat().st_size > 0:
            shutil.copy2(browser_file, output)
        else:
            raise RuntimeError(f"下载保存失败，且 ~/Downloads 中找不到 {suggested}: {exc}") from exc
    return suggested


async def generate(args) -> dict:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.connect_over_cdp(args.cdp_url)
        context = browser.contexts[0]
        page = context.pages[0] if context.pages else await context.new_page()
        await page.goto(args.project_url, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(4000)

        body = await page.locator("body").inner_text()
        if "登录" in body and "您希望创作什么" not in body:
            raise RuntimeError("Chrome 中的 Google Flow 未登录")

        await disable_flow_agent(page)
        initial_thumb_count = await page.locator('img[alt="生成的视频缩略图"]').count()

        editor = page.locator("[contenteditable=true]").first
        if not await editor.count():
            raise RuntimeError("找不到提示词输入框；请确认 project URL 可编辑")
        await editor.click()
        await page.keyboard.press("Control+a")
        await page.keyboard.insert_text(args.prompt)
        await page.wait_for_timeout(500)

        submit = page.locator('button[aria-label="开始生成"]').last
        if await submit.is_disabled():
            raise RuntimeError("提示词没有写入成功，生成按钮仍不可用")

        overlay = await configure_video_settings(
            page,
            duration=args.duration,
            resolution=args.resolution,
            aspect=args.aspect,
            count=args.count,
        )
        log("生成设置: " + " / ".join(overlay.splitlines()[-12:]))

        if await submit.is_disabled():
            raise RuntimeError("设置关闭后生成按钮不可用")
        if args.prepare_only:
            return {
                "ok": True,
                "prepared_only": True,
                "project_url": args.project_url,
                "model": "Omni 1.2 Flash",
                "resolution": args.resolution,
                "duration_seconds": args.duration,
                "aspect": args.aspect,
                "count": args.count,
                "prompt": args.prompt,
            }
        await submit.click()
        log("已提交生成请求")
        elapsed = await wait_for_completion(page, initial_thumb_count, args.timeout)

        output = Path(args.output).expanduser().resolve()
        suggested = await download_latest(page, output)
        return {
            "ok": True,
            "output": str(output),
            "suggested_filename": suggested,
            "project_url": args.project_url,
            "model": "Omni 1.2 Flash",
            "resolution": args.resolution,
            "duration_seconds": args.duration,
            "aspect": args.aspect,
            "count": args.count,
            "generation_elapsed_seconds": round(elapsed, 1),
        }


def parse_args():
    parser = argparse.ArgumentParser(description="Generate a Google Flow video via Playwright/CDP")
    parser.add_argument("prompt", help="视频提示词")
    parser.add_argument("-o", "--output", required=True, help="下载保存的 mp4 路径")
    parser.add_argument("--project-url", default=os.environ.get("FLOW_PROJECT_URL", DEFAULT_PROJECT_URL))
    parser.add_argument("--cdp-url", default=os.environ.get("FLOW_CDP_URL", "http://localhost:29229"))
    parser.add_argument("--duration", type=int, default=15, choices=range(3, 16), metavar="3-15")
    parser.add_argument("--resolution", default="720p", choices=["720p", "360p"])
    parser.add_argument("--aspect", default="16:9", choices=["16:9", "9:16"])
    parser.add_argument("--count", type=int, default=1, choices=[1, 2, 3, 4])
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--prepare-only", action="store_true", help="只验证登录、提示词和参数，不消耗点数")
    return parser.parse_args()


def main():
    args = parse_args()
    try:
        result = asyncio.run(generate(args))
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
