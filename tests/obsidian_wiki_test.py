import pytest
import yaml

from packages.plugins import ObsidianWikiManager


def _parse_frontmatter(markdown_text: str) -> dict:
    assert markdown_text.startswith("---\n")
    _, fm_block, _ = markdown_text.split("---\n", 2)
    return yaml.safe_load(fm_block)


def test_rejects_path_traversal(tmp_path):
    manager = ObsidianWikiManager(tmp_path)

    with pytest.raises(ValueError):
        manager.read_note("../secret.md")

    with pytest.raises(ValueError):
        manager.read_note("..\\secret.md")

    with pytest.raises(ValueError):
        manager.write_note(
            category="../etc",
            title="passwd",
            content="malicious",
        )

    with pytest.raises(ValueError):
        manager.write_note(
            category="Reports",
            title="../escape",
            content="malicious",
        )


def test_write_note_extracts_cti_injects_links_and_creates_stubs(tmp_path):
    manager = ObsidianWikiManager(tmp_path)

    rel_path = manager.write_note(
        category="Reports",
        title="APT29 Analysis",
        content="Exploits CVE-2026-1234 and CWE-79 via T1059.001",
        tags=["apt"],
    )

    assert rel_path == "Reports/APT29 Analysis.md"
    note_file = tmp_path / "Reports" / "APT29 Analysis.md"
    assert note_file.exists()

    raw = note_file.read_text(encoding="utf-8")
    fm = _parse_frontmatter(raw)
    assert fm["tags"] == ["apt"]
    assert fm["cves"] == ["CVE-2026-1234"]
    assert fm["cwes"] == ["CWE-79"]
    assert fm["ttps"] == ["T1059.001"]
    assert "updated_at" in fm and fm["updated_at"]

    assert "[[CVE-2026-1234]]" in raw
    assert "[[CWE-79]]" in raw
    assert "[[T1059.001]]" in raw

    assert (tmp_path / "CVEs" / "CVE-2026-1234.md").exists()
    assert (tmp_path / "CWEs" / "CWE-79.md").exists()
    assert (tmp_path / "TTPs" / "T1059.001.md").exists()


def test_list_tree_returns_relative_markdown_paths(tmp_path):
    manager = ObsidianWikiManager(tmp_path)
    manager.write_note(
        category="Reports",
        title="APT29 Analysis",
        content="Exploits CVE-2026-1234 and CWE-79 via T1059.001",
        tags=["apt"],
    )

    tree = manager.list_tree()
    assert tree == sorted(
        [
            "CVEs/CVE-2026-1234.md",
            "CWEs/CWE-79.md",
            "Reports/APT29 Analysis.md",
            "TTPs/T1059.001.md",
        ]
    )


def test_read_note_returns_content_outgoing_links_and_backlinks(tmp_path):
    manager = ObsidianWikiManager(tmp_path)
    manager.write_note(
        category="Reports",
        title="APT29 Analysis",
        content="Exploits CVE-2026-1234 and CWE-79 via T1059.001",
        tags=["apt"],
    )

    report = manager.read_note("Reports/APT29 Analysis.md")
    assert "[[CVE-2026-1234]]" in report["content"]
    assert report["outgoing_links"] == sorted(
        [
            "CVEs/CVE-2026-1234.md",
            "CWEs/CWE-79.md",
            "TTPs/T1059.001.md",
        ]
    )
    assert report["backlinks"] == []

    cve_note = manager.read_note("CVEs/CVE-2026-1234.md")
    assert "CVE-2026-1234" in cve_note["content"]
    assert cve_note["backlinks"] == ["Reports/APT29 Analysis.md"]


def test_get_graph_links_report_to_cti_stubs(tmp_path):
    manager = ObsidianWikiManager(tmp_path)
    manager.write_note(
        category="Reports",
        title="APT29 Analysis",
        content="Exploits CVE-2026-1234 and CWE-79 via T1059.001",
        tags=["apt"],
    )

    graph = manager.get_graph()
    node_ids = {node["id"] for node in graph["nodes"]}
    assert {
        "Reports/APT29 Analysis.md",
        "CVEs/CVE-2026-1234.md",
        "CWEs/CWE-79.md",
        "TTPs/T1059.001.md",
    }.issubset(node_ids)

    edges = {(edge["source"], edge["target"]) for edge in graph["edges"]}
    assert ("Reports/APT29 Analysis.md", "CVEs/CVE-2026-1234.md") in edges
    assert ("Reports/APT29 Analysis.md", "CWEs/CWE-79.md") in edges
    assert ("Reports/APT29 Analysis.md", "TTPs/T1059.001.md") in edges
