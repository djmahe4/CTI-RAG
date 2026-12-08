import os
from pathlib import Path
from unittest.mock import MagicMock, patch

with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key", "ZHIPUAI_API_KEY": "test-key", "TAVILY_API_KEY": "test-key"}), \
     patch("sqlalchemy.create_engine", return_value=MagicMock()), \
     patch("packages.core.knowledgebase.KnowledgeBase.connect_to_milvus", return_value=True):
    from packages.core.indexing import read_text, chunk


def test_read_text_supports_image_files_via_vision(tmp_path: Path):
    img = tmp_path / "alert.png"
    img.write_bytes(b"png")

    with patch("packages.core.indexing.vision.describe_image", return_value="Malware hash abc123") as mock_vis:
        text = read_text(str(img))

    assert text == "Malware hash abc123"
    mock_vis.assert_called_once()


def test_chunk_handles_image_extension(tmp_path: Path):
    img = tmp_path / "diagram.png"
    img.write_bytes(b"png")

    with patch("packages.core.indexing.read_text", return_value="Lateral movement diagram"):
        nodes = chunk(str(img))

    assert len(nodes) == 1
    assert "Lateral movement diagram" in nodes[0].text
