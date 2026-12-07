"""Serve the compiled dashboard and API from one local process with two listeners."""

import os
import socket
import sys
from contextlib import ExitStack
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[1]


def main():
    load_dotenv(ROOT / ".env")
    sys.path.insert(0, str(ROOT))
    from backend.app.main import app

    bundle = ROOT / "frontend/dist"
    if not (bundle / "index.html").is_file():
        raise SystemExit(
            "Build the dashboard with npm --prefix frontend run build or run setup."
        )
    app.mount("/", StaticFiles(directory=bundle, html=True), name="dashboard")
    api_port = int(os.getenv("API_PORT", "8000"))
    ui_port = int(os.getenv("UI_PORT", "5173"))
    with ExitStack() as stack:
        listeners = []
        for port in dict.fromkeys([api_port, ui_port]):
            sock = stack.enter_context(
                socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            )
            if os.name == "nt":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", port))
            except OSError as error:
                raise SystemExit(
                    f"Cannot bind localhost port {port}. Check API_PORT and UI_PORT in .env. {error}"
                ) from error
            listeners.append(sock)
        print(
            f"Dashboard http://localhost:{ui_port}   API http://localhost:{api_port}/docs",
            flush=True,
        )
        server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", port=api_port, access_log=False)
        )
        server.run(sockets=listeners)
        return 0 if server.started else 1


if __name__ == "__main__":
    sys.exit(main())
