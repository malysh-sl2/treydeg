#!/usr/bin/env bash
# Start backend + frontend dev server (Linux/macOS). Windows: START.bat
set -uo pipefail
cd "$(dirname "$0")/.."

if [[ ! -x backend/.venv/bin/python ]]; then
  echo "MISSING backend/.venv — run scripts/setup.sh first"; exit 1
fi

# Per-run session token (round-4 audit AUD-02): a fresh random value is
# generated for EVERY launch and exported to backend + vite — no literal
# secret exists in the repository. An explicitly exported CAI_SESSION_TOKEN
# still wins (manual runs).
if [ -z "${CAI_SESSION_TOKEN:-}" ]; then
  CAI_SESSION_TOKEN="$(backend/.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(32))')"
  export CAI_SESSION_TOKEN
fi

echo "[1/2] Starting backend on 127.0.0.1:8420 ..."
(cd backend && .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8420) &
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
VITE_SESSION_TOKEN="$CAI_SESSION_TOKEN" npm run dev &
FRONTEND_PID=$!

# Kill BOTH children on exit — otherwise an orphaned vite keeps 5173 busy
# (round-4 audit P-07). Bracket patterns never match this script itself.
trap 'kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; pkill -f "[b]in/vite" 2>/dev/null; pkill -f "[u]vicorn app.main:app" 2>/dev/null' EXIT INT TERM
wait
