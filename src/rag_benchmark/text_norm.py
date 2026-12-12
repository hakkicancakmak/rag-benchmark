"""Multilingual (Turkish + English) text normalization for BM25/FTS5 and token estimates."""

from __future__ import annotations

import re
import unicodedata

TR_MAP = str.maketrans(
    {
        "İ": "i",
        "I": "i",
        "ı": "i",
        "Ş": "s",
        "ş": "s",
        "Ğ": "g",
        "ğ": "g",
        "Ü": "u",
        "ü": "u",
        "Ö": "o",
        "ö": "o",
        "Ç": "c",
        "ç": "c",
    }
)

TOKEN_RE = re.compile(r"[a-z0-9_/-]{2,}")

STOPWORDS = {
    # Turkish common stop words
    "ve", "veya", "ile", "icin", "gibi", "daha", "olan", "olarak", "bir", "bu", "su", "o",
    "hangi", "nedir", "nasil", "neden", "kac", "ne", "mi", "mu", "mı", "mü", "da", "de",
    "ki", "ya", "en", "her", "tum", "tüm", "ise", "ama", "fakat", "ancak", "uzerinde",
    "uzerinden", "gore", "sonra", "once", "kadar", "olur", "oldugunda", "icinde", "arada",
    # English common stop words
    "the", "and", "for", "that", "this", "with", "from", "what", "when", "where", "which",
    "how", "why", "does", "are", "was", "were", "can", "into", "over", "under", "between",
    "than", "then", "also", "its", "their", "our", "your", "not", "only", "during", "before",
    "after", "without", "within", "using", "used", "about", "many", "much", "long", "often",
}


def normalize_for_index(text: str) -> str:
    """Fold Turkish diacritics and normalize Unicode into ASCII-friendly searchable tokens."""
    folded = text.translate(TR_MAP).lower()
    decomposed = unicodedata.normalize("NFKD", folded)
    ascii_text = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    # Keep underscores inside error codes (`err_settlement_409`), normalize dashes to spaces too
    cleaned = re.sub(r"[^a-z0-9_\-\s]", " ", ascii_text)
    tokens: list[str] = []
    for raw_tok in cleaned.split():
        tok = raw_tok.strip("-_")
        if len(tok) < 2:
            continue
        tokens.append(tok)
        # Also index sub-parts of hyphenated/underscored identifiers for partial matching
        if "-" in tok or "_" in tok:
            for part in re.split(r"[-_]+", tok):
                if len(part) >= 2 and part != tok:
                    tokens.append(part)
    return " ".join(tokens)


def extract_query_terms(query: str) -> list[str]:
    """Extract deduplicated normalized search terms for SQLite FTS5 BM25 queries."""
    norm = normalize_for_index(query)
    seen: set[str] = set()
    terms: list[str] = []
    for tok in norm.split():
        if tok in STOPWORDS or len(tok) < 2:
            continue
        if tok not in seen:
            seen.add(tok)
            terms.append(tok)
    if not terms:
        terms = [tok for tok in norm.split() if len(tok) >= 2]
    return terms


def estimate_tokens(text: str) -> int:
    """Conservative ~4 chars/token estimate used for embedding token accounting."""
    return max(1, (len(text) + 3) // 4)
