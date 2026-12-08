import pytest
from packages.plugins._browser_ingestor import BrowserIngestor, BlockedPageError


@pytest.mark.asyncio
async def test_browser_ingestor_extracts_dom_text():
    async def fake_runner(url: str, actions: list[dict], screenshot_path: str | None):
        return {
            "status_code": 200,
            "title": "Threat Report",
            "text": "IOC: 203.0.113.42 used by ThreatActorX in campaign.",
            "screenshot_path": None,
        }

    ingestor = BrowserIngestor(runner=fake_runner)
    result = await ingestor.fetch("https://example.com/report", actions=[{"type": "wait", "ms": 500}])

    assert "203.0.113.42" in result["text"]
    assert result["used_vision"] is False


@pytest.mark.asyncio
async def test_browser_ingestor_falls_back_to_vision_on_sparse_dom(tmp_path):
    shot = tmp_path / "page.png"
    shot.write_bytes(b"png")

    async def fake_runner(url: str, actions: list[dict], screenshot_path: str | None):
        return {"status_code": 200, "title": "Canvas Dashboard", "text": "", "screenshot_path": str(shot)}

    ingestor = BrowserIngestor(
        runner=fake_runner,
        vision_fn=lambda path, ctx: "Extracted from screenshot: CVE-2026-1234",
    )
    result = await ingestor.fetch("https://example.com/canvas")

    assert result["used_vision"] is True
    assert "CVE-2026-1234" in result["text"]


@pytest.mark.asyncio
async def test_browser_ingestor_raises_on_blocked_page():
    async def fake_runner(url: str, actions: list[dict], screenshot_path: str | None):
        return {"status_code": 403, "title": "Blocked", "text": "Access Denied", "screenshot_path": None}

    ingestor = BrowserIngestor(runner=fake_runner)
    with pytest.raises(BlockedPageError):
        await ingestor.fetch("https://example.com/protected")
