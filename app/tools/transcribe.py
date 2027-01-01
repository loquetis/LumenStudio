"""Runs inside the whisper venv. Usage: transcribe.py --audio FILE --out OUT.txt [--model small]"""

from __future__ import annotations

import argparse
import importlib.util
import os
import sys


def _add_cuda_dlls() -> None:
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    for pkg in ("nvidia.cublas", "nvidia.cudnn", "nvidia.cuda_nvrtc"):
        try:
            spec = importlib.util.find_spec(pkg)
            if spec and spec.submodule_search_locations:
                for path in spec.submodule_search_locations:
                    dll_dir = os.path.join(path, "bin")
                    if os.path.isdir(dll_dir) and hasattr(os, "add_dll_directory"):
                        os.add_dll_directory(dll_dir)
                        os.environ["PATH"] = dll_dir + os.pathsep + os.environ["PATH"]
        except Exception:
            pass


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audio", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--model", default="small")
    parser.add_argument("--language", default="")
    args = parser.parse_args()
    _add_cuda_dlls()
    from faster_whisper import WhisperModel

    try:
        model = WhisperModel(args.model, device="cuda", compute_type="float16")
        device = "cuda"
    except Exception:
        model = WhisperModel(args.model, device="cpu", compute_type="int8")
        device = "cpu"
    language = args.language or None
    segments, _info = model.transcribe(args.audio, language=language, beam_size=5)
    text = " ".join(segment.text.strip() for segment in segments).strip()
    with open(args.out, "w", encoding="utf-8") as handle:
        handle.write(text + "\n")
    print(f"whisper {device} progress 100%", flush=True)
    print(text, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
