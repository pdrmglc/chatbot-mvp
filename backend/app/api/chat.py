import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.deps import get_llm
from app.models.schemas import ChatMessage, ChatRequest, ChatResponse
from app.services.llm import LLMProvider

router = APIRouter(prefix="/api", tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
async def chat(
    body: ChatRequest,
    llm: LLMProvider = Depends(get_llm),
) -> ChatResponse:
    content = await llm.complete(body.messages)
    return ChatResponse(message=ChatMessage(role="assistant", content=content))


@router.post("/chat/stream")
async def chat_stream(
    body: ChatRequest,
    llm: LLMProvider = Depends(get_llm),
) -> StreamingResponse:
    """NDJSON: uma linha JSON por evento — `delta`, `done` ou `error`."""

    async def ndjson() -> AsyncIterator[bytes]:
        try:
            async for delta in llm.stream_complete(body.messages):
                line = json.dumps({"delta": delta}, ensure_ascii=False) + "\n"
                yield line.encode("utf-8")
            yield (json.dumps({"done": True}, ensure_ascii=False) + "\n").encode(
                "utf-8"
            )
        except Exception as e:  # noqa: BLE001
            yield (
                json.dumps({"error": str(e)}, ensure_ascii=False) + "\n"
            ).encode("utf-8")

    return StreamingResponse(
        ndjson(),
        media_type="application/x-ndjson",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
