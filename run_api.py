#!/usr/bin/env python3
"""
Startup script for the Open Notebook API server.

With UI_PORT set, the same process also listens on that port, so the web
interface keeps its own address (8502) next to the API's (5055). Both ports
serve both.
"""

import os
import socket
import sys
from pathlib import Path

import uvicorn

# Add the current directory to Python path so imports work
current_dir = Path(__file__).parent
sys.path.insert(0, str(current_dir))


def listen(host: str, port: int) -> socket.socket:
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    # IPPROTO_TCP must be named: asyncio and uvloop turn off Nagle's algorithm
    # only on sockets that say so, and with it responses wait up to 40 ms.
    sock = socket.socket(family, socket.SOCK_STREAM, socket.IPPROTO_TCP)
    try:
        if os.name != "nt":  # on Windows this would allow a port already in use
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if host == "::":  # IPv4 too
            sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        sock.bind((host, port))
        sock.listen(2048)  # here, so that a port in use fails with our message
    except OSError as e:
        sock.close()
        raise SystemExit(f"Cannot listen on {host}:{port}: {e}") from e
    return sock


def main() -> None:
    host = os.getenv("API_HOST", "127.0.0.1")
    port = int(os.getenv("API_PORT", "5055"))
    ui_port = int(os.getenv("UI_PORT") or port)
    ui_host = os.getenv("FRONTEND_BIND_HOST") or host
    reload = os.getenv("API_RELOAD", "true").lower() == "true"

    print(f"Starting Open Notebook API server on {host}:{port}")
    print(f"Reload mode: {reload}")

    if ui_port == port:
        uvicorn.run(
            "api.main:app",
            host=host,
            port=port,
            reload=reload,
            reload_dirs=[str(current_dir)] if reload else None,
        )
        return

    if reload:
        raise SystemExit("UI_PORT needs API_RELOAD=false")
    print(f"Web interface on {ui_host}:{ui_port}")
    server = uvicorn.Server(uvicorn.Config("api.main:app", host=host, port=port))
    server.run(sockets=[listen(host, port), listen(ui_host, ui_port)])


if __name__ == "__main__":
    main()
