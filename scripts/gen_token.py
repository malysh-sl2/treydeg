"""Generate the per-launch session token for START.bat (audit AUD-02).

Lives in its own file on purpose: an inline `python -c "..."` inside a .bat
line forces cmd to parse nested quotes/parentheses, which broke on the
user's Windows 11 (\"The syntax of the command is incorrect.\", 2026-12-22).
Here cmd only ever sees a plain `python.exe scripts\\gen_token.py > file`.

Writes the token to stdout; the caller reads it back with `for /f` and
deletes the temp file immediately. The token itself is never logged.
"""

from __future__ import annotations

import secrets

print(secrets.token_urlsafe(32))
