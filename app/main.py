"""Launch the local server and, on Windows, a native WebView2 window."""

from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time
import webbrowser

from app.api import create_app
from app.studio import Studio
from app.version import APP_NAME, __version__


def find_free_port(host: str = "127.0.0.1") -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=f"{APP_NAME} {__version__}")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--data-dir", default=os.environ.get("LUMEN_DATA_DIR"))
    parser.add_argument("--mock", action="store_true", help="Use mock engines (no GPU required)")
    parser.add_argument("--demo", action="store_true", help="Seed demo data and use mock engines")
    parser.add_argument("--headless", action="store_true", help="Serve the UI without opening a window")
    parser.add_argument("--browser", action="store_true", help="Open the system browser instead of WebView")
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
    studio = Studio(data_dir=args.data_dir, mock=args.mock or args.demo, demo=args.demo)
    if not args.no_worker:
        studio.start()
    port = args.port or find_free_port(args.host)
    url = f"http://{args.host}:{port}"
    thread = threading.Thread(target=serve, args=(studio, args.host, port), daemon=True)
    thread.start()
    deadline = time.time() + 15
    import httpx

    while time.time() < deadline:
        try:
            httpx.get(f"{url}/api/health", timeout=0.4)
            break
        except Exception:
            time.sleep(0.1)
    print(f"{APP_NAME} {__version__}  {url}", flush=True)
    if args.headless:
        try:
            while thread.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            studio.stop()
        return 0
    if args.browser or os.name != "nt":
        if not args.headless:
            try:
                webbrowser.open(url)
            except Exception:
                pass
        try:
            while thread.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            studio.stop()
        return 0
    try:
        import webview

        webview.create_window(f"{APP_NAME} {__version__}", url, width=1440, height=900)
        webview.start()
    except Exception:
        webbrowser.open(url)
        try:
            while thread.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
    studio.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
