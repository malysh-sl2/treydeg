#!/usr/bin/env bash
# Stop locally started backend/frontend dev processes.
pkill -f "uvicorn app.main:app" 2>/dev/null && echo "backend stopped" || echo "backend not running"
pkill -f "vite" 2>/dev/null && echo "vite stopped" || echo "vite not running"
exit 0
