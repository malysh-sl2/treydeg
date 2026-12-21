#!/usr/bin/env bash
# Stop backend and frontend dev servers started via scripts/START.bat or
# scripts/start.sh.
#
# Patterns are deliberately narrow and self-match-proof (audit AUD3-012):
# the [x] bracket trick means `pkill -f` can never match the very command
# line running this script, and "[b]in/vite" only matches the Vite dev
# server binary paths (node_modules/vite/bin/vite.js or .bin/vite) instead
# of every process that merely contains the word "vite".
pkill -f "[u]vicorn app.main:app" 2>/dev/null
pkill -f "[b]in/vite" 2>/dev/null
echo "Stopped backend and frontend processes (if any were running)."
