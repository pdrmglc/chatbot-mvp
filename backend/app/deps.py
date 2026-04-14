"""
Ponto único de injeção do LLM. Para RAG: envolva o provedor ou pré-processe messages aqui.

Com OPENAI_API_KEY definido, usa OpenAI (modelo OPENAI_MODEL, padrão gpt-5.4-mini).
Sem chave, usa MockLLMProvider para desenvolvimento local.
"""

import os

from app.services.llm import LLMProvider, MockLLMProvider, OpenAILLMProvider

_llm: LLMProvider | None = None


def get_llm() -> LLMProvider:
    global _llm
    if _llm is None:
        if os.environ.get("OPENAI_API_KEY", "").strip():
            _llm = OpenAILLMProvider()
        else:
            _llm = MockLLMProvider()
    return _llm


def set_llm(provider: LLMProvider) -> None:
    """Útil em testes ou ao trocar implementação em runtime."""
    global _llm
    _llm = provider
