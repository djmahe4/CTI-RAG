import os
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient

with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key", "ZHIPUAI_API_KEY": "test-key", "TAVILY_API_KEY": "test-key"}), \
     patch("sqlalchemy.create_engine", return_value=MagicMock()), \
     patch("packages.core.knowledgebase.KnowledgeBase.connect_to_milvus", return_value=True):
    from rag.api.server import fastapi_server


def test_wiki_sync_tree_note_and_graph(tmp_path, monkeypatch):
    monkeypatch.setenv("OBSIDIAN_VAULT_DIR", str(tmp_path))
    client = TestClient(fastapi_server)

    sync_resp = client.post(
        "/wiki/sync",
        json={
            "category": "Reports",
            "title": "Campaign X",
            "content": "Uses CVE-2026-1234 and T1059.001",
            "tags": ["cti"],
        },
    )
    assert sync_resp.status_code == 200
    sync_body = sync_resp.json()
    assert sync_body["path"] == "Reports/Campaign X.md"
    assert sync_body["obsidian_uri"].startswith("obsidian://open?vault=")
    assert "&file=" in sync_body["obsidian_uri"]
    assert "CVE-2026-1234" in sync_body["mappings"]["cves"]
    assert "T1059.001" in sync_body["mappings"]["ttps"]

    tree_resp = client.get("/wiki/tree")
    assert tree_resp.status_code == 200
    tree_body = tree_resp.json()
    assert isinstance(tree_body, list)
    assert "Reports/Campaign X.md" in tree_body

    note_resp = client.get("/wiki/note", params={"path": "CVEs/CVE-2026-1234.md"})
    assert note_resp.status_code == 200
    note_body = note_resp.json()
    assert "CVE-2026-1234" in note_body["content"]
    assert "Reports/Campaign X.md" in note_body["backlinks"]

    bad_note_resp = client.get("/wiki/note", params={"path": "../secret"})
    assert bad_note_resp.status_code == 400

    graph_resp = client.get("/wiki/graph")
    assert graph_resp.status_code == 200
    graph_body = graph_resp.json()
    assert "nodes" in graph_body
    assert "edges" in graph_body
    node_ids = {node["id"] for node in graph_body["nodes"]}
    assert {"Reports/Campaign X.md", "CVEs/CVE-2026-1234.md", "TTPs/T1059.001.md"}.issubset(node_ids)
    edges = {(edge["source"], edge["target"]) for edge in graph_body["edges"]}
    assert ("Reports/Campaign X.md", "CVEs/CVE-2026-1234.md") in edges
    assert ("Reports/Campaign X.md", "TTPs/T1059.001.md") in edges
