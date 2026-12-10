"""FastAPI backend for the ChatGPT-style Self-Learning AI Agent (Mem0)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Iterator

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.chat_store import ChatStore
from app.memory_service import MemoryService

OPENAI_MODELS = [
    {"id": "gpt-4o-mini", "label": "GPT-4o mini", "description": "Fast & cost-effective"},
    {"id": "gpt-4o", "label": "GPT-4o", "description": "Balanced flagship"},
    {"id": "gpt-4.1-mini", "label": "GPT-4.1 mini", "description": "Fast reasoning"},
    {"id": "gpt-4.1", "label": "GPT-4.1", "description": "High intelligence"},
]

DEFAULT_OLLAMA_MODELS = [
    {"id": "llama3.2", "label": "llama3.2 (Local)", "description": "Fast 3B local model"},
    {"id": "qwen2.5:3b", "label": "qwen2.5:3b (Local)", "description": "Strong local reasoning"},
    {"id": "mistral", "label": "mistral (Local)", "description": "7B general model"},
]

STATIC_DIR = Path(__file__).resolve().parent / "static"


class SettingsUpdateRequest(BaseModel):
    openai_api_key: str | None = None
    mem0_api_key: str | None = None
    clear_openai_key: bool = False
    clear_mem0_key: bool = False
    default_provider: str | None = None
    default_mode: str | None = None
    default_model: str | None = None
    ollama_base_url: str | None = None


class ConversationCreateRequest(BaseModel):
    user_id: str = "default_user"
    title: str = "New chat"
    model: str = "llama3.2"
    memory_mode: str = "oss"


class ConversationUpdateRequest(BaseModel):
    title: str | None = None
    model: str | None = None
    memory_mode: str | None = None


class ChatStreamRequest(BaseModel):
    conversation_id: str | None = None
    user_id: str = "default_user"
    message: str = Field(..., min_length=1)
    provider: str | None = None
    model: str | None = None
    memory_mode: str | None = None
    use_memory: bool = True


class ManualMemoryCreateRequest(BaseModel):
    user_id: str = "default_user"
    text: str = Field(..., min_length=1)
    mode: str = "oss"
    provider: str | None = None
    category: str = "manual"


def _sse_event(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _auto_title(text: str) -> str:
    cleaned = " ".join(text.strip().split())
    if len(cleaned) <= 44:
        return cleaned or "New chat"
    return f"{cleaned[:41]}..."


def _build_ollama_models(status: dict[str, Any]) -> list[dict[str, str]]:
    installed = status.get("ollama_chat_models") or []
    if not installed:
        return DEFAULT_OLLAMA_MODELS
    models: list[dict[str, str]] = [
        {"id": m, "label": f"{m} (Local)", "description": "Installed in Ollama"}
        for m in installed
    ]
    seen = {m.split(":")[0] for m in installed}
    for fallback in DEFAULT_OLLAMA_MODELS:
        if fallback["id"] not in installed and fallback["id"].split(":")[0] not in seen:
            models.append(fallback)
    return models


def create_app(
    *,
    chat_store: ChatStore | None = None,
    memory_service: MemoryService | None = None,
    env_path: str | Path = ".env",
) -> FastAPI:
    load_dotenv(env_path)

    data_dir = Path(os.getenv("DATA_DIR", "data"))
    store = chat_store or ChatStore(db_path=data_dir / "chats.db")
    mem_svc = memory_service or MemoryService(env_path=env_path, data_dir=data_dir)

    app = FastAPI(title="Self-Learning AI Agent (Mem0)", version="1.1.0")

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/")
    def serve_index() -> FileResponse:
        index_file = STATIC_DIR / "index.html"
        if not index_file.exists():
            raise HTTPException(status_code=404, detail="Frontend assets not found")
        return FileResponse(str(index_file))

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "status": mem_svc.get_status()}

    @app.get("/api/settings")
    def get_settings() -> dict[str, Any]:
        status = mem_svc.get_status()
        return {
            **status,
            "openai_models": OPENAI_MODELS,
            "ollama_models": _build_ollama_models(status),
            "models": OPENAI_MODELS,
            "users": store.list_users(),
        }

    @app.post("/api/settings")
    def update_settings(payload: SettingsUpdateRequest) -> dict[str, Any]:
        openai_val: str | None = None
        if payload.clear_openai_key:
            openai_val = ""
        elif payload.openai_api_key and payload.openai_api_key.strip():
            openai_val = payload.openai_api_key.strip()

        mem0_val: str | None = None
        if payload.clear_mem0_key:
            mem0_val = ""
        elif payload.mem0_api_key and payload.mem0_api_key.strip():
            mem0_val = payload.mem0_api_key.strip()

        status = mem_svc.update_settings(
            openai_api_key=openai_val,
            mem0_api_key=mem0_val,
            default_provider=payload.default_provider,
            default_mode=payload.default_mode,
            default_model=payload.default_model,
            ollama_base_url=payload.ollama_base_url,
        )
        return {
            **status,
            "openai_models": OPENAI_MODELS,
            "ollama_models": _build_ollama_models(status),
            "models": OPENAI_MODELS,
            "users": store.list_users(),
        }

    @app.get("/api/users")
    def list_users() -> dict[str, Any]:
        return {"users": store.list_users()}

    @app.get("/api/conversations")
    def list_conversations(user_id: str | None = Query(default=None)) -> dict[str, Any]:
        return {"conversations": store.list_conversations(user_id=user_id)}

    @app.post("/api/conversations")
    def create_conversation(payload: ConversationCreateRequest) -> dict[str, Any]:
        conv = store.create_conversation(
            user_id=payload.user_id.strip() or "default_user",
            title=payload.title.strip() or "New chat",
            model=payload.model,
            memory_mode=payload.memory_mode,
        )
        return {"conversation": conv}

    @app.patch("/api/conversations/{conversation_id}")
    def update_conversation(
        conversation_id: str,
        payload: ConversationUpdateRequest,
        user_id: str = Query(...),
    ) -> dict[str, Any]:
        updated = store.update_conversation(
            conversation_id,
            title=payload.title,
            model=payload.model,
            memory_mode=payload.memory_mode,
            user_id=user_id,
        )
        if not updated:
            raise HTTPException(status_code=404, detail="Conversation not found")
        return {"conversation": updated}

    @app.delete("/api/conversations/{conversation_id}")
    def delete_conversation(
        conversation_id: str, user_id: str = Query(...)
    ) -> dict[str, Any]:
        deleted = store.delete_conversation(conversation_id, user_id=user_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Conversation not found")
        return {"deleted": True}

    @app.get("/api/conversations/{conversation_id}/messages")
    def get_messages(
        conversation_id: str, user_id: str = Query(...)
    ) -> dict[str, Any]:
        conv = store.get_conversation(conversation_id, user_id=user_id)
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")
        return {
            "conversation": conv,
            "messages": store.list_messages(conversation_id),
        }

    @app.get("/api/memories")
    def list_memories(
        user_id: str = Query(default="default_user"),
        mode: str = Query(default="oss"),
        provider: str | None = Query(default=None),
        query: str | None = Query(default=None),
    ) -> dict[str, Any]:
        try:
            if query and query.strip():
                memories = mem_svc.search_memories(
                    query.strip(),
                    user_id=user_id,
                    mode=mode,
                    provider=provider,
                    limit=20,
                )
            else:
                memories = mem_svc.get_all_memories(
                    user_id=user_id,
                    mode=mode,
                    provider=provider,
                )
            return {"memories": memories, "error": None}
        except ValueError as exc:
            return {"memories": [], "error": str(exc)}
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.post("/api/memories")
    def create_manual_memory(payload: ManualMemoryCreateRequest) -> dict[str, Any]:
        try:
            added = mem_svc.add_memories(
                [{"role": "user", "content": payload.text.strip()}],
                user_id=payload.user_id,
                mode=payload.mode,
                provider=payload.provider,
                metadata={"category": payload.category, "source": "manual_ui"},
                infer=False,
            )
            return {"added": added}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.delete("/api/memories/{memory_id}")
    def remove_memory(
        memory_id: str,
        mode: str = Query(default="oss"),
        provider: str | None = Query(default=None),
    ) -> dict[str, Any]:
        try:
            mem_svc.delete_memory(memory_id, mode=mode, provider=provider)
            return {"deleted": True}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.delete("/api/memories")
    def clear_memories(
        user_id: str = Query(default="default_user"),
        mode: str = Query(default="oss"),
        provider: str | None = Query(default=None),
    ) -> dict[str, Any]:
        try:
            mem_svc.delete_all_memories(user_id=user_id, mode=mode, provider=provider)
            return {"deleted": True}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.post("/api/chat/stream")
    def stream_chat(payload: ChatStreamRequest) -> StreamingResponse:
        user_id = payload.user_id.strip() or "default_user"
        provider = (payload.provider or mem_svc.default_provider).lower()
        default_model = (
            mem_svc.ollama_default_model
            if provider == "ollama"
            else mem_svc.openai_default_model
        )
        model = payload.model or default_model
        memory_mode = payload.memory_mode or mem_svc.default_mode

        conv = (
            store.get_conversation(payload.conversation_id, user_id=user_id)
            if payload.conversation_id
            else None
        )
        if payload.conversation_id and conv is None:
            raise HTTPException(status_code=404, detail="Conversation not found")
        if conv is None:
            conv = store.create_conversation(
                user_id=user_id,
                title=_auto_title(payload.message),
                model=model,
                memory_mode=memory_mode,
            )
        else:
            existing_messages = store.list_messages(conv["id"])
            new_title = _auto_title(payload.message) if not existing_messages else None
            conv = (
                store.update_conversation(
                    conv["id"],
                    title=new_title,
                    model=model,
                    memory_mode=memory_mode,
                )
                or conv
            )

        conv_id = conv["id"]
        prior_messages = store.list_messages(conv_id)
        user_msg = store.add_message(conv_id, "user", payload.message.strip())

        def event_stream() -> Iterator[str]:
            yield _sse_event(
                "meta",
                {"conversation": conv, "user_message": user_msg},
            )

            recalled: list[dict[str, Any]] = []
            memory_warning: str | None = None

            if payload.use_memory:
                try:
                    recalled = mem_svc.search_memories(
                        payload.message,
                        user_id=user_id,
                        mode=memory_mode,
                        provider=provider,
                        limit=6,
                    )
                except Exception as exc:
                    memory_warning = f"Memory recall skipped: {exc}"

            yield _sse_event(
                "recalled",
                {"memories": recalled, "warning": memory_warning},
            )

            memory_lines = "\n".join(
                f"- {m['memory']}" for m in recalled if m.get("memory")
            )
            if memory_lines:
                system_prompt = (
                    "You are a helpful, concise AI assistant with long-term memory. "
                    "Use the verified facts below about the user naturally when relevant. "
                    "Format responses cleanly in Markdown.\n\n"
                    f"Known facts about this user:\n{memory_lines}"
                )
            else:
                system_prompt = (
                    "You are a helpful, concise AI assistant. Answer naturally and clearly. "
                    "Do not claim to remember previous conversations unless facts are provided. "
                    "Format responses cleanly in Markdown."
                )

            llm_messages: list[dict[str, str]] = [
                {"role": "system", "content": system_prompt}
            ]
            for msg in prior_messages[-16:]:
                if msg["role"] in ("user", "assistant"):
                    llm_messages.append({"role": msg["role"], "content": msg["content"]})
            llm_messages.append({"role": "user", "content": payload.message.strip()})

            chunks: list[str] = []
            try:
                client = mem_svc.get_chat_client(provider=provider)
                stream = client.chat.completions.create(
                    model=model,
                    messages=llm_messages,  # type: ignore[arg-type]
                    stream=True,
                )
                for chunk in stream:
                    if not chunk.choices:
                        continue
                    delta = chunk.choices[0].delta.content
                    if delta:
                        chunks.append(delta)
                        yield _sse_event("token", {"delta": delta})
            except Exception as exc:
                yield _sse_event("error", {"message": str(exc)})
                return

            full_reply = "".join(chunks).strip()
            yield _sse_event("text_done", {"content": full_reply})

            learned: list[dict[str, Any]] = []
            learn_warning: str | None = None

            if payload.use_memory and full_reply:
                try:
                    learned = mem_svc.add_memories(
                        [
                            {"role": "user", "content": payload.message.strip()},
                        ],
                        user_id=user_id,
                        mode=memory_mode,
                        provider=provider,
                        model=model,
                        metadata={"conversation_id": conv_id, "source": "chat_ui"},
                    )
                except Exception as exc:
                    learn_warning = f"Memory update skipped: {exc}"

            assistant_msg = store.add_message(
                conv_id,
                "assistant",
                full_reply,
                recalled_memories=recalled,
                learned_memories=learned,
            )

            yield _sse_event(
                "learned",
                {"memories": learned, "warning": learn_warning},
            )
            yield _sse_event(
                "done",
                {
                    "conversation": store.get_conversation(conv_id),
                    "assistant_message": assistant_msg,
                },
            )

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    return app


app = create_app()
