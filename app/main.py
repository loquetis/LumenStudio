"""Headless Lumen Studio engine. The WPF app owns the window and this process."""

from __future__ import annotations

import argparse
import os
import secrets
import socket
import sys
import threading
import time

from app.api import create_app
from app.studio import Studio
from app.version import APP_NAME, __version__


def find_free_port(host: str = "127.0.0.1") -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=f"{APP_NAME} engine {__version__}")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--data-dir", default=os.environ.get("LUMEN_DATA_DIR"))
    parser.add_argument("--token", default=os.environ.get("LUMEN_API_TOKEN") or "")
    parser.add_argument("--mock", action="store_true", help="Use mock engines (no GPU required)")
    parser.add_argument("--demo", action="store_true", help="Seed demo data and use mock engines")
    parser.add_argument("--headless", action="store_true", help="Kept for compatibility; the engine is always headless")
    parser.add_argument("--no-worker", action="store_true")
    return parser.parse_args(argv)


def serve(studio: Studio, host: str, port: int) -> None:
    import uvicorn

    app = create_app(studio)
    uvicorn.run(app, host=host, port=port, log_level="warning")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.host not in {"127.0.0.1", "localhost"}:
        print("Lumen Studio listens on 127.0.0.1 only.", file=sys.stderr)
        args.host = "127.0.0.1"
    token = args.token or secrets.token_urlsafe(24)
    os.environ["LUMEN_API_TOKEN"] = token
    studio = Studio(data_dir=args.data_dir, mock=args.mock or args.demo, demo=args.demo)
    if not args.no_worker:
        studio.start()
    port = args.port or find_free_port(args.host)
    thread = threading.Thread(target=serve, args=(studio, args.host, port), daemon=True)
    thread.start()
    deadline = time.time() + 15
    import httpx

    url = f"http://{args.host}:{port}"
    while time.time() < deadline:
        try:
            httpx.get(f"{url}/api/health", headers={"X-Lumen-Token": token}, timeout=0.4)
            break
        except Exception:
            time.sleep(0.1)
    print(f"LUMEN_READY port={port} token={token} version={__version__}", flush=True)
    try:
        while thread.is_alive():
            time.sleep(0.4)
    except KeyboardInterrupt:
        pass
    studio.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
