"""
RAG leve: trechos da pasta `knowledge/` na raiz do repositório, ranqueados por
sobreposição lexical com a última pergunta do utilizador (sem embeddings).
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from app.models.schemas import ChatMessage

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_KNOWLEDGE_DIR = _REPO_ROOT / "knowledge"


def _normalize(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn")


def _tokenize(text: str) -> set[str]:
    raw = re.findall(r"[\wáàâãéêíóôõúç]+", _normalize(text), flags=re.IGNORECASE)
    return {w for w in raw if len(w) >= 2}


@lru_cache(maxsize=1)
def _load_chunks() -> list[str]:
    chunks: list[str] = []
    if not _KNOWLEDGE_DIR.is_dir():
        return chunks
    for path in sorted(_KNOWLEDGE_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            continue
        parts = re.split(r"\n(?=## )", text)
        for p in parts:
            p = p.strip()
            if p:
                chunks.append(p)
    return chunks


def _query_from_messages(messages: list[ChatMessage]) -> str:
    user_lines: list[str] = []
    for m in messages:
        if m.role == "user" and m.content.strip():
            user_lines.append(m.content.strip())
    if not user_lines:
        return ""
    # Últimas mensagens do utilizador (mais peso na mais recente)
    tail = user_lines[-3:]
    return " ".join(tail)


def _score_chunk(query_tokens: set[str], chunk: str) -> float:
    if not query_tokens:
        return 0.0
    chunk_tokens = _tokenize(chunk)
    if not chunk_tokens:
        return 0.0
    inter = query_tokens & chunk_tokens
    # Jaccard leve
    union = query_tokens | chunk_tokens
    return len(inter) / len(union) if union else 0.0


def retrieve_context(messages: list[ChatMessage], top_k: int = 4) -> str:
    """
    Devolve trechos: sempre o primeiro bloco (visão geral) + os melhores por
    sobreposição com a pergunta. Sem pergunta ainda, envia os primeiros blocos.
    """
    chunks = _load_chunks()
    if not chunks:
        return ""

    query = _query_from_messages(messages)
    qt = _tokenize(query)

    if not qt:
        return "\n\n---\n\n".join(chunks[: min(top_k, len(chunks))])

    scored: list[tuple[float, int, str]] = [
        (_score_chunk(qt, ch), i, ch) for i, ch in enumerate(chunks)
    ]
    scored.sort(key=lambda x: (-x[0], x[1]))

    selected: list[str] = []
    seen: set[int] = set()

    selected.append(chunks[0])
    seen.add(0)

    for _s, idx, ch in scored:
        if len(selected) >= top_k:
            break
        if idx in seen:
            continue
        selected.append(ch)
        seen.add(idx)

    return "\n\n---\n\n".join(selected)


def build_augmented_system_prompt(messages: list[ChatMessage], base_system: str) -> str:
    ctx = retrieve_context(messages)
    if not ctx.strip():
        return base_system
    return (
        f"{base_system}\n\n---\n\n"
        "## Contexto interno (use apenas para factos sobre a Orbita Mentoria)\n\n"
        f"{ctx}\n\n"
        "---\n"
        "Instrução: para dados concretos (preços, prazos, regras), baseie-se "
        "estritamente no contexto acima. Se algo não estiver no contexto, diga que "
        "não tem essa informação no material oficial e ofereça o contacto de demo."
    )
