#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "🚀 Starting PDF Progress Parser with UV..."

# UV handles venv creation, dependency sync, and running automatically
# No need to manually activate or use pip
uv sync

uv run streamlit run app.py \
    --server.port=8501 \
    --server.address=0.0.0.0
