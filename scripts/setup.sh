#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
pybin="${PYTHON:-}"
if [[ -z "$pybin" ]]; then
  for candidate in .venv/bin/python python3.12 python3.11 python3; do
    if command -v "$candidate" >/dev/null && "$candidate" -c 'import sys;sys.exit(sys.version_info[:2] not in [(3,11),(3,12)])'; then pybin="$candidate"; break; fi
  done
fi
[[ -n "$pybin" ]] || { echo 'Install Python 3.12 or 3.11, or set PYTHON.'; exit 1; }
"$pybin" -c 'import sys;sys.exit(sys.version_info[:2] not in [(3,11),(3,12)])'
node -e "const [a,b]=process.versions.node.split('.').map(Number);process.exit((a===22&&b>=12)||a===24||a>=26?0:1)"
[[ -x .venv/bin/python ]] || "$pybin" -m venv .venv
.venv/bin/python -m pip install pip==26.3
.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci --no-fund --no-audit
[[ -f .env ]] || cp .env.example .env
npm --prefix frontend run build
.venv/bin/python -c 'from backend.app.catalog import initialize;initialize()'
if command -v ollama >/dev/null; then
  ollama --version
  if [[ "${1:-}" == "--install-vision-model" ]]; then ollama pull qwen3-vl:2b-instruct; fi
else
  echo 'Optional vision runtime: https://ollama.com/download'
fi
echo 'Ready. Run bash scripts/start.sh and open http://localhost:5173 (or UI_PORT from .env).'

