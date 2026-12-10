"""Unified Mem0 OSS + Cloud memory manager with Ollama (free local) and OpenAI support."""

from __future__ import annotations

import json
import os
import socket
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from dotenv import dotenv_values, set_key
from openai import OpenAI


def _is_port_open(host: str, port: int, timeout: float = 0.4) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _mask_secret(value: str | None) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}...{value[-4:]}"


def _normalize_memory_list(raw: Any) -> list[dict[str, Any]]:
    """Normalize Mem0 OSS/Cloud search & get_all responses into a consistent list of dicts."""
    if raw is None:
        return []
    items = raw.get("results", []) if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        return []
    normalized: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        text = item.get("memory") or item.get("data", {}).get("memory") or item.get("text") or ""
        normalized.append(
            {
                "id": item.get("id", ""),
                "memory": text,
                "score": item.get("score"),
                "metadata": item.get("metadata") or {},
                "categories": item.get("categories") or [],
                "created_at": item.get("created_at"),
                "updated_at": item.get("updated_at"),
                "event": item.get("event"),
            }
        )
    return normalized


class MemoryService:
    """Manages Mem0 OSS (Qdrant Docker or local disk) and Mem0 Cloud with Ollama or OpenAI."""

    def __init__(
        self,
        env_path: str | Path = ".env",
        data_dir: str | Path = "data",
    ) -> None:
        self.env_path = Path(env_path)
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)

        self._lock = threading.Lock()
        self._oss_memories: dict[str, Any] = {}
        self._cloud_client: Any | None = None
        self._openai_client: OpenAI | None = None
        self._ollama_chat_client: OpenAI | None = None

        os.environ.setdefault("MEM0_DIR", str((self.data_dir / ".mem0").resolve()))

        env_provider = (os.getenv("DEFAULT_LLM_PROVIDER") or "").strip().lower()
        if env_provider in ("ollama", "openai"):
            self.default_provider = env_provider
        else:
            self.default_provider = "openai" if self.openai_api_key else "ollama"

        self.default_mode: str = os.getenv("DEFAULT_MEMORY_MODE", "oss")
        self.ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
        self.ollama_embed_model: str = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
        self.ollama_default_model: str = os.getenv("DEFAULT_OLLAMA_MODEL", "llama3.2")
        self.openai_default_model: str = os.getenv("DEFAULT_LLM_MODEL", "gpt-4o-mini")
        self.default_model: str = (
            self.ollama_default_model
            if self.default_provider == "ollama"
            else self.openai_default_model
        )

        self.qdrant_host: str = os.getenv("QDRANT_HOST", "localhost")
        self.qdrant_port: int = int(os.getenv("QDRANT_PORT", "6333"))

    @property
    def openai_api_key(self) -> str:
        return (os.getenv("OPENAI_API_KEY") or "").strip()

    @property
    def mem0_api_key(self) -> str:
        return (os.getenv("MEM0_API_KEY") or "").strip()

    def inspect_ollama(self) -> dict[str, Any]:
        url = f"{self.ollama_base_url}/api/tags"
        try:
            with urllib.request.urlopen(url, timeout=2.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
            embed_base = self.ollama_embed_model.split(":")[0]
            embed_ready = any(m == self.ollama_embed_model or m.startswith(f"{embed_base}:") for m in models)
            chat_models = [m for m in models if not m.startswith(f"{embed_base}:") and m != embed_base]
            return {
                "ollama_running": True,
                "ollama_models": models,
                "ollama_chat_models": chat_models,
                "ollama_embed_ready": embed_ready,
                "ollama_chat_ready": len(chat_models) > 0,
            }
        except (urllib.error.URLError, OSError, ValueError):
            return {
                "ollama_running": False,
                "ollama_models": [],
                "ollama_chat_models": [],
                "ollama_embed_ready": False,
                "ollama_chat_ready": False,
            }

    def get_status(self) -> dict[str, Any]:
        docker_qdrant = _is_port_open(self.qdrant_host, self.qdrant_port)
        ollama_info = self.inspect_ollama()
        return {
            "openai_configured": bool(self.openai_api_key),
            "openai_key_masked": _mask_secret(self.openai_api_key),
            "mem0_cloud_configured": bool(self.mem0_api_key),
            "mem0_key_masked": _mask_secret(self.mem0_api_key),
            "docker_qdrant_reachable": docker_qdrant,
            "oss_backend": (
                f"Docker Qdrant ({self.qdrant_host}:{self.qdrant_port})"
                if docker_qdrant
                else f"Local Embedded Qdrant ({self.data_dir / 'qdrant_db'})"
            ),
            "default_provider": self.default_provider,
            "default_mode": self.default_mode,
            "default_model": self.default_model,
            "ollama_base_url": self.ollama_base_url,
            "ollama_embed_model": self.ollama_embed_model,
            **ollama_info,
        }

    def update_settings(
        self,
        *,
        openai_api_key: str | None = None,
        mem0_api_key: str | None = None,
        default_provider: str | None = None,
        default_mode: str | None = None,
        default_model: str | None = None,
        ollama_base_url: str | None = None,
        persist_to_env: bool = True,
    ) -> dict[str, Any]:
        with self._lock:
            if persist_to_env and not self.env_path.exists():
                self.env_path.write_text("", encoding="utf-8")

            if openai_api_key is not None:
                cleaned = openai_api_key.strip()
                os.environ["OPENAI_API_KEY"] = cleaned
                self._openai_client = None
                self._oss_memories.pop("openai", None)
                if persist_to_env:
                    set_key(str(self.env_path), "OPENAI_API_KEY", cleaned)

            if mem0_api_key is not None:
                cleaned = mem0_api_key.strip()
                os.environ["MEM0_API_KEY"] = cleaned
                self._cloud_client = None
                if persist_to_env:
                    set_key(str(self.env_path), "MEM0_API_KEY", cleaned)

            if default_provider in ("ollama", "openai"):
                self.default_provider = default_provider
                os.environ["DEFAULT_LLM_PROVIDER"] = default_provider
                if persist_to_env:
                    set_key(str(self.env_path), "DEFAULT_LLM_PROVIDER", default_provider)

            if default_mode in ("oss", "cloud"):
                self.default_mode = default_mode
                os.environ["DEFAULT_MEMORY_MODE"] = default_mode
                if persist_to_env:
                    set_key(str(self.env_path), "DEFAULT_MEMORY_MODE", default_mode)

            if ollama_base_url and ollama_base_url.strip():
                self.ollama_base_url = ollama_base_url.strip().rstrip("/")
                self._ollama_chat_client = None
                self._oss_memories.pop("ollama", None)
                os.environ["OLLAMA_BASE_URL"] = self.ollama_base_url
                if persist_to_env:
                    set_key(str(self.env_path), "OLLAMA_BASE_URL", self.ollama_base_url)

            if default_model and default_model.strip():
                self.default_model = default_model.strip()
                if self.default_provider == "ollama":
                    self.ollama_default_model = self.default_model
                    self._oss_memories.pop("ollama", None)
                    os.environ["DEFAULT_OLLAMA_MODEL"] = self.default_model
                    if persist_to_env:
                        set_key(str(self.env_path), "DEFAULT_OLLAMA_MODEL", self.default_model)
                else:
                    self.openai_default_model = self.default_model
                    os.environ["DEFAULT_LLM_MODEL"] = self.default_model
                    if persist_to_env:
                        set_key(str(self.env_path), "DEFAULT_LLM_MODEL", self.default_model)

        return self.get_status()

    def reload_from_env(self) -> None:
        if self.env_path.exists():
            values = dotenv_values(self.env_path)
            for k, v in values.items():
                if v is not None and k not in os.environ:
                    os.environ[k] = v

    def get_chat_client(self, provider: str | None = None) -> OpenAI:
        selected = (provider or self.default_provider).lower()
        if selected == "ollama":
            with self._lock:
                if self._ollama_chat_client is None:
                    self._ollama_chat_client = OpenAI(
                        base_url=f"{self.ollama_base_url}/v1",
                        api_key="ollama",
                    )
                return self._ollama_chat_client

        if not self.openai_api_key:
            raise ValueError(
                "OPENAI_API_KEY is not configured. Switch to Ollama (Free Local) in the top bar or add an OpenAI key in Settings."
            )
        with self._lock:
            if self._openai_client is None:
                self._openai_client = OpenAI(api_key=self.openai_api_key)
            return self._openai_client

    # Kept for backward compatibility
    def get_openai_client(self) -> OpenAI:
        return self.get_chat_client("openai")

    def _get_oss_memory(self, provider: str | None = None, model: str | None = None) -> Any:
        selected = (provider or self.default_provider).lower()
        if selected == "openai" and not self.openai_api_key:
            raise ValueError(
                "Mem0 OSS (OpenAI) requires OPENAI_API_KEY. Switch provider to Ollama (Free Local) or add a key in Settings."
            )

        with self._lock:
            if selected in self._oss_memories:
                return self._oss_memories[selected]

            from mem0 import Memory

            history_db = str((self.data_dir / f"mem0_history_{selected}.db").resolve())
            if _is_port_open(self.qdrant_host, self.qdrant_port):
                qdrant_cfg: dict[str, Any] = {
                    "host": self.qdrant_host,
                    "port": self.qdrant_port,
                }
            else:
                qdrant_path = str((self.data_dir / "qdrant_db").resolve())
                qdrant_cfg = {
                    "path": qdrant_path,
                    "on_disk": True,
                }

            if selected == "ollama":
                ollama_status = self.inspect_ollama()
                if not ollama_status["ollama_running"]:
                    raise ValueError(
                        f"Ollama is not running at {self.ollama_base_url}. Start it with 'ollama serve' in Terminal."
                    )
                chat_model = model or (
                    ollama_status["ollama_chat_models"][0]
                    if ollama_status["ollama_chat_models"]
                    else self.ollama_default_model
                )
                qdrant_cfg["collection_name"] = "mem0_ollama"
                qdrant_cfg["embedding_model_dims"] = 768
                config: dict[str, Any] = {
                    "vector_store": {"provider": "qdrant", "config": qdrant_cfg},
                    "llm": {
                        "provider": "ollama",
                        "config": {
                            "model": chat_model,
                            "ollama_base_url": self.ollama_base_url,
                            "temperature": 0.1,
                        },
                    },
                    "embedder": {
                        "provider": "ollama",
                        "config": {
                            "model": self.ollama_embed_model,
                            "ollama_base_url": self.ollama_base_url,
                        },
                    },
                    "history_db_path": history_db,
                }
            else:
                qdrant_cfg["collection_name"] = "mem0_openai"
                qdrant_cfg["embedding_model_dims"] = 1536
                config = {
                    "vector_store": {"provider": "qdrant", "config": qdrant_cfg},
                    "llm": {
                        "provider": "openai",
                        "config": {
                            "api_key": self.openai_api_key,
                            "model": "gpt-4o-mini",
                        },
                    },
                    "embedder": {
                        "provider": "openai",
                        "config": {
                            "api_key": self.openai_api_key,
                            "model": "text-embedding-3-small",
                        },
                    },
                    "history_db_path": history_db,
                }

            mem = Memory.from_config(config)
            self._oss_memories[selected] = mem
            return mem

    def _get_cloud_client(self) -> Any:
        if not self.mem0_api_key:
            raise ValueError(
                "MEM0_API_KEY is not configured. Add it in Settings or switch to Mem0 OSS."
            )
        with self._lock:
            if self._cloud_client is None:
                from mem0 import MemoryClient

                self._cloud_client = MemoryClient(api_key=self.mem0_api_key)
            return self._cloud_client

    def search_memories(
        self,
        query: str,
        user_id: str,
        *,
        mode: str = "oss",
        provider: str | None = None,
        limit: int = 6,
    ) -> list[dict[str, Any]]:
        if not query.strip():
            return []
        filters = {"user_id": user_id}
        if mode == "cloud":
            client = self._get_cloud_client()
            raw = client.search(query=query, filters=filters, top_k=limit)
            return _normalize_memory_list(raw)
        memory = self._get_oss_memory(provider=provider)
        raw = memory.search(query=query, filters=filters, top_k=limit)
        return _normalize_memory_list(raw)

    def add_memories(
        self,
        messages: list[dict[str, str]],
        user_id: str,
        *,
        mode: str = "oss",
        provider: str | None = None,
        model: str | None = None,
        metadata: dict[str, Any] | None = None,
        infer: bool = True,
    ) -> list[dict[str, Any]]:
        if mode == "cloud":
            client = self._get_cloud_client()
            raw = client.add(
                messages,
                user_id=user_id,
                metadata=metadata or {},
                infer=infer,
            )
            return _normalize_memory_list(raw)
        memory = self._get_oss_memory(provider=provider, model=model)
        raw = memory.add(
            messages,
            user_id=user_id,
            metadata=metadata or {},
            infer=infer,
        )
        return _normalize_memory_list(raw)

    def get_all_memories(
        self,
        user_id: str,
        *,
        mode: str = "oss",
        provider: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        filters = {"user_id": user_id}
        if mode == "cloud":
            client = self._get_cloud_client()
            raw = client.get_all(filters=filters, page_size=limit)
            return _normalize_memory_list(raw)
        memory = self._get_oss_memory(provider=provider)
        raw = memory.get_all(filters=filters, top_k=limit)
        return _normalize_memory_list(raw)

    def delete_memory(
        self,
        memory_id: str,
        *,
        mode: str = "oss",
        provider: str | None = None,
    ) -> bool:
        if mode == "cloud":
            client = self._get_cloud_client()
            client.delete(memory_id=memory_id)
            return True
        memory = self._get_oss_memory(provider=provider)
        memory.delete(memory_id=memory_id)
        return True

    def delete_all_memories(
        self,
        user_id: str,
        *,
        mode: str = "oss",
        provider: str | None = None,
    ) -> bool:
        if mode == "cloud":
            client = self._get_cloud_client()
            client.delete_all(user_id=user_id)
            return True
        memory = self._get_oss_memory(provider=provider)
        memory.delete_all(user_id=user_id)
        return True
