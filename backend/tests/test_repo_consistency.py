"""Repository consistency guards (audit AUD-MATRIX-001, AUD-START-001).

- REQUIREMENTS_MATRIX.md summary numbers must match requirements.csv exactly
  (the test fails on any drift between the human and machine sources).
- DATA-004 (duplicate/gap detection) may not claim TESTED/VERIFIED without
  an actual duplicate/gap test present in backend/tests.
- START.bat must launch uvicorn from the backend directory and keep its
  timeout message consistent with the real retry budget (static check; a
  real Windows run stays USER-verified — see KNOWN_ISSUES).
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
STATUS_COLUMNS = ("VERIFIED", "TESTED", "IN_PROGRESS", "BLOCKED", "DEFERRED", "NOT_STARTED")


def load_requirements() -> list[dict[str, str]]:
    raw = (REPO_ROOT / "requirements.csv").read_text(encoding="utf-8")
    lines = [line for line in raw.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    return list(csv.DictReader(lines))


def test_requirements_csv_rows_are_well_formed():
    """Every row must fill the full header (short rows silently shift columns)."""
    raw = (REPO_ROOT / "requirements.csv").read_text(encoding="utf-8")
    lines = [line for line in raw.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    rows = list(csv.reader(lines))
    header = rows[0]
    assert len(header) == 13, f"unexpected header width: {header}"
    for line_no, row in enumerate(rows[1:], start=2):
        assert len(row) == len(header), (
            f"requirements.csv line ~{line_no} ({row[0] if row else '?'}) "
            f"has {len(row)} fields, expected {len(header)}: {row}"
        )


def group_of(stage: str) -> str:
    stage = stage.strip()
    if stage == "00":
        return "00"
    if stage in ("01", "02"):
        return "01–02"
    if stage.isdigit() and 3 <= int(stage) <= 14:
        return "03–14"
    return "P1–P3"


def expected_summary(rows: list[dict[str, str]]) -> dict[str, dict[str, int]]:
    groups: dict[str, dict[str, int]] = {}
    for row in rows:
        group = group_of(row["stage"])
        counts = groups.setdefault(group, {"Всього": 0, **{s: 0 for s in STATUS_COLUMNS}})
        counts["Всього"] += 1
        status = row["status"].strip()
        assert status in STATUS_COLUMNS, f"Unknown status {status!r} for {row['id']}"
        counts[status] += 1
    total = {key: 0 for key in ("Всього", *STATUS_COLUMNS)}
    for counts in groups.values():
        for key in total:
            total[key] += counts[key]
    groups["Разом"] = total
    return groups


def parse_md_summary() -> dict[str, dict[str, int]]:
    raw = (REPO_ROOT / "REQUIREMENTS_MATRIX.md").read_text(encoding="utf-8")
    section = raw.split("## Підсумок", 1)[1].split("\n---", 1)[0]
    parsed: dict[str, dict[str, int]] = {}
    for line in section.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) != 8:
            continue
        label = cells[0].replace("*", "").strip()
        label = re.sub(r"\s*\(P0\)\s*$", "", label)
        if label in ("Етап",) or set(label) <= set("-: "):
            continue
        try:
            values = [int(cell.replace("*", "").strip()) for cell in cells[1:]]
        except ValueError:
            continue
        parsed[label] = dict(zip(("Всього", *STATUS_COLUMNS), values))
    return parsed


def test_matrix_summary_matches_requirements_csv():
    rows = load_requirements()
    assert len(rows) == 55, f"Expected 55 requirements, found {len(rows)}"
    expected = expected_summary(rows)
    actual = parse_md_summary()
    assert actual, "Summary table not found under '## Підсумок' in REQUIREMENTS_MATRIX.md"
    assert set(actual) == set(expected), (
        f"Summary groups differ: md={sorted(actual)} csv={sorted(expected)}"
    )
    for group, expected_counts in expected.items():
        assert actual[group] == expected_counts, (
            f"Summary row {group!r} drifted from requirements.csv: "
            f"md={actual[group]} csv={expected_counts}"
        )
    # Internal consistency: status columns must sum to the row total.
    for group, counts in actual.items():
        assert sum(counts[s] for s in STATUS_COLUMNS) == counts["Всього"], (
            f"Statuses do not sum to total for group {group!r}: {counts}"
        )


def test_data004_requires_actual_duplicate_gap_tests():
    """DATA-004 must not claim TESTED/VERIFIED without duplicate/gap tests."""
    rows = {row["id"]: row for row in load_requirements()}
    data004 = rows["DATA-004"]
    status = data004["status"].strip()
    if status not in ("TESTED", "VERIFIED"):
        return  # honest status: not implemented yet (see limitations column)
    tests_dir = REPO_ROOT / "backend" / "tests"
    sources = "\n".join(
        path.read_text(encoding="utf-8") for path in sorted(tests_dir.glob("test_*.py"))
    )
    assert re.search(r"def test_\w*(duplicate|gap|dedup)", sources, re.IGNORECASE), (
        "DATA-004 claims TESTED/VERIFIED but no duplicate/gap test exists "
        "in backend/tests (audit AUD-MATRIX-001)"
    )


def test_start_bat_launches_backend_from_module_dir():
    """AUD-START-001: uvicorn must run with cwd=backend (app package lives there)."""
    text = (REPO_ROOT / "scripts" / "START.bat").read_text(encoding="utf-8")
    assert "cd /d backend &&" in text, "START.bat must cd into backend before uvicorn"
    assert "uvicorn app.main:app" in text
    # Child window must stay open on early exit so the user sees the error.
    assert "backend_exited.flag" in text, "START.bat must detect early child exit"
    assert "& pause" in text


def test_start_bat_timeout_message_matches_retry_budget():
    """The advertised timeout must equal the actual retry budget (no '15 s' vs 50 loops)."""
    text = (REPO_ROOT / "scripts" / "START.bat").read_text(encoding="utf-8")
    match = re.search(r'set "MAX_TRIES=(\d+)"', text)
    assert match, "START.bat must declare MAX_TRIES"
    assert "if %TRIES% GEQ %MAX_TRIES%" in text, "Loop bound must use MAX_TRIES"
    assert "%MAX_TRIES% с" in text, "Timeout message must use MAX_TRIES, not a literal"
    assert not re.search(r"за \d+ с", text), "Hard-coded timeout seconds found in message"


def test_all_bat_files_use_crlf():
    """cmd.exe aborts .bat files with bare LF line endings (proven in practice)."""
    for bat in sorted((REPO_ROOT / "scripts").glob("*.bat")):
        data = bat.read_bytes()
        bare_lf = sum(
            1 for i, b in enumerate(data) if b == 10 and (i == 0 or data[i - 1] != 13)
        )
        assert bare_lf == 0, f"{bat.name} has {bare_lf} bare LF line endings"


def test_run_electron_bat_guards():
    """RUN_ELECTRON.bat must point at build/repair steps, not fail cryptically."""
    text = (REPO_ROOT / "scripts" / "RUN_ELECTRON.bat").read_text(encoding="utf-8")
    assert "BUILD.bat" in text, "must tell the user to build first"
    assert "npm start" in text
    # Functional check (actual `require('electron')`), not just folder existence:
    # a partial download leaves dist/ but crashes at startup.
    assert 'node -e "require(\'electron\')"' in text
    assert "FIX_ELECTRON.bat" in text, "must point at the repair script"
    # Freshness guard: a stale desktop/dist re-creates the old pre-9dcefaa
    # console symptoms (user log 22.12.2026 20:02 - ran without pull/BUILD:
    # ERR_CONNECTION_REFUSED + data_dir=Roaming\Electron).
    assert "джерело новіше за зібрані файли" in text, "must warn on stale build"


def test_fix_electron_bat_guards():
    """FIX_ELECTRON.bat must clear skip-flags, reinstall and verify the binary."""
    text = (REPO_ROOT / "scripts" / "FIX_ELECTRON.bat").read_text(encoding="utf-8")
    assert "ELECTRON_SKIP_BINARY_DOWNLOAD" in text, "must neutralize the skip flag"
    assert "npm install electron" in text, "must reinstall the electron package"
    # install.js writes path.txt only after a successful download; the mere
    # existence of dist/ is NOT proof (npm 11 allowScripts blocks postinstall).
    assert "path.txt" in text, "must verify the file install.js writes"
    assert "RUN_ELECTRON.bat" in text, "must point at the next step"


def test_fix_electron_v4_multi_attempt():
    """FIX_ELECTRON v4: path.txt is the success criterion, not exit code 0.

    Regression for the v3 failure mode: install.js exited 0 without writing
    path.txt and the mirror attempt was skipped. v4 must (1) treat only
    path.txt/exe presence as success, (2) bypass npm allowScripts by running
    install.js directly, (3) fall back to a raw curl+tar zip download that
    does not involve install.js at all, and (4) dump diagnostics on failure.
    """
    text = (REPO_ROOT / "scripts" / "FIX_ELECTRON.bat").read_text(encoding="utf-8")
    # (1) success = path.txt, checked before goto :verify
    assert 'if exist "desktop\\node_modules\\electron\\path.txt" goto :verify' in text
    assert "npm install-scripts approve electron" in text, "must approve the policy"
    # (2) direct install.js with mirror retry
    assert "node node_modules\\electron\\install.js" in text
    assert "ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/" in text
    # (3) raw zip fallback: dynamic version, curl, tar, no-newline path.txt
    assert "curl -L --fail" in text, "must download the zip directly"
    assert "tar -xf" in text, "must extract without install.js"
    assert "WriteAllText" in text, "must write path.txt without trailing newline"
    assert "for /f" in text and "package.json" in text, "must detect electron version"
    # (4) failure diagnostics
    assert "ДІАГНОСТИКА" in text or "діагностика" in text.lower()
    # RUN_ELECTRON must check the actual exe, not just folder existence
    run_text = (REPO_ROOT / "scripts" / "RUN_ELECTRON.bat").read_text(encoding="utf-8")
    assert "dist\\electron.exe" in run_text, "must check electron.exe exists"
    assert "FIX_ELECTRON.bat" in run_text, "must point at the fix script"


def test_electron_window_has_load_fallback():
    """Blank-window regression (user report 2026-12-21): loadURL(5173) failed
    while the vite server was down and the window stayed black with only
    'Failed to load URL'. main.ts must fall back to the built files and, if
    those are missing, show an instructive Ukrainian error page."""
    text = (REPO_ROOT / "desktop" / "src" / "main.ts").read_text(encoding="utf-8")
    assert "did-fail-load" in text, "must react to a failed initial load"
    assert "Не вдалося завантажити інтерфейс" in text, "UA error page required"
    assert "BUILD.bat" in text, "error page must point at the build script"
    assert "fallbackUsed" in text, "must not retry in a loop"
    # The dev loadURL rejection must be caught — otherwise Electron prints
    # an unhandled "ERR_CONNECTION_REFUSED" warning (user log 2026-12-22).
    assert "fallback на frontend/dist" in text, "loadURL must have a .catch"
    # Probe-before-loadURL (user log 2026-12-22 18:30): Electron's internal
    # "Failed to load URL" warning survives a .catch, and the failed-then-
    # retry navigation pair aborts with ERR_ABORTED (-3). vite must be
    # probed first; when it is down the built files load directly.
    assert "AbortSignal.timeout" in text, "must probe the dev server first"
    # Electron's userData (...\Roaming\Electron in dev) must NOT become the
    # backend data dir — settings/logs stay in APPDATA\CryptoAIScalperPro
    # (shared with START.bat).
    assert 'getPath("userData")' not in text, "userData must not be the data dir"


def test_launch_scripts_generate_random_session_token():
    """AUD-02: no literal session token may live in the launchers — each
    run must generate a fresh random token via secrets.token_urlsafe(32).

    Windows reads the token from scripts/gen_token.py (user failures
    2026-12-22: inline `python -c "..."` and `set /p VAR<file` both broke
    cmd parsing — neither form may return to START.bat).
    """
    bat = (REPO_ROOT / "scripts" / "START.bat").read_text(encoding="utf-8")
    sh = (REPO_ROOT / "scripts" / "start.sh").read_text(encoding="utf-8")
    gen = (REPO_ROOT / "scripts" / "gen_token.py").read_text(encoding="utf-8")
    for name, text in (("START.bat", bat), ("start.sh", sh)):
        assert "dev-live-token" not in text, (
            f"{name} still contains the literal dev-live-token (audit AUD-02)"
        )
    assert "gen_token.py" in bat, "START.bat must call scripts/gen_token.py"
    assert "token_urlsafe" in gen, "helper must generate the random token"
    assert "token_urlsafe" in sh, "start.sh generates inline (bash-safe)"
    # Fragile cmd-parsing forms must not come back (user regressions):
    assert "python.exe -c" not in bat, "no inline python -c in the batch file"
    assert "set /p CAI_SESSION_TOKEN" not in bat, "no set /p token read"


def test_security_and_binance_rows_state_limitations():
    """AUD-12: rows whose evidence has known limits must say so in the
    `limitations` column — a VERIFIED badge alone over-claims."""
    rows = {row["id"]: row for row in load_requirements()}
    for rid in ("SEC-001", "SEC-002", "BINANCE-007", "DATA-001"):
        assert rows[rid]["limitations"].strip(), (
            f"{rid} must fill the limitations column (round-4 audit AUD-12)"
        )


def test_favicon_assets_ship_with_the_app():
    """favicon.ico returned 404 in the user's console (2026-12-22): the
    icon must be declared in index.html AND present under public/."""
    html = (REPO_ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert 'rel="icon"' in html, "index.html must declare an icon"
    assert "favicon.svg" in html and "favicon.ico" in html
    for name in ("favicon.svg", "favicon.ico"):
        asset = REPO_ROOT / "frontend" / "public" / name
        assert asset.is_file() and asset.stat().st_size > 0, (
            f"frontend/public/{name} missing or empty"
        )


def test_packaging_electron_builder_config():
    """Test-stage NSIS installer (spec 62: first test build after stage 02/03,
    user decision 2026-12-22 «пакування»). Guards the electron-builder
    config, the BUILD.bat step 3, the 256px icon and the target setup."""
    pkg = json.loads((REPO_ROOT / "desktop" / "package.json").read_text(encoding="utf-8"))
    build = pkg["build"]
    assert build["appId"] == "com.cryptoaiscalperpro.desktop"
    assert "electron-builder" in pkg["devDependencies"], "must be installable"
    # NSIS, per-user, with a directory choice; no auto-run (target needs
    # SETUP_TARGET.bat first — backend venv does not exist yet).
    assert build["win"]["target"] == ["nsis"]
    assert build["nsis"]["oneClick"] is False
    assert build["nsis"]["perMachine"] is False
    assert build["nsis"]["runAfterFinish"] is False
    # Packaged layout: frontend UI, backend source (without venv/tests/logs)
    # and scripts (SETUP_TARGET) ship as extraResources.
    extra = json.dumps(build["extraResources"], ensure_ascii=False)
    assert "frontend/dist" in extra, "UI must ship"
    assert "backend" in extra, "backend source must ship"
    assert "scripts" in extra, "SETUP_TARGET.bat must ship"
    assert "!.venv/**" in extra, "venv must never be packaged"
    # 256px installer icon (BMP-ICO, 4 sizes).
    icon = REPO_ROOT / "desktop" / "build" / "icon.ico"
    assert icon.is_file() and icon.stat().st_size > 100_000, "icon.ico must hold 256px"
    # BUILD.bat step 3 actually packages (placeholder removed).
    bat = (REPO_ROOT / "scripts" / "BUILD.bat").read_text(encoding="utf-8")
    assert "electron-builder" in bat, "step 3 must run electron-builder"
    assert "У РОЗРОБЦІ" not in bat, "placeholder must be gone"
    # Ukrainian installer (user request 2026-12-22) + LCID 1058 for the
    # version resource; uk_UA is in electron-builder's bundled languages.
    assert "uk_UA" in build["nsis"].get("installerLanguages", []), "installer must be Ukrainian"
    assert build["nsis"].get("language") == "1058", "Ukrainian LCID"
    # Branded welcome/finish sidebar — the default nsis3-metro.bmp is what
    # the user called "жахлива картинка". MUI expects exactly 164x314.
    sidebar = REPO_ROOT / "desktop" / "build" / "installerSidebar.bmp"
    assert sidebar.is_file(), "branded sidebar must exist"
    hdr = sidebar.read_bytes()
    assert hdr[:2] == b"BM", "must be BMP"
    sw = int.from_bytes(hdr[18:22], "little", signed=True)
    sh = int.from_bytes(hdr[22:26], "little", signed=True)
    assert (sw, sh) == (164, 314), f"sidebar must be 164x314, got {sw}x{sh}"
    # First-run auto-SETUP (user request 2026-12-23): the packaged app must
    # detect a missing backend venv and prepare it itself — a copied
    # win-unpacked folder then works after a double-click (Python 3.11+
    # still required on the target PC; SETUP_TARGET.bat stays as manual
    # fallback).
    main_ts = (REPO_ROOT / "desktop" / "src" / "main.ts").read_text(encoding="utf-8")
    assert "bootstrapBackend" in main_ts, "must auto-prepare the venv on first run"
    assert "Перший запуск" in main_ts, "must ask consent before installing"
    assert "SETUP_TARGET.bat" in main_ts, "manual fallback must be referenced"
    # Sharp installer on HiDPI (user report «якість піксельна»).
    nsh = REPO_ROOT / "desktop" / "build" / "installer.nsh"
    assert nsh.is_file(), "installer.nsh must exist"
    assert "ManifestDPIAware" in nsh.read_text(encoding="utf-8"), "must be DPI-aware"
    # Target-machine one-shot setup (venv + requirements, no Node needed).
    setup_target = REPO_ROOT / "scripts" / "SETUP_TARGET.bat"
    assert setup_target.is_file()
    st = setup_target.read_text(encoding="utf-8")
    assert "backend\\requirements.txt" in st
    # Installer output must stay out of git.
    gi = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "dist-electron/" in gi
