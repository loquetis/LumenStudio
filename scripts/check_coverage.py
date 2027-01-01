"""Fail if core modules drop below the design coverage targets."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

CORE = {
    "app/registry.py": 90.0,
    "app/estimator.py": 90.0,
    "app/queue.py": 90.0,
    "app/arbiter.py": 90.0,
}


def main() -> int:
    subprocess.check_call(
        [
            sys.executable,
            "-m",
            "pytest",
            "tests/unit",
            "tests/integration",
            "tests/model_manager",
            "--cov=app",
            "--cov-report=json:coverage.json",
            "--cov-fail-under=85",
            "-q",
        ]
    )
    data = json.loads(Path("coverage.json").read_text(encoding="utf-8"))
    files = data.get("files") or {}
    failed = False
    for path, target in CORE.items():
        info = files.get(path) or files.get(path.replace("/", "\\"))
        if not info:
            # coverage json keys may be absolute
            match = next((v for k, v in files.items() if k.replace("\\", "/").endswith(path)), None)
            info = match
        if not info:
            print(f"MISSING coverage data for {path}")
            failed = True
            continue
        pct = float(info["summary"]["percent_covered"])
        print(f"{path}: {pct:.1f}% (need {target:.0f}%)")
        if pct + 1e-6 < target:
            failed = True
    overall = float(data["totals"]["percent_covered"])
    print(f"overall: {overall:.1f}% (need 85%)")
    if overall < 85:
        failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
