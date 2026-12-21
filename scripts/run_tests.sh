#!/usr/bin/env bash
# Full test run (Linux/macOS dev). Windows: RUN_TESTS.bat
set -uo pipefail
cd "$(dirname "$0")/.."
FAILED=0

echo "=== [1/3] Backend pytest ==="
if [[ -x backend/.venv/bin/python ]]; then
  (cd backend && .venv/bin/python -m pytest -q) || FAILED=1
else
  echo "MISSING backend/.venv — run scripts/setup.sh first"; FAILED=1
fi

echo "=== [2/3] Frontend typecheck + vitest ==="
if [[ -d frontend/node_modules ]]; then
  (cd frontend && npm run typecheck) || FAILED=1
  (cd frontend && npm test -- --run) || FAILED=1
else
  echo "MISSING frontend/node_modules"; FAILED=1
fi

echo "=== [3/3] Desktop typecheck + tests ==="
if [[ -x desktop/node_modules/.bin/tsc ]]; then
  (cd desktop && npm run typecheck) || FAILED=1
  (cd desktop && npm test) || FAILED=1
else
  echo "MISSING desktop/node_modules"; FAILED=1
fi

if [[ $FAILED -eq 0 ]]; then echo "ALL TESTS PASSED"; else echo "TESTS FAILED"; fi
exit $FAILED
