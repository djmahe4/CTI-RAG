import os
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from packages import config
from packages.plugins import ObsidianWikiManager

wiki = APIRouter(prefix="/wiki")


class WikiSyncRequest(BaseModel):
    category: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    content: str
    tags: Optional[List[str]] = None


def get_wiki_manager() -> ObsidianWikiManager:
    vault_dir = os.getenv("OBSIDIAN_VAULT_DIR", os.path.join(config.save_dir, "obsidian_vault"))
    return ObsidianWikiManager(vault_dir)


@wiki.post("/sync")
def sync_note(payload: WikiSyncRequest) -> Dict[str, Any]:
    manager = get_wiki_manager()
    try:
        rel_path = manager.write_note(
            category=payload.category,
            title=payload.title,
            content=payload.content,
            tags=payload.tags,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    note = manager.read_note(rel_path)
    frontmatter = note.get("frontmatter", {})
    obsidian_uri = (
        f"obsidian://open?vault={quote(manager.vault_dir.name, safe='')}"
        f"&file={quote(rel_path, safe='/')}"
    )
    return {
        "path": rel_path,
        "obsidian_uri": obsidian_uri,
        "mappings": {
            "cves": frontmatter.get("cves", []),
            "cwes": frontmatter.get("cwes", []),
            "ttps": frontmatter.get("ttps", []),
        },
    }


@wiki.get("/tree")
def get_tree() -> List[str]:
    return get_wiki_manager().list_tree()


@wiki.get("/note")
def get_note(path: str = Query(..., min_length=1)) -> Dict[str, Any]:
    try:
        return get_wiki_manager().read_note(path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@wiki.get("/graph")
def get_graph() -> Dict[str, Any]:
    return get_wiki_manager().get_graph()
