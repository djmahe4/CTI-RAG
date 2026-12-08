import os
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient

with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key", "ZHIPUAI_API_KEY": "test-key", "TAVILY_API_KEY": "test-key"}), \
     patch("sqlalchemy.create_engine", return_value=MagicMock()), \
     patch("packages.core.knowledgebase.KnowledgeBase.connect_to_milvus", return_value=True):
    from rag.api.server import fastapi_server


def test_add_by_url_queues_task_and_returns_task_id():
    client = TestClient(fastapi_server)
    with patch("rag.api.routers.data_api._redis_task_manager._get_redis", new=AsyncMock()) as mock_redis, \
         patch("rag.api.routers.data_api.knowledge_base.url_to_chunk", return_value={"file_1": {"filename": "x", "path": "https://example.com", "type": "url", "nodes": [{"text": "intel"}]}}), \
         patch("rag.api.routers.data_api.knowledge_base.add_chunks"):
        mock_redis.return_value.set = AsyncMock()
        resp = client.post("/data/add-by-url", json={"db_id": "kb_test", "url": "https://example.com/cti"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "queued"
    assert "task_id" in body
