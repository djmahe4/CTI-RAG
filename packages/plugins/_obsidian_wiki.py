from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

from ._cti_mapper import CTIMapperRegistry, CTIMapping, default_cti_registry

_WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]")

_CTI_STUB_DIRS: Dict[str, str] = {
    "cve": "CVEs",
    "cwe": "CWEs",
    "mitre_ttp": "TTPs",
}

_CTI_FRONTMATTER_KEYS: Dict[str, str] = {
    "cve": "cves",
    "cwe": "cwes",
    "mitre_ttp": "ttps",
}


class ObsidianWikiManager:
    """Manages an Obsidian-compatible Markdown vault with CTI mapping and link graph."""

    def __init__(
        self,
        vault_dir: str | Path,
        cti_registry: Optional[CTIMapperRegistry] = None,
    ) -> None:
        self.vault_dir = Path(vault_dir).resolve()
        self.vault_dir.mkdir(parents=True, exist_ok=True)
        self._registry = cti_registry or default_cti_registry()

    def _resolve_safe_path(self, rel_path: str | Path) -> Path:
        """Resolve a relative path inside the vault, rejecting any traversal attempts."""
        raw = str(rel_path)
        if not raw or not raw.strip() or "\x00" in raw:
            raise ValueError("Path must not be empty")

        normalized = raw.replace("\\", "/")
        candidate = Path(normalized)
        if candidate.is_absolute() or ".." in candidate.parts:
            raise ValueError(f"Path traversal or absolute path not allowed: {rel_path}")

        resolved = (self.vault_dir / candidate).resolve()
        try:
            resolved.relative_to(self.vault_dir)
        except ValueError as exc:
            raise ValueError(f"Path escapes vault directory: {rel_path}") from exc

        if resolved == self.vault_dir:
            raise ValueError("Path must reference a target inside the vault")
        return resolved

    @staticmethod
    def _validate_title(title: str) -> str:
        clean = (title or "").strip()
        if not clean or "/" in clean or "\\" in clean or ".." in clean or clean in {".", ".."}:
            raise ValueError(f"Invalid note title: {title!r}")
        return clean if clean.endswith(".md") else f"{clean}.md"

    @staticmethod
    def _format_note(frontmatter: Dict[str, Any], body: str) -> str:
        fm_yaml = yaml.safe_dump(frontmatter, sort_keys=False, allow_unicode=True).strip()
        body_clean = body.rstrip()
        return f"---\n{fm_yaml}\n---\n\n{body_clean}\n"

    @staticmethod
    def _parse_note(raw_text: str) -> Tuple[Dict[str, Any], str]:
        if raw_text.startswith("---\n"):
            parts = raw_text.split("---\n", 2)
            if len(parts) == 3:
                loaded = yaml.safe_load(parts[1]) or {}
                if isinstance(loaded, dict):
                    return loaded, parts[2].lstrip("\n")
        return {}, raw_text

    @staticmethod
    def _inject_wiki_links(content: str, mappings: List[CTIMapping]) -> str:
        linked = content
        for mapping in mappings:
            pattern = re.compile(
                rf"(?<!\[\[)\b{re.escape(mapping.identifier)}\b(?!\]\])",
                re.IGNORECASE,
            )
            linked = pattern.sub(f"[[{mapping.identifier}]]", linked)
        return linked

    def _ensure_cti_stubs(self, mappings: List[CTIMapping], timestamp: str) -> None:
        for mapping in mappings:
            stub_dir_name = _CTI_STUB_DIRS.get(mapping.kind)
            if not stub_dir_name:
                continue
            stub_rel = f"{stub_dir_name}/{mapping.identifier}.md"
            stub_path = self._resolve_safe_path(stub_rel)
            if stub_path.exists():
                continue

            stub_path.parent.mkdir(parents=True, exist_ok=True)
            fm: Dict[str, Any] = {
                "tags": ["cti-stub", mapping.kind],
                "cves": [mapping.identifier] if mapping.kind == "cve" else [],
                "cwes": [mapping.identifier] if mapping.kind == "cwe" else [],
                "ttps": [mapping.identifier] if mapping.kind == "mitre_ttp" else [],
                "updated_at": timestamp,
            }
            body = f"# {mapping.identifier}\n\nAuto-generated CTI stub note for {mapping.identifier}."
            stub_path.write_text(self._format_note(fm, body), encoding="utf-8")

    def write_note(
        self,
        category: str,
        title: str,
        content: str,
        tags: Optional[List[str]] = None,
    ) -> str:
        """Write a Markdown note with YAML frontmatter, CTI wiki links, and stub notes."""
        category_dir = self._resolve_safe_path(category)
        filename = self._validate_title(title)
        rel_path = f"{category_dir.relative_to(self.vault_dir).as_posix()}/{filename}"
        note_path = self._resolve_safe_path(rel_path)

        mappings = self._registry.map_text(content)
        timestamp = datetime.now(timezone.utc).isoformat()

        grouped: Dict[str, List[str]] = {"cves": [], "cwes": [], "ttps": []}
        for mapping in mappings:
            key = _CTI_FRONTMATTER_KEYS.get(mapping.kind)
            if key:
                grouped[key].append(mapping.identifier)

        frontmatter: Dict[str, Any] = {
            "tags": list(tags or []),
            "cves": grouped["cves"],
            "cwes": grouped["cwes"],
            "ttps": grouped["ttps"],
            "updated_at": timestamp,
        }
        linked_content = self._inject_wiki_links(content, mappings)

        note_path.parent.mkdir(parents=True, exist_ok=True)
        note_path.write_text(self._format_note(frontmatter, linked_content), encoding="utf-8")

        self._ensure_cti_stubs(mappings, timestamp)
        return rel_path

    def list_tree(self) -> List[str]:
        """Return sorted relative POSIX paths for all Markdown notes in the vault."""
        return sorted(
            path.relative_to(self.vault_dir).as_posix()
            for path in self.vault_dir.rglob("*.md")
            if path.is_file()
        )

    def _build_link_indexes(self, notes: List[str]) -> Tuple[Dict[str, str], Dict[str, str]]:
        exact_index: Dict[str, str] = {}
        stem_index: Dict[str, str] = {}
        for rel in notes:
            exact_index[rel.lower()] = rel
            stem = Path(rel).stem.lower()
            stem_index.setdefault(stem, rel)
        return exact_index, stem_index

    def _extract_outgoing_links(
        self,
        raw_text: str,
        exact_index: Dict[str, str],
        stem_index: Dict[str, str],
    ) -> List[str]:
        resolved_targets: set[str] = set()
        for match in _WIKILINK_RE.finditer(raw_text):
            target = match.group(1).strip().replace("\\", "/")
            if not target:
                continue
            target_md = target if target.lower().endswith(".md") else f"{target}.md"
            resolved = exact_index.get(target_md.lower()) or stem_index.get(Path(target_md).stem.lower())
            if resolved:
                resolved_targets.add(resolved)
        return sorted(resolved_targets)

    def read_note(self, rel_path: str) -> Dict[str, Any]:
        """Read a note and return its content, frontmatter, outgoing links, and backlinks."""
        note_path = self._resolve_safe_path(rel_path)
        if not note_path.is_file():
            raise FileNotFoundError(f"Note not found: {rel_path}")

        norm_rel = note_path.relative_to(self.vault_dir).as_posix()
        raw_text = note_path.read_text(encoding="utf-8")
        frontmatter, _ = self._parse_note(raw_text)

        notes = self.list_tree()
        exact_index, stem_index = self._build_link_indexes(notes)
        outgoing = self._extract_outgoing_links(raw_text, exact_index, stem_index)

        backlinks: List[str] = []
        for other_rel in notes:
            if other_rel == norm_rel:
                continue
            other_text = (self.vault_dir / other_rel).read_text(encoding="utf-8")
            if norm_rel in self._extract_outgoing_links(other_text, exact_index, stem_index):
                backlinks.append(other_rel)

        return {
            "path": norm_rel,
            "frontmatter": frontmatter,
            "content": raw_text,
            "outgoing_links": outgoing,
            "backlinks": sorted(backlinks),
        }

    def get_graph(self) -> Dict[str, Any]:
        """Build a node/edge link graph across all Markdown notes in the vault."""
        notes = self.list_tree()
        exact_index, stem_index = self._build_link_indexes(notes)

        nodes = [
            {
                "id": rel,
                "label": Path(rel).stem,
                "category": Path(rel).parent.as_posix() if Path(rel).parent.as_posix() != "." else "",
            }
            for rel in notes
        ]
        edges: List[Dict[str, str]] = []
        for src in notes:
            raw_text = (self.vault_dir / src).read_text(encoding="utf-8")
            for dst in self._extract_outgoing_links(raw_text, exact_index, stem_index):
                edges.append({"source": src, "target": dst})

        return {"nodes": nodes, "edges": edges}
