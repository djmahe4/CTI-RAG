from __future__ import annotations

import ipaddress
import os
import re
import tempfile
from typing import Any, Awaitable, Callable, Dict, List, Optional
from urllib.parse import urlparse

BLOCK_PATTERNS = [
    ("captcha", re.compile(r"(verify you are human|recaptcha|hcaptcha|turnstile)", re.I)),
    ("bot_challenge", re.compile(r"(just a moment\.\.\.|checking your browser|access denied)", re.I)),
]


def validate_target_url(url: str) -> str:
    """Enforce http/https scheme and block loopback, link-local, and private IP hosts."""
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError(f"Unsupported or invalid URL: {url}")

    host = parsed.hostname.lower()
    if host in ("localhost", "localhost.localdomain"):
        raise ValueError(f"Blocked local hostname: {host}")

    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError(f"Blocked non-public IP: {host}")
    except ValueError as exc:
        if "Blocked non-public IP" in str(exc):
            raise
        # Hostname is a domain name, not a literal IP.

    return parsed.geturl()


def detect_blocked_page(text: str, status_code: int = 200) -> str | None:
    """Mirror BlockDetector.ts: detect anti-bot/CAPTCHA gates so we fail cleanly instead of indexing noise."""
    sample = (text or "")[:4000]
    for reason, pattern in BLOCK_PATTERNS:
        if pattern.search(sample):
            return reason
    if status_code in (401, 403, 429):
        return f"http_{status_code}"
    return None


MAX_BROWSER_ACTIONS = 10
MIN_DOM_TEXT_CHARS = 80


class BlockedPageError(RuntimeError):
    """Raised when a target URL presents a CAPTCHA, auth wall, or HTTP block."""


class BrowserIngestor:
    """Bounded Playwright-based computer-use ingestor with Vision fallback for canvas/sparse pages."""

    def __init__(
        self,
        runner: Optional[Callable[[str, List[Dict[str, Any]], Optional[str]], Awaitable[Dict[str, Any]]]] = None,
        vision_fn: Optional[Callable[[str, str], str]] = None,
    ) -> None:
        self._runner = runner or self._playwright_runner
        self._vision_fn = vision_fn

    async def _playwright_runner(
        self, url: str, actions: List[Dict[str, Any]], screenshot_path: Optional[str]
    ) -> Dict[str, Any]:
        from playwright.async_api import async_playwright

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            try:
                resp = await page.goto(url, wait_until="networkidle", timeout=30000)
                status_code = resp.status if resp else 200
                for step in actions[:MAX_BROWSER_ACTIONS]:
                    kind = step.get("type")
                    if kind == "click" and step.get("selector"):
                        await page.click(step["selector"], timeout=5000)
                    elif kind == "scroll":
                        await page.evaluate("window.scrollBy(0, window.innerHeight)")
                    elif kind == "wait":
                        await page.wait_for_timeout(min(int(step.get("ms", 500)), 5000))
                text = await page.inner_text("body")
                title = await page.title()
                if len(text.strip()) < MIN_DOM_TEXT_CHARS and screenshot_path:
                    await page.screenshot(path=screenshot_path, full_page=True)
                return {
                    "status_code": status_code,
                    "title": title,
                    "text": text,
                    "screenshot_path": screenshot_path if os.path.exists(screenshot_path or "") else None,
                }
            finally:
                await browser.close()

    async def fetch(self, url: str, actions: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        safe_url = validate_target_url(url)
        bounded_actions = (actions or [])[:MAX_BROWSER_ACTIONS]
        with tempfile.TemporaryDirectory() as tmpdir:
            shot_path = os.path.join(tmpdir, "capture.png")
            res = await self._runner(safe_url, bounded_actions, shot_path)

        text = (res.get("text") or "").strip()
        block_reason = detect_blocked_page(text, int(res.get("status_code", 200)))
        if block_reason:
            raise BlockedPageError(f"Target blocked ({block_reason}): {safe_url}")

        used_vision = False
        if len(text) < MIN_DOM_TEXT_CHARS and res.get("screenshot_path"):
            from ._vision import VisionPlugin

            vis_fn = self._vision_fn or (lambda p, ctx: VisionPlugin().describe_image(p, page_text=ctx))
            vis_text = vis_fn(res["screenshot_path"], text)
            if vis_text:
                text = f"{text}\n\n{vis_text}".strip() if text else vis_text
                used_vision = True

        return {
            "url": safe_url,
            "title": res.get("title", ""),
            "text": text,
            "used_vision": used_vision,
        }
