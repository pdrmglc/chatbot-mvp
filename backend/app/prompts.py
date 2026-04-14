"""
Carrega o prompt de sistema a partir de `prompts/system.md` na raiz do repositório.

Prioridade: `OPENAI_SYSTEM_PROMPT` (env) > ficheiro; caminho do ficheiro: `SYSTEM_PROMPT_PATH` (opcional).
"""

import os
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_DEFAULT_MARKDOWN = _REPO_ROOT / "prompts" / "system.md"


def _read_prompt_file(path: Path) -> str:
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8").strip()


def get_system_prompt() -> str:
    override = os.environ.get("OPENAI_SYSTEM_PROMPT")
    if override is not None and override.strip():
        return override.strip()

    raw_path = os.environ.get("SYSTEM_PROMPT_PATH", "").strip()
    path = Path(raw_path) if raw_path else _DEFAULT_MARKDOWN
    if not path.is_absolute():
        path = _REPO_ROOT / path

    text = _read_prompt_file(path)
    if text:
        return text

    return "Você é um assistente útil. Responda de forma clara e objetiva em português."
