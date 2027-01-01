"""Fake whisper script used inside a temporary venv layout."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audio", default="")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    print("whisper loading small", flush=True)
    print("progress 40%", flush=True)
    time.sleep(0.04)
    text = "a red cube"
    Path(args.out).write_text(text + "\n", encoding="utf-8")
    print("progress 100%", flush=True)
    print(text, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
