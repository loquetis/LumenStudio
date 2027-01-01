#!/usr/bin/env python3
"""Fake nvidia-smi for CI machines without a GPU."""

import sys

print("NVIDIA GeForce RTX 3070, 1900, 8192, 12, 48, 45.0")
sys.exit(0)
