"""Fake TTS script used inside a temporary venv layout."""

from __future__ import annotations

import argparse
import math
import struct
import sys
import time
import wave
from pathlib import Path


def write_wav(path: Path, seconds: float = 0.4, rate: int = 16000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(seconds * rate)
    with wave.open(str(path), "w") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        frames = b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 220 * i / rate))) for i in range(n))
        handle.writeframes(frames)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--text", default="")
    parser.add_argument("--out", required=True)
    parser.add_argument("--fail", action="store_true")
    args = parser.parse_args()
    print("tts loading model", flush=True)
    print("progress 10%", flush=True)
    time.sleep(0.05)
    print("chunk 1/2", flush=True)
    print("progress 60%", flush=True)
    if args.fail:
        print("error: fake tts failed", flush=True)
        return 2
    write_wav(Path(args.out))
    print("progress 100%", flush=True)
    print(f"wrote {args.out} text={args.text}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
