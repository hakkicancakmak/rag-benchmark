"""Dataset loader for corpus documents and labeled evaluation queries."""

from __future__ import annotations

import json
from pathlib import Path

from .models import Document, QueryItem


def load_corpus(path: Path) -> list[Document]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    docs: list[Document] = []
    for item in raw:
        relations = [
            (str(r[0]), str(r[1]), str(r[2]))
            for r in item.get("relations", [])
            if isinstance(r, list) and len(r) == 3
        ]
        docs.append(
            Document(
                id=str(item["id"]),
                title=str(item["title"]),
                domain=str(item["domain"]),
                language=item["language"],
                entities=[str(e) for e in item.get("entities", [])],
                relations=relations,
                content=str(item["content"]),
            )
        )
    return docs


def load_queries(path: Path) -> list[QueryItem]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [
        QueryItem(
            id=str(item["id"]),
            category=item["category"],
            language=item["language"],
            query=str(item["query"]),
            relevant_chunk_ids=[str(c) for c in item["relevant_chunk_ids"]],
            notes=str(item.get("notes", "")),
        )
        for item in raw
    ]
