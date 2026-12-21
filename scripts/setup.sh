#!/usr/bin/env bash
# Install local dependencies (Linux/macOS). Windows: SETUP.bat
set -euo pipefail
cd "$(dirname "$0")/.."

echo "[1/3] Backend venv + deps"
if [[ ! -x backend/.venv/bin/python ]]; then
  python3 -m venv backend/.venv
fi
backend/.venv/bin/pip install --quiet --upgrade pip
backend/.venv/bin/pip install --quiet -r backend/requirements.txt
echo "      OK"

echo "[2/3] Frontend deps"
(cd frontend && npm install --no-audit --no-fund)
echo "      OK"

echo "[3/3] Desktop deps (skip Electron binary download in sandbox)"
(cd desktop && ELECTRON_SKIP_BINARY_DOWNLOAD=1 npm install --no-audit --no-fund)
echo "      OK"

echo "DONE. Next: scripts/run_tests.sh or scripts/start.sh"
