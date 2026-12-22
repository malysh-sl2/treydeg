"""Backend entry point: ``python -m app``.

Binds EXACTLY ``Settings.host`` / ``Settings.port`` — for the bundled
defaults that is 127.0.0.1 (loopback). The explicit host argument makes
the loopback bind a property of the process itself instead of a flag every
launcher must remember to pass (round-4 audit AUD-08; launchers keep their
explicit ``--host 127.0.0.1`` as defence in depth).
"""

from __future__ import annotations

import uvicorn

from app.config import Settings
from app.main import create_app


def main() -> None:
    settings = Settings.from_env()
    # create_app(settings) pins the SAME Settings instance the app uses, so
    # the bound port and the configured port cannot diverge.
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port)


if __name__ == "__main__":
    main()
