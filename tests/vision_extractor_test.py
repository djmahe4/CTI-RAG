import base64
from pathlib import Path
from packages.plugins._vision import VisionPlugin


def test_vision_plugin_uses_llm_when_available(tmp_path: Path):
    img = tmp_path / "sample.png"
    # Minimal 1x1 PNG
    img.write_bytes(
        base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
        )
    )

    calls = []

    def fake_vision_call(data_url: str, prompt: str) -> str:
        calls.append((data_url.startswith("data:image/png;base64,"), prompt))
        return "Diagram shows C2 server 198.51.100.10"

    plugin = VisionPlugin(vision_callable=fake_vision_call, ocr_fallback=lambda p: "ocr-text")
    result = plugin.describe_image(str(img), page_text="APT report", page_num=2)

    assert result == "Diagram shows C2 server 198.51.100.10"
    assert calls[0][0] is True
    assert "page 2" in calls[0][1]


def test_vision_plugin_falls_back_to_ocr_on_llm_error(tmp_path: Path):
    img = tmp_path / "sample.png"
    img.write_bytes(b"fake-png-bytes")

    def failing_vision_call(data_url: str, prompt: str) -> str:
        raise RuntimeError("provider unavailable")

    plugin = VisionPlugin(vision_callable=failing_vision_call, ocr_fallback=lambda p: "extracted via ocr")
    result = plugin.describe_image(str(img))

    assert result == "extracted via ocr"
