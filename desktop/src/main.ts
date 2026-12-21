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

import { app, BrowserWindow, ipcMain, shell } from "electron";
import { spawn, type ChildProcess } from "child_process";
import { randomBytes } from "crypto";
import { existsSync } from "fs";
import path from "path";

const BACKEND_PORT = Number(process.env.CAI_BACKEND_PORT ?? 8420);
const SESSION_TOKEN = randomBytes(32).toString("base64url");
const isDev = !app.isPackaged;

let backendProcess: ChildProcess | null = null;
let mainWindow: BrowserWindow | null = null;
let backendReady = false;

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

function startBackend(): void {
  const { cmd, args } = resolvePython();
  const backendDir = isDev
    ? path.join(__dirname, "..", "..", "backend")
    : path.join(process.resourcesPath, "backend");

  backendProcess = spawn(
    cmd,
    [...args, "--host", "127.0.0.1", "--port", String(BACKEND_PORT)],
    {
      cwd: backendDir,
      env: {
        ...process.env,
        CAI_SESSION_TOKEN: SESSION_TOKEN,
        CAI_BACKEND_PORT: String(BACKEND_PORT),
        CAI_DATA_DIR:
          process.env.CAI_DATA_DIR ?? path.join(app.getPath("userData")),
      },
      stdio: ["ignore", "pipe", "pipe"],
      windowsHide: true,
    },
  );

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
  });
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
    backgroundColor: "#090d14",
    show: false,
    autoHideMenuBar: true,
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      devTools: isDev,
      preload: path.join(__dirname, "preload.js"),
    },
  });

  // Deny arbitrary navigation and new windows (spec section 09).
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith("https://")) void shell.openExternal(url);
    return { action: "deny" };
  });
  mainWindow.webContents.on("will-navigate", (event, url) => {
    const allowed = [
      backendBaseUrl(),
      "http://localhost:5173",
      "http://127.0.0.1:5173",
    ];
    if (!allowed.some((base) => url.startsWith(base))) {
      event.preventDefault();
    }
  });

  mainWindow.once("ready-to-show", () => mainWindow?.show());

  if (isDev) {
    void mainWindow.loadURL("http://127.0.0.1:5173");
  } else {
    const indexHtml = path.join(__dirname, "..", "..", "frontend", "dist", "index.html");
    void mainWindow.loadFile(indexHtml);
  }

  mainWindow.on("closed", () => {
    mainWindow = null;
  });
}

// --- IPC: expose backend info only to our own windows --------------------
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
    if (backendProcess && backendProcess.pid) {
      backendProcess.kill();
      backendProcess = null;
    }
  });
}
