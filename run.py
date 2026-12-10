"""Single-command launcher for the Mem0 Self-Learning AI Agent web UI."""

from __future__ import annotations

import os
import webbrowser
from threading import Timer

import uvicorn


def main() -> None:
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    url = f"http://{host}:{port}"

    if os.getenv("NO_BROWSER", "").lower() not in ("1", "true", "yes"):
        Timer(1.2, lambda: webbrowser.open(url)).start()

    print(f"Starting Mem0 Self-Learning AI Agent UI at {url}")
    uvicorn.run("app.server:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()

