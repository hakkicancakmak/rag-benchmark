"""Section-aware raw chunking (intentionally omits document title to mirror naive pipelines)."""

from __future__ import annotations

import re

from .models import Chunk, Document

SECTION_RE = re.compile(r"^##\s+(.+)$", re.MULTILINE)


def chunk_document_raw(doc: Document, max_chars: int = 500, overlap: int = 70) -> list[Chunk]:
    """Split document into raw chunks without injecting the parent document title.

    Mirrors standard naive RAG chunking where later sections often contain pronouns
    ('this service', 'bu bileşen') detached from the document header.
    """
    matches = list(SECTION_RE.finditer(doc.content))
    sections: list[tuple[str, str]] = []
    if not matches:
        sections.append(("Body", doc.content.strip()))
    else:
        for i, match in enumerate(matches):
            sec_title = match.group(1).strip()
            start = match.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(doc.content)
            body = doc.content[start:end].strip()
            if body:
                sections.append((sec_title, body))

    chunks: list[Chunk] = []
    chunk_idx = 0
    for sec_title, body in sections:
        text = f"{sec_title}\n{body}"
        if len(text) <= max_chars:
            chunks.append(
                Chunk(
                    id=f"{doc.id}#c{chunk_idx}",
                    doc_id=doc.id,
                    doc_title=doc.title,
                    section=sec_title,
                    index=chunk_idx,
                    text=text,
                    entities=[e for e in doc.entities if e.lower() in text.lower()],
                )
            )
            chunk_idx += 1
        else:
            pos = 0
            while pos < len(text):
                piece = text[pos : pos + max_chars].strip()
                if piece:
                    chunks.append(
                        Chunk(
                            id=f"{doc.id}#c{chunk_idx}",
                            doc_id=doc.id,
                            doc_title=doc.title,
                            section=sec_title,
                            index=chunk_idx,
                            text=piece,
                            entities=[e for e in doc.entities if e.lower() in piece.lower()],
                        )
                    )
                    chunk_idx += 1
                if pos + max_chars >= len(text):
                    break
                pos += max(1, max_chars - overlap)
    return chunks


def chunk_corpus_raw(docs: list[Document], max_chars: int = 500, overlap: int = 70) -> list[Chunk]:
    all_chunks: list[Chunk] = []
    for doc in docs:
        all_chunks.extend(chunk_document_raw(doc, max_chars=max_chars, overlap=overlap))
    return all_chunks
