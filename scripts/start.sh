#!/usr/bin/env bash
# Start backend + frontend dev server (Linux/macOS). Windows: START.bat
set -uo pipefail
cd "$(dirname "$0")/.."

if [[ ! -x backend/.venv/bin/python ]]; then
  echo "MISSING backend/.venv — run scripts/setup.sh first"; exit 1
fi

echo "[1/2] Starting backend on 127.0.0.1:8420 ..."
(cd backend && CAI_SESSION_TOKEN="${CAI_SESSION_TOKEN:-dev-live-token}" \
  .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8420) &
BACKEND_PID=$!

for i in $(seq 1 40); do
  if curl -sf http://127.0.0.1:8420/api/health >/dev/null 2>&1; then
    echo "[OK] backend health OK"; break
  fi
  sleep 0.5
  if [[ $i -eq 40 ]]; then echo "[FAIL] backend did not start"; kill $BACKEND_PID; exit 1; fi
done

echo "[2/2] Starting frontend dev server (http://127.0.0.1:5173) ..."
echo "      (VITE_SESSION_TOKEN must match CAI_SESSION_TOKEN for API calls)"
cd frontend
VITE_SESSION_TOKEN="${CAI_SESSION_TOKEN:-dev-live-token}" npm run dev &
FRONTEND_PID=$!

trap 'kill $BACKEND_PID $FRONTEND_PID 2>/dev/null' EXIT INT TERM
wait
