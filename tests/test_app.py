"""API and SSE streaming tests for the Mem0 ChatGPT-style web app."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.chat_store import ChatStore
from app.memory_service import MemoryService
from app.server import create_app


class FakeMemoryService(MemoryService):
    """In-memory stub for Mem0 and OpenAI streaming during unit tests."""

    def __init__(self, env_path: Path, data_dir: Path) -> None:
        super().__init__(env_path=env_path, data_dir=data_dir)
        self._store: dict[str, list[dict]] = {}

    def get_chat_client(self, provider: str | None = None):  # type: ignore[override]
        class _FakeCompletions:
            @staticmethod
            def create(**kwargs):
                for piece in ["Hello ", "Ajinkya!"]:
                    yield SimpleNamespace(
                        choices=[SimpleNamespace(delta=SimpleNamespace(content=piece))]
                    )

        return SimpleNamespace(chat=SimpleNamespace(completions=_FakeCompletions()))

    def search_memories(
        self,
        query: str,
        user_id: str,
        *,
        mode: str = "oss",
        provider: str | None = None,
        limit: int = 6,
    ):
        return [
            m
            for m in self._store.get(user_id, [])
            if query.lower().split()[0] in m["memory"].lower()
        ][:limit] or self._store.get(user_id, [])[:limit]

    def add_memories(
        self,
        messages,
        user_id: str,
        *,
        mode: str = "oss",
        provider: str | None = None,
        model: str | None = None,
        metadata=None,
        infer: bool = True,
    ):
        user_text = next((m["content"] for m in messages if m["role"] == "user"), "")
        entry = {
            "id": f"mem-{len(self._store.get(user_id, [])) + 1}",
            "memory": f"User said: {user_text}",
            "score": 0.95,
            "metadata": metadata or {},
            "event": "ADD",
        }
        self._store.setdefault(user_id, []).append(entry)
        return [entry]

    def get_all_memories(
        self,
        user_id: str,
        *,
        mode: str = "oss",
        provider: str | None = None,
        limit: int = 100,
    ):
        return list(self._store.get(user_id, []))[:limit]

    def delete_memory(
        self,
        memory_id: str,
        *,
        mode: str = "oss",
        provider: str | None = None,
    ) -> bool:
        for uid, items in self._store.items():
            self._store[uid] = [m for m in items if m["id"] != memory_id]
        return True

    def delete_all_memories(
        self,
        user_id: str,
        *,
        mode: str = "oss",
        provider: str | None = None,
    ) -> bool:
        self._store[user_id] = []
        return True


def _build_client(tmp_path: Path) -> TestClient:
    env_file = tmp_path / ".env"
    store = ChatStore(db_path=tmp_path / "chats.db")
    mem_svc = FakeMemoryService(env_path=env_file, data_dir=tmp_path / "data")
    app = create_app(chat_store=store, memory_service=mem_svc, env_path=env_file)
    return TestClient(app)


def test_static_and_health(tmp_path: Path) -> None:
    client = _build_client(tmp_path)

    r_index = client.get("/")
    assert r_index.status_code == 200
    assert "Mem0 Assistant" in r_index.text

    assert client.get("/static/styles.css").status_code == 200
    assert client.get("/static/app.js").status_code == 200

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["ok"] is True


def test_settings_update_and_masking(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("MEM0_API_KEY", raising=False)
    monkeypatch.delenv("DEFAULT_LLM_PROVIDER", raising=False)
    monkeypatch.delenv("DEFAULT_MEMORY_MODE", raising=False)
    monkeypatch.delenv("DEFAULT_LLM_MODEL", raising=False)
    client = _build_client(tmp_path)
    res = client.post(
        "/api/settings",
        json={
            "openai_api_key": "sk-test-1234567890abcd",
            "default_provider": "openai",
            "default_mode": "cloud",
            "default_model": "gpt-4o",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["openai_configured"] is True
    assert data["openai_key_masked"] == "sk-t...abcd"
    assert data["default_provider"] == "openai"
    assert data["default_mode"] == "cloud"
    assert data["default_model"] == "gpt-4o"
    assert "sk-test-1234567890abcd" in (tmp_path / ".env").read_text(encoding="utf-8")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("DEFAULT_LLM_PROVIDER", raising=False)
    monkeypatch.delenv("DEFAULT_MEMORY_MODE", raising=False)
    monkeypatch.delenv("DEFAULT_LLM_MODEL", raising=False)


def test_conversation_crud_and_chat_stream(tmp_path: Path) -> None:
    client = _build_client(tmp_path)

    # Seed a memory manually
    r_mem = client.post(
        "/api/memories",
        json={"user_id": "ajinkya", "text": "Loves sci-fi movies", "mode": "oss"},
    )
    assert r_mem.status_code == 200
    assert len(r_mem.json()["added"]) == 1

    # Stream chat (auto-creates conversation)
    with client.stream(
        "POST",
        "/api/chat/stream",
        json={
            "user_id": "ajinkya",
            "message": "Recommend a movie for tonight",
            "model": "gpt-4o-mini",
            "memory_mode": "oss",
        },
    ) as stream_res:
        assert stream_res.status_code == 200
        body = "".join(stream_res.iter_text())

    assert "event: meta" in body
    assert "event: recalled" in body
    assert "event: token" in body
    assert "event: text_done" in body
    assert "event: learned" in body
    assert "event: done" in body

    # Parse done payload and verify SQLite saved conversation + messages + traces
    done_lines = [
        line for line in body.splitlines() if line.startswith("data:")
    ]
    done_payload = json.loads(done_lines[-1].replace("data:", "", 1).strip())
    conv_id = done_payload["conversation"]["id"]
    assert done_payload["assistant_message"]["content"] == "Hello Ajinkya!"
    assert len(done_payload["assistant_message"]["recalled_memories"]) >= 1
    assert len(done_payload["assistant_message"]["learned_memories"]) == 1

    # Verify list & rename & delete
    r_list = client.get("/api/conversations", params={"user_id": "ajinkya"})
    assert len(r_list.json()["conversations"]) == 1

    r_patch = client.patch(
        f"/api/conversations/{conv_id}?user_id=ajinkya", json={"title": "Movie Night"}
    )
    assert r_patch.json()["conversation"]["title"] == "Movie Night"

    r_msgs = client.get(
        f"/api/conversations/{conv_id}/messages", params={"user_id": "ajinkya"}
    )
    assert len(r_msgs.json()["messages"]) == 2

    # Delete one memory and clear remaining
    all_mems = client.get("/api/memories", params={"user_id": "ajinkya"}).json()["memories"]
    assert len(all_mems) == 2
    assert client.delete(f"/api/memories/{all_mems[0]['id']}").status_code == 200
    assert len(client.get("/api/memories", params={"user_id": "ajinkya"}).json()["memories"]) == 1
    assert client.delete("/api/memories", params={"user_id": "ajinkya"}).status_code == 200
    assert len(client.get("/api/memories", params={"user_id": "ajinkya"}).json()["memories"]) == 0

    assert client.delete(
        f"/api/conversations/{conv_id}", params={"user_id": "ajinkya"}
    ).status_code == 200
    assert len(client.get("/api/conversations", params={"user_id": "ajinkya"}).json()["conversations"]) == 0
