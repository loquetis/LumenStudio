$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
python -m pytest tests/unit tests/integration tests/model_manager tests/e2e --cov=app --cov-report=term-missing
python scripts/check_coverage.py
