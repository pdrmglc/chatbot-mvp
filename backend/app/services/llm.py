"""
Provedor de LLM: troque a implementação em deps.get_llm() sem alterar a API HTTP.

RAG (próximo passo): serviço que busca trechos no Supabase, monta o contexto
e chama o mesmo `complete()` ou um wrapper antes do provedor.
"""

import asyncio
import os
from collections.abc import AsyncIterator
from typing import Protocol

from openai import AsyncOpenAI

from app.models.schemas import ChatMessage
from app.prompts import get_system_prompt
from app.rag import build_augmented_system_prompt, retrieve_context


class LLMProvider(Protocol):
    async def complete(self, messages: list[ChatMessage]) -> str: ...

    def stream_complete(
        self, messages: list[ChatMessage]
    ) -> AsyncIterator[str]: ...


def _build_api_messages(messages: list[ChatMessage]) -> list[dict[str, str]]:
    base = get_system_prompt()
    sys_prompt = build_augmented_system_prompt(messages, base)
    api_messages: list[dict[str, str]] = []
    if sys_prompt:
        api_messages.append({"role": "system", "content": sys_prompt})
    for m in messages:
        if m.role not in ("user", "assistant", "system"):
            continue
        api_messages.append({"role": m.role, "content": m.content})
    return api_messages


class OpenAILLMProvider:
    """Chama a API Chat Completions da OpenAI (ex.: gpt-5.4-mini)."""

    def __init__(self) -> None:
        self._client = AsyncOpenAI()
        self._model = os.environ.get("OPENAI_MODEL", "gpt-5.4-mini")

    async def stream_complete(
        self, messages: list[ChatMessage]
    ) -> AsyncIterator[str]:
        api_messages = _build_api_messages(messages)
        stream = await self._client.chat.completions.create(
            model=self._model,
            messages=api_messages,
            stream=True,
        )
        async for chunk in stream:
            choice = chunk.choices[0] if chunk.choices else None
            if not choice or not choice.delta:
                continue
            piece = choice.delta.content
            if piece:
                yield piece

    async def complete(self, messages: list[ChatMessage]) -> str:
        parts: list[str] = []
        async for part in self.stream_complete(messages):
            parts.append(part)
        return "".join(parts)


class MockLLMProvider:
    """Resposta determinística para demo local sem API keys."""

    async def stream_complete(
        self, messages: list[ChatMessage]
    ) -> AsyncIterator[str]:
        last = next((m for m in reversed(messages) if m.role == "user"), None)
        text = (last.content if last else "").strip()
        ctx = retrieve_context(messages)
        ctx_note = f"Contexto RAG carregado ({len(ctx)} caracteres)." if ctx.strip() else "Sem ficheiros em `knowledge/`."
        if not text:
            full = (
                "Olá! Sou o assistente da **Orbita Mentoria** (demo). "
                f"{ctx_note} Envie uma pergunta sobre o programa — ou defina `OPENAI_API_KEY` para respostas completas."
            )
        else:
            full = (
                f"[Modo demo — sem `OPENAI_API_KEY`]\n\n"
                f"Pergunta recebida: {text}\n\n"
                f"{ctx_note} Com a chave configurada, o modelo usa o prompt + estes trechos para responder em tom comercial.\n\n"
                "**Próximo passo:** `export OPENAI_API_KEY=...` e reinicie o servidor."
            )
        chunk_size = 10
        for i in range(0, len(full), chunk_size):
            yield full[i : i + chunk_size]
            await asyncio.sleep(0.03)

    async def complete(self, messages: list[ChatMessage]) -> str:
        parts: list[str] = []
        async for part in self.stream_complete(messages):
            parts.append(part)
        return "".join(parts)
