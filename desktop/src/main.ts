/**
 * Electron main process — CRYPTO AI SCALPER PRO.
 *
 * Responsibilities (spec sections 08/09):
 * - Secure BrowserWindow (contextIsolation, no nodeIntegration, sandbox).
 * - Spawn and supervise the Python backend as a child process on loopback.
 * - Generate a per-session token; hand it to the renderer ONLY through the
 *   preload bridge (never via page JS globals in production path).
 * - Graceful shutdown of the backend child on quit; single-instance lock.
 *
 * NO trading functionality, NO exchange keys (spec section 56).
 */

import { app, BrowserWindow, dialog, ipcMain } from "electron";
import { spawn, spawnSync, type ChildProcess } from "child_process";
import { randomBytes } from "crypto";
import { existsSync } from "fs";
import path from "path";
import { defaultAllowedOrigins, isNavigationAllowed } from "./navigation_guard";
import { RestartPolicy } from "./restart_policy";

const BACKEND_PORT = Number(process.env.CAI_BACKEND_PORT ?? 8420);
const SESSION_TOKEN = randomBytes(32).toString("base64url");
const isDev = !app.isPackaged;

let backendProcess: ChildProcess | null = null;
let mainWindow: BrowserWindow | null = null;
let backendReady = false;

// Supervised backend restart (audit AUD-DESKTOP-001): bounded retries with
// exponential backoff; a run that stayed healthy for STABLE_UPTIME_MS resets
// the budget so a long-lived backend always gets a fresh one.
const STABLE_UPTIME_MS = 30_000;
const restartPolicy = new RestartPolicy({
  maxAttempts: 5,
  baseDelayMs: 1000,
  maxDelayMs: 30000,
});
let shuttingDown = false;
let restartTimer: NodeJS.Timeout | null = null;
let backendStartedAt = 0;

function backendBaseUrl(): string {
  return `http://127.0.0.1:${BACKEND_PORT}`;
}

function resolvePython(): { cmd: string; args: string[] } {
  const backendDir = isDev
    ? path.join(__dirname, "..", "..", "backend")
    : path.join(process.resourcesPath, "backend");
  const venvWin = path.join(backendDir, ".venv", "Scripts", "python.exe");
  const venvPosix = path.join(backendDir, ".venv", "bin", "python");
  if (process.platform === "win32" && existsSync(venvWin)) {
    return { cmd: venvWin, args: ["-m", "uvicorn", "app.main:app"] };
  }
  if (existsSync(venvPosix)) {
    return { cmd: venvPosix, args: ["-m", "uvicorn", "app.main:app"] };
  }
  // Fallback to system python (venv should exist after SETUP.bat).
  const cmd = process.platform === "win32" ? "python" : "python3";
  return { cmd, args: ["-m", "uvicorn", "app.main:app"] };
}

/** Packaged-layout path of the venv interpreter (backend/.venv/...). */
function venvPythonPath(backendDir: string): string {
  return process.platform === "win32"
    ? path.join(backendDir, ".venv", "Scripts", "python.exe")
    : path.join(backendDir, ".venv", "bin", "python");
}

type BootstrapResult =
  | { ok: true }
  | { ok: false; reason: "no-python" | "failed"; detail: string };

/**
 * First run of a packaged copy (user request 2026-12-23: «щоб програма
 * сама розуміла, що є проблема, і запускала підготовку при старті»).
 * Same steps as scripts/SETUP_TARGET.bat: probe a real Python 3.11+
 * (the WindowsApps store alias is rejected by the version check), create
 * backend/.venv, install requirements. Python itself cannot be
 * auto-installed — its absence is reported honestly.
 */
function bootstrapBackend(backendDir: string): BootstrapResult {
  const venvPy = venvPythonPath(backendDir);
  if (existsSync(venvPy)) return { ok: true };

  const candidates: Array<{ cmd: string; prefix: string[] }> =
    process.platform === "win32"
      ? [
          { cmd: "python", prefix: [] },
          { cmd: "py", prefix: ["-3"] },
        ]
      : [
          { cmd: "python3", prefix: [] },
          { cmd: "python", prefix: [] },
        ];
  let interpreter: { cmd: string; prefix: string[] } | null = null;
  for (const candidate of candidates) {
    const probe = spawnSync(candidate.cmd, [...candidate.prefix, "--version"], {
      windowsHide: true,
      encoding: "utf8",
    });
    const out = `${probe.stdout ?? ""}${probe.stderr ?? ""}`;
    const match = /Python (\d+)\.(\d+)/.exec(out);
    const major = Number(match?.[1] ?? 0);
    const minor = Number(match?.[2] ?? 0);
    if (
      probe.status === 0 &&
      match &&
      (major > 3 || (major === 3 && minor >= 11))
    ) {
      interpreter = candidate;
      break;
    }
  }
  if (!interpreter) return { ok: false, reason: "no-python", detail: "" };

  console.log("[main] перший запуск: створюю backend\\.venv …");
  const venv = spawnSync(
    interpreter.cmd,
    [...interpreter.prefix, "-m", "venv", path.join(backendDir, ".venv")],
    { cwd: backendDir, windowsHide: true, encoding: "utf8" },
  );
  if (venv.status !== 0 || !existsSync(venvPy)) {
    const detail = `${venv.stderr ?? ""}${venv.stdout ?? ""}`.trim().slice(0, 600);
    return { ok: false, reason: "failed", detail };
  }

  console.log("[main] встановлюю залежності backend — 1-2 хвилини …");
  const pip = spawnSync(
    venvPy,
    [
      "-m",
      "pip",
      "install",
      "--quiet",
      "-r",
      path.join(backendDir, "requirements.txt"),
    ],
    { cwd: backendDir, windowsHide: true, encoding: "utf8" },
  );
  if (pip.status !== 0) {
    const detail = `${pip.stderr ?? ""}${pip.stdout ?? ""}`.trim().slice(0, 600);
    return { ok: false, reason: "failed", detail };
  }
  console.log("[main] backend готовий");
  return { ok: true };
}

function startBackend(): void {
  const backendDir = isDev
    ? path.join(__dirname, "..", "..", "backend")
    : path.join(process.resourcesPath, "backend");

  if (!isDev && !existsSync(venvPythonPath(backendDir))) {
    console.log("[main] venv не знайдено — перший запуск, готую backend");
    const choice = dialog.showMessageBoxSync({
      type: "info",
      buttons: ["Встановити", "Скасувати"],
      defaultId: 0,
      cancelId: 1,
      title: "Перший запуск",
      message: "Потрібно встановити компоненти backend",
      detail:
        "Створю середовище Python і встановлю залежності: 1-2 хвилини, потрібен інтернет.\n\n" +
        "Python 3.11+ має бути встановлено (python.org).",
    });
    if (choice !== 0) {
      dialog.showMessageBoxSync({
        type: "warning",
        buttons: ["Добре"],
        title: "Backend не запущено",
        message: "Без компонентів backend дані не оновлюватимуться.",
        detail:
          "Щоб підготувати застосунок пізніше: встановіть Python 3.11+ і запустіть " +
          "resources\\scripts\\SETUP_TARGET.bat, потім відкрийте застосунок ще раз.",
      });
      return;
    }
    const boot = bootstrapBackend(backendDir);
    if (!boot.ok) {
      dialog.showMessageBoxSync({
        type: "error",
        buttons: ["Вийти"],
        title: "Не вдалося підготувати backend",
        message:
          boot.reason === "no-python"
            ? "Python 3.11+ не знайдено"
            : "Помилка встановлення залежностей",
        detail:
          (boot.detail ? `${boot.detail}\n\n` : "") +
          "Встановіть Python 3.11+ з python.org (прапорець «Add to PATH») або запустіть " +
          "resources\\scripts\\SETUP_TARGET.bat вручну, потім відкрийте застосунок ще раз.",
      });
      app.exit(1);
      return;
    }
  }

  const { cmd, args } = resolvePython();

  backendProcess = spawn(
    cmd,
    [...args, "--host", "127.0.0.1", "--port", String(BACKEND_PORT)],
    {
      cwd: backendDir,
      env: {
        ...process.env,
        CAI_SESSION_TOKEN: SESSION_TOKEN,
        CAI_BACKEND_PORT: String(BACKEND_PORT),
        // CAI_DATA_DIR is deliberately NOT set here. Electron's userData
        // resolves to ...\Roaming\Electron in dev runs (no productName),
        // which would split settings/logs away from START.bat's
        // APPDATA\CryptoAIScalperPro (user log 2026-12-22). Python's
        // default_data_dir() owns the path; an explicit CAI_DATA_DIR from
        // the environment still passes through via ...process.env.
      },
      stdio: ["ignore", "pipe", "pipe"],
      windowsHide: true,
    },
  );

  backendStartedAt = Date.now();
  backendProcess.stdout?.on("data", (chunk: Buffer) => {
    console.log(`[backend] ${chunk.toString().trimEnd()}`);
  });
  backendProcess.stderr?.on("data", (chunk: Buffer) => {
    console.error(`[backend] ${chunk.toString().trimEnd()}`);
  });
  backendProcess.on("exit", (code) => {
    console.log(`[backend] exited with code ${code}`);
    backendProcess = null;
    backendReady = false;
    if (shuttingDown) return; // intentional shutdown — no restart
    handleBackendExit(code);
  });
}

/** Decide between a bounded restart and an explicit recoverable error. */
function handleBackendExit(code: number | null): void {
  if (Date.now() - backendStartedAt >= STABLE_UPTIME_MS) {
    restartPolicy.recordSuccess(); // long-lived run: fresh retry budget
  }
  const decision = restartPolicy.recordExit();
  if (decision.action === "restart") {
    console.warn(
      `[main] backend exited (code ${code}); restart #${decision.attempt} in ${decision.delayMs}ms`,
    );
    restartTimer = setTimeout(() => {
      restartTimer = null;
      startBackend();
      void waitForBackend().then((ok) => {
        backendReady = ok;
        if (ok) console.log("[main] backend recovered");
        else console.error("[main] backend not ready after restart");
      });
    }, decision.delayMs);
    return;
  }
  console.error("[main] backend restart attempts exhausted");
  void offerBackendRestart();
}

/** Exhausted retries: surface an explicit recoverable error (audit AUD-DESKTOP-001). */
async function offerBackendRestart(): Promise<void> {
  if (!mainWindow) return;
  const { response } = await dialog.showMessageBox(mainWindow, {
    type: "error",
    buttons: ["Перезапустити backend", "Залишитись без backend"],
    defaultId: 0,
    cancelId: 1,
    title: "Crypto AI Scalper Pro",
    message: "Python backend аварійно завершився і не відновився після кількох спроб.",
    detail:
      "Допоки backend недоступний, UI показуватиме «недоступний». Можна спробувати перезапустити зараз.",
  });
  if (response === 0) {
    restartPolicy.reset();
    startBackend();
    void waitForBackend().then((ok) => {
      backendReady = ok;
    });
  }
}

async function waitForBackend(timeoutMs = 20000): Promise<boolean> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const res = await fetch(`${backendBaseUrl()}/api/health`, {
        headers: { "X-Session-Token": SESSION_TOKEN },
      });
      if (res.ok) return true;
    } catch {
      /* not up yet */
    }
    await new Promise((r) => setTimeout(r, 300));
  }
  return false;
}

function createWindow(): void {
  mainWindow = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 1024,
    minHeight: 640,
    backgroundColor: "#05070d",
    show: false,
    autoHideMenuBar: true,
    // Dark native caption bar: the Windows accent color (system orange on
    // the user's machine) clashed with the terminal theme — the overlay
    // keeps real, working min/max/close buttons on a themed strip. The
    // web header doubles as the drag region (-webkit-app-region: drag).
    titleBarStyle: "hidden",
    titleBarOverlay: {
      color: "#070a11",
      symbolColor: "#dfe7f2",
      height: 36,
    },
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      // DevTools only when EXPLICITLY requested via CAI_DEVTOOLS=1 — a
      // production-like build must not ship an open devTools surface
      // (round-4 audit AUD-17).
      devTools: isDev && process.env.CAI_DEVTOOLS === "1",
      preload: path.join(__dirname, "preload.js"),
    },
  });

  // Deny arbitrary navigation AND every new window (spec section 09).
  // External links are never opened from the app either — that is a
  // social-engineering surface; the user pastes URLs themselves
  // (round-4 audit AUD-17).
  mainWindow.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
  mainWindow.webContents.on("will-navigate", (event, url) => {
    // Exact-origin allowlist (audit AUD-SEC-002): parse the URL and compare
    // scheme/host/port precisely — prefix checks accept userinfo bypasses
    // like http://127.0.0.1:8420@attacker.example/.
    const allowed = defaultAllowedOrigins(backendBaseUrl());
    if (!isNavigationAllowed(url, { allowedOrigins: allowed })) {
      event.preventDefault();
    }
  });

  mainWindow.once("ready-to-show", () => mainWindow?.show());

  // Load strategy with fallback (user report 2026-12-21: blank window +
  // "Failed to load URL" when the vite dev server was not running).
  // dev: 127.0.0.1:5173 first, then the built files; if neither exists the
  // window shows an instructive Ukrainian page instead of staying black.
  // Dev layout: frontend/dist sits next to desktop/ (the repo checkout).
  // Packaged: frontend/dist ships via extraResources at
  // resources/frontend/dist (electron-builder build config).
  const builtIndexHtml =
    [
      path.join(__dirname, "..", "..", "frontend", "dist", "index.html"),
      path.join(process.resourcesPath, "frontend", "dist", "index.html"),
    ].find((p) => existsSync(p)) ??
    path.join(__dirname, "..", "..", "frontend", "dist", "index.html");
  const errorPageUrl =
    "data:text/html;charset=utf-8," +
    encodeURIComponent(
      "<!doctype html><meta charset='utf-8'>" +
        "<body style='background:#0e1117;color:#e8eaed;font-family:sans-serif;padding:2rem'>" +
        "<h1>Не вдалося завантажити інтерфейс</h1>" +
        "<p>Frontend не знайдено: dev-сервер 127.0.0.1:5173 недоступний, " +
        "а збірки frontend/dist немає.</p>" +
        "<p>Запустіть scripts\\BUILD.bat (збірка) або scripts\\START.bat " +
        "(dev-сервер), потім повторіть запуск Electron.</p>" +
        "</body>",
    );
  let fallbackUsed = false;
  mainWindow.webContents.on(
    "did-fail-load",
    (_event, errorCode, _description, _url, isMainFrame) => {
      // -3 = ABORTED (superseded navigation) — not a real failure.
      if (!isMainFrame || errorCode === -3 || fallbackUsed) return;
      fallbackUsed = true;
      if (existsSync(builtIndexHtml)) {
        void mainWindow?.loadFile(builtIndexHtml);
      } else {
        void mainWindow?.loadURL(errorPageUrl);
      }
    },
  );

  const loadUi = async (): Promise<void> => {
    if (isDev) {
      // Probe the dev server BEFORE loadURL (user log 2026-12-22 18:30):
      // a failed loadURL makes Electron print an internal
      // "Failed to load URL ... ERR_CONNECTION_REFUSED" warning that a
      // .catch cannot suppress, and the retry navigation pair surfaces as
      // ERR_ABORTED (-3). When vite is down we go straight to the built
      // files — one clear line, no warning, no abort.
      const devUp = await fetch("http://127.0.0.1:5173", {
        signal: AbortSignal.timeout(750),
      })
        .then((res) => res.ok)
        .catch(() => false);
      if (devUp) {
        try {
          await mainWindow?.loadURL("http://127.0.0.1:5173");
          return;
        } catch (err: unknown) {
          console.warn(
            "[main] dev UI 127.0.0.1:5173 не завантажився — fallback на frontend/dist:",
            err instanceof Error ? err.message : err,
          );
        }
      } else {
        console.warn(
          "[main] dev UI 127.0.0.1:5173 недоступний — fallback на frontend/dist (vite не запущено)",
        );
      }
    }
    if (existsSync(builtIndexHtml)) {
      await mainWindow?.loadFile(builtIndexHtml);
    } else {
      await mainWindow?.loadURL(errorPageUrl);
    }
  };
  void loadUi().catch((err: unknown) => {
    console.error("[main] не вдалося завантажити UI:", err);
  });

  mainWindow.on("closed", () => {
    mainWindow = null;
  });
}

// --- IPC: backend info for our own windows -------------------------------
// The token in this response is consumed ONLY by the preload (isolated
// world); the public bridge never returns it to page JS (audit AUD-SEC-001).
ipcMain.handle("cai:get-backend-info", (event) => {
  const sender = event.sender;
  if (!mainWindow || sender !== mainWindow.webContents) {
    throw new Error("Unauthorized IPC caller");
  }
  return {
    port: BACKEND_PORT,
    baseUrl: backendBaseUrl(),
    ready: backendReady,
    // Per-session loopback capability token (not an exchange secret).
    token: SESSION_TOKEN,
  };
});

// Single-instance lock: protects against a second trading engine (spec 55).
const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.focus();
    }
  });

  app.whenReady().then(async () => {
    startBackend();
    backendReady = await waitForBackend();
    if (!backendReady) {
      console.error("[main] backend failed to become ready within timeout");
    }
    createWindow();

    app.on("activate", () => {
      if (BrowserWindow.getAllWindows().length === 0) createWindow();
    });
  });

  app.on("window-all-closed", () => {
    if (process.platform !== "darwin") app.quit();
  });

  app.on("before-quit", () => {
    shuttingDown = true;
    if (restartTimer) {
      clearTimeout(restartTimer);
      restartTimer = null;
    }
    if (backendProcess && backendProcess.pid) {
      backendProcess.kill();
      backendProcess = null;
    }
  });
}
