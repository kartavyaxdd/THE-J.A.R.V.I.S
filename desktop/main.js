const path = require("path");
const fs = require("fs");
const http = require("http");
const os = require("os");
const { spawn } = require("child_process");
const {
  app,
  BrowserWindow,
  Menu,
  Tray,
  nativeImage,
  globalShortcut,
  ipcMain,
  dialog,
  clipboard,
  Notification,
  shell,
} = require("electron");
const Store = require("electron-store").default;

function resolveRepoRoot() {
  const candidates = [];
  if (app.isPackaged) {
    candidates.push(process.cwd());
    candidates.push(path.resolve(process.resourcesPath, "..", "..", ".."));
    candidates.push(path.resolve(path.dirname(process.execPath), "..", "..", ".."));
  } else {
    candidates.push(path.resolve(__dirname, ".."));
    candidates.push(process.cwd());
  }

  for (const candidate of candidates) {
    if (candidate && fs.existsSync(path.join(candidate, "app", "main.py"))) {
      return candidate;
    }
  }

  return path.resolve(__dirname, "..");
}

const ROOT_DIR = resolveRepoRoot();
const FRONTEND_DIR = app.isPackaged
  ? path.join(process.resourcesPath, "frontend")
  : path.join(ROOT_DIR, "new frontend", "dist");
const SHELL_LOG_PATH = path.join(ROOT_DIR, "runtime", "logs", "desktop-shell.log");
const FRONTEND_DEV_URL = process.env.JARVIS_DESKTOP_DEV_URL || "http://127.0.0.1:5173";
const IS_DEV_SERVER_MODE = process.env.JARVIS_DESKTOP_DEV === "1";
const BACKEND_HOST = "127.0.0.1";
const BACKEND_PORT = Number(process.env.JARVIS_DESKTOP_BACKEND_PORT || 18400);
const BACKEND_URL = `http://${BACKEND_HOST}:${BACKEND_PORT}`;
const HEALTH_PATH = "/health";
const HOTKEY = "CommandOrControl+Shift+J";
const BACKEND_RETRY_DELAY_MS = 3000;
const BACKEND_HEALTH_TIMEOUT_MS = 1500;
const CLIPBOARD_POLL_MS = 2000;
const MAX_CLIPBOARD_HISTORY = 20;
const MAX_ACTION_HISTORY = 40;

const store = new Store({
  name: "jarvis-desktop",
  defaults: {
    autoLaunch: false,
    minimizeToTray: true,
    startInBackground: false,
    alwaysOnTop: false,
    backendUrl: BACKEND_URL,
  },
});

let mainWindow = null;
let tray = null;
let backendProcess = null;
let backendStarting = false;
let backendRestartTimer = null;
let backendReady = false;
let lastBackendError = "";
let manualQuit = false;
let backendStatusInterval = null;
let clipboardPollInterval = null;
let clipboardHistory = [];
let recentActions = [];
let lastClipboardValue = "";

const singleInstanceLock = app.requestSingleInstanceLock();

if (!singleInstanceLock) {
  app.quit();
}

function getPythonExecutable() {
  const candidates = [
    path.join(ROOT_DIR, ".venv", "Scripts", "python.exe"),
    path.join(ROOT_DIR, ".venv", "bin", "python"),
    "python",
  ];
  return candidates.find((candidate) => candidate === "python" || fs.existsSync(candidate)) || "python";
}

function writeShellLog(message) {
  try {
    fs.mkdirSync(path.dirname(SHELL_LOG_PATH), { recursive: true });
    fs.appendFileSync(SHELL_LOG_PATH, `[${new Date().toISOString()}] ${message}\n`);
  } catch (error) {
    console.error("desktop-shell log write failed", error);
  }
}

function sendBackendStatus() {
  const payload = getShellStatus();
  if (mainWindow && !mainWindow.isDestroyed()) {
    mainWindow.webContents.send("jarvis:backend-status", payload);
  }
}

function getShellStatus() {
  const totalMemory = os.totalmem();
  const freeMemory = os.freemem();
  return {
    isDesktop: true,
    backendUrl: store.get("backendUrl"),
    backendRunning: Boolean(backendProcess) && !backendProcess.killed,
    backendReady,
    backendPid: backendProcess?.pid || null,
    lastBackendError,
    autoLaunch: Boolean(store.get("autoLaunch")),
    minimizeToTray: Boolean(store.get("minimizeToTray")),
    alwaysOnTop: Boolean(store.get("alwaysOnTop")),
    hotkey: HOTKEY,
    platform: process.platform,
    frontendMode: app.isPackaged ? "production" : "development",
    system: {
      hostname: os.hostname(),
      release: os.release(),
      arch: os.arch(),
      cpuCount: Array.isArray(os.cpus()) ? os.cpus().length : 0,
      totalMemory,
      freeMemory,
      usedMemory: Math.max(0, totalMemory - freeMemory),
      homeDir: app.getPath("home"),
      tempDir: app.getPath("temp"),
      userDataDir: app.getPath("userData"),
      logsDir: path.join(ROOT_DIR, "runtime", "logs"),
    },
    knownPaths: getKnownPaths(),
    clipboardEntries: clipboardHistory.length,
    recentActionCount: recentActions.length,
  };
}

function getKnownPaths() {
  return {
    home: app.getPath("home"),
    desktop: app.getPath("desktop"),
    documents: app.getPath("documents"),
    downloads: app.getPath("downloads"),
    pictures: app.getPath("pictures"),
    music: app.getPath("music"),
    videos: app.getPath("videos"),
    userData: app.getPath("userData"),
    logs: path.join(ROOT_DIR, "runtime", "logs"),
    repoRoot: ROOT_DIR,
  };
}

function recordAction(type, label, detail = "") {
  recentActions = [
    {
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      type,
      label,
      detail,
      at: new Date().toISOString(),
    },
    ...recentActions,
  ].slice(0, MAX_ACTION_HISTORY);
}

function normalizeClipboardValue(value) {
  const text = String(value || "").replace(/\r\n/g, "\n").trim();
  return text;
}

function rememberClipboardValue(value, source = "poll") {
  const text = normalizeClipboardValue(value);
  if (!text || text === lastClipboardValue) {
    return;
  }
  lastClipboardValue = text;
  clipboardHistory = [
    {
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      text,
      preview: text.length > 120 ? `${text.slice(0, 120)}...` : text,
      source,
      at: new Date().toISOString(),
    },
    ...clipboardHistory.filter((entry) => entry.text !== text),
  ].slice(0, MAX_CLIPBOARD_HISTORY);
}

function startClipboardWatcher() {
  if (clipboardPollInterval) {
    return;
  }
  clipboardPollInterval = setInterval(() => {
    try {
      const text = clipboard.readText();
      rememberClipboardValue(text, "system");
    } catch (error) {
      writeShellLog(`clipboard watcher error: ${error instanceof Error ? error.message : String(error)}`);
    }
  }, CLIPBOARD_POLL_MS);
}

function stopClipboardWatcher() {
  if (clipboardPollInterval) {
    clearInterval(clipboardPollInterval);
    clipboardPollInterval = null;
  }
}

function getDesktopPulse() {
  const totalMemory = os.totalmem();
  const freeMemory = os.freemem();
  return {
    timestamp: new Date().toISOString(),
    uptimeSeconds: os.uptime(),
    hostname: os.hostname(),
    backendReady,
    backendRunning: Boolean(backendProcess) && !backendProcess.killed,
    clipboardEntries: clipboardHistory.length,
    recentActionCount: recentActions.length,
    memory: {
      total: totalMemory,
      free: freeMemory,
      used: Math.max(0, totalMemory - freeMemory),
    },
    loadavg: os.loadavg(),
    frontendMode: app.isPackaged ? "production" : "development",
  };
}

function launchPreset(presetId) {
  const preset = String(presetId || "").trim().toLowerCase();
  const commands = {
    powershell: { file: "powershell.exe", args: ["-NoExit", "-Command", `Set-Location -LiteralPath '${ROOT_DIR.replace(/'/g, "''")}'`] },
    terminal: { file: "powershell.exe", args: ["-NoExit", "-Command", `Set-Location -LiteralPath '${ROOT_DIR.replace(/'/g, "''")}'`] },
    notepad: { file: "notepad.exe", args: [] },
    calculator: { file: "calc.exe", args: [] },
    explorer: { file: "explorer.exe", args: [ROOT_DIR] },
    taskmanager: { file: "taskmgr.exe", args: [] },
    vscode: { file: "cmd.exe", args: ["/c", "code", ROOT_DIR] },
  };
  const target = commands[preset];
  if (!target) {
    throw new Error(`Unknown preset: ${preset}`);
  }
  const child = spawn(target.file, target.args, {
    detached: true,
    stdio: "ignore",
    shell: false,
  });
  child.unref();
  recordAction("launch", preset, target.file);
  return true;
}

function healthCheck() {
  return new Promise((resolve) => {
    const req = http.get(`${store.get("backendUrl")}${HEALTH_PATH}`, { timeout: BACKEND_HEALTH_TIMEOUT_MS }, (res) => {
      res.resume();
      resolve(res.statusCode === 200);
    });
    req.on("error", () => resolve(false));
    req.on("timeout", () => {
      req.destroy();
      resolve(false);
    });
  });
}

async function waitForBackend(maxAttempts = 30) {
  for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
    const ok = await healthCheck();
    if (ok) {
      backendReady = true;
      lastBackendError = "";
      sendBackendStatus();
      return true;
    }
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
  backendReady = false;
  lastBackendError = `Backend failed to become healthy at ${store.get("backendUrl")}`;
  sendBackendStatus();
  return false;
}

function scheduleBackendRestart(reason) {
  if (manualQuit || backendRestartTimer) {
    return;
  }
  lastBackendError = reason || "Backend exited unexpectedly";
  writeShellLog(`schedule restart: ${lastBackendError}`);
  backendReady = false;
  if (Notification.isSupported()) {
    new Notification({
      title: "J.A.R.V.I.S backend restarting",
      body: lastBackendError,
    }).show();
  }
  sendBackendStatus();
  backendRestartTimer = setTimeout(() => {
    backendRestartTimer = null;
    void startBackend();
  }, BACKEND_RETRY_DELAY_MS);
}

async function startBackend() {
  if (backendStarting || backendProcess) {
    return;
  }
  backendStarting = true;
  backendReady = false;
  lastBackendError = "";
  sendBackendStatus();

  try {
    const pythonExecutable = getPythonExecutable();
    writeShellLog(`start backend root=${ROOT_DIR} python=${pythonExecutable} packaged=${app.isPackaged}`);
    const env = {
      ...process.env,
      PYTHONUNBUFFERED: "1",
    };
    backendProcess = spawn(
      pythonExecutable,
      ["-m", "uvicorn", "app.main:app", "--host", BACKEND_HOST, "--port", String(BACKEND_PORT)],
      {
        cwd: ROOT_DIR,
        env,
        stdio: ["ignore", "pipe", "pipe"],
      },
    );

    backendProcess.stdout.on("data", (chunk) => {
      const text = String(chunk || "").trim();
      if (text) {
        writeShellLog(`backend stdout: ${text}`);
        console.log(`[jarvis-backend] ${text}`);
      }
    });

    backendProcess.stderr.on("data", (chunk) => {
      const text = String(chunk || "").trim();
      if (text) {
        lastBackendError = text;
        writeShellLog(`backend stderr: ${text}`);
        console.error(`[jarvis-backend] ${text}`);
        sendBackendStatus();
      }
    });

    backendProcess.on("exit", (code, signal) => {
      const reason = `Backend exited with code ${code ?? "null"} signal ${signal ?? "null"}`;
      writeShellLog(reason);
      backendProcess = null;
      backendReady = false;
      sendBackendStatus();
      if (!manualQuit) {
        scheduleBackendRestart(reason);
      }
    });

    await waitForBackend();
  } catch (error) {
    lastBackendError = error instanceof Error ? error.message : String(error);
    writeShellLog(`backend start failed: ${lastBackendError}`);
    backendReady = false;
    sendBackendStatus();
    scheduleBackendRestart(lastBackendError);
  } finally {
    backendStarting = false;
  }
}

async function stopBackend() {
  if (!backendProcess) {
    return;
  }
  const proc = backendProcess;
  backendProcess = null;
  backendReady = false;
  sendBackendStatus();
  proc.kill();
}

function createTray() {
  if (tray) {
    return;
  }
  const icon = nativeImage.createFromDataURL(
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9WnV4uoAAAAASUVORK5CYII=",
  );
  tray = new Tray(icon);
  tray.setToolTip("J.A.R.V.I.S Desktop");
  tray.setContextMenu(
    Menu.buildFromTemplate([
      { label: "Show J.A.R.V.I.S", click: () => showMainWindow() },
      { label: "Hide", click: () => mainWindow?.hide() },
      { type: "separator" },
      { label: "Restart Backend", click: () => restartBackend() },
      { label: "Quit", click: () => quitApp() },
    ]),
  );
  tray.on("click", () => {
    if (mainWindow?.isVisible()) {
      mainWindow.hide();
    } else {
      showMainWindow();
    }
  });
}

function registerHotkey() {
  globalShortcut.unregisterAll();
  globalShortcut.register(HOTKEY, () => {
    showMainWindow();
    if (mainWindow && !mainWindow.isDestroyed()) {
      mainWindow.webContents.send("jarvis:hotkey");
    }
  });
}

function showMainWindow() {
  if (!mainWindow) {
    return;
  }
  if (mainWindow.isMinimized()) {
    mainWindow.restore();
  }
  mainWindow.show();
  mainWindow.focus();
}

function setAlwaysOnTop(enabled) {
  const value = Boolean(enabled);
  store.set("alwaysOnTop", value);
  if (mainWindow && !mainWindow.isDestroyed()) {
    mainWindow.setAlwaysOnTop(value, "screen-saver");
  }
  sendBackendStatus();
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1440,
    height: 920,
    minWidth: 1120,
    minHeight: 760,
    backgroundColor: "#0A0A0F",
    show: false,
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
    },
  });

  mainWindow.setAlwaysOnTop(Boolean(store.get("alwaysOnTop")), "screen-saver");

  if (IS_DEV_SERVER_MODE) {
    mainWindow.loadURL(FRONTEND_DEV_URL);
    mainWindow.webContents.openDevTools({ mode: "detach" });
  } else {
    mainWindow.loadFile(path.join(FRONTEND_DIR, "index.html"));
  }

  mainWindow.once("ready-to-show", () => {
    if (!store.get("startInBackground")) {
      mainWindow.show();
    }
  });

  mainWindow.on("close", (event) => {
    if (!manualQuit && store.get("minimizeToTray")) {
      event.preventDefault();
      mainWindow.hide();
    }
  });

  mainWindow.webContents.on("render-process-gone", (_event, details) => {
    lastBackendError = `Renderer crashed: ${details.reason}`;
    sendBackendStatus();
  });
}

async function restartBackend() {
  await stopBackend();
  void startBackend();
}

async function quitApp() {
  manualQuit = true;
  globalShortcut.unregisterAll();
  if (backendStatusInterval) {
    clearInterval(backendStatusInterval);
    backendStatusInterval = null;
  }
  stopClipboardWatcher();
  await stopBackend();
  app.quit();
}

function registerIpc() {
  ipcMain.handle("jarvis:get-shell-status", async () => getShellStatus());
  ipcMain.handle("jarvis:set-auto-launch", async (_event, enabled) => {
    const value = Boolean(enabled);
    store.set("autoLaunch", value);
    app.setLoginItemSettings({ openAtLogin: value });
    sendBackendStatus();
    return getShellStatus();
  });
  ipcMain.handle("jarvis:set-minimize-to-tray", async (_event, enabled) => {
    store.set("minimizeToTray", Boolean(enabled));
    sendBackendStatus();
    return getShellStatus();
  });
  ipcMain.handle("jarvis:set-always-on-top", async (_event, enabled) => {
    setAlwaysOnTop(enabled);
    return getShellStatus();
  });
  ipcMain.handle("jarvis:show-window", async () => {
    showMainWindow();
    recordAction("window", "show-window");
    return true;
  });
  ipcMain.handle("jarvis:minimize-window", async () => {
    mainWindow?.minimize();
    recordAction("window", "minimize-window");
    return true;
  });
  ipcMain.handle("jarvis:restart-backend", async () => {
    await restartBackend();
    return getShellStatus();
  });
  ipcMain.handle("jarvis:copy-text", async (_event, value) => {
    const text = String(value || "");
    clipboard.writeText(text);
    rememberClipboardValue(text, "jarvis");
    recordAction("clipboard", "copy-text", text.slice(0, 80));
    return true;
  });
  ipcMain.handle("jarvis:read-clipboard", async () => {
    const text = clipboard.readText();
    rememberClipboardValue(text, "read");
    return text;
  });
  ipcMain.handle("jarvis:notify", async (_event, payload) => {
    const title = payload?.title || "J.A.R.V.I.S";
    const body = payload?.body || "";
    if (Notification.isSupported()) {
      new Notification({ title, body }).show();
      recordAction("notification", title, body);
      return true;
    }
    return false;
  });
  ipcMain.handle("jarvis:pick-file", async () => {
    const result = await dialog.showOpenDialog(mainWindow, {
      properties: ["openFile"],
    });
    if (result.canceled || result.filePaths.length === 0) {
      return null;
    }
    recordAction("file", "pick-file", result.filePaths[0]);
    return result.filePaths[0];
  });
  ipcMain.handle("jarvis:pick-folder", async () => {
    const result = await dialog.showOpenDialog(mainWindow, {
      properties: ["openDirectory", "createDirectory"],
    });
    if (result.canceled || result.filePaths.length === 0) {
      return null;
    }
    recordAction("folder", "pick-folder", result.filePaths[0]);
    return result.filePaths[0];
  });
  ipcMain.handle("jarvis:read-file-text", async (_event, filePath) => {
    recordAction("file", "read-file-text", String(filePath));
    return fs.readFileSync(String(filePath), "utf8");
  });
  ipcMain.handle("jarvis:open-path", async (_event, filePath) => {
    await shell.openPath(String(filePath));
    recordAction("path", "open-path", String(filePath));
    return true;
  });
  ipcMain.handle("jarvis:show-item-in-folder", async (_event, filePath) => {
    shell.showItemInFolder(String(filePath));
    recordAction("path", "show-item-in-folder", String(filePath));
    return true;
  });
  ipcMain.handle("jarvis:open-external", async (_event, target) => {
    await shell.openExternal(String(target));
    recordAction("external", "open-external", String(target));
    return true;
  });
  ipcMain.handle("jarvis:get-known-paths", async () => getKnownPaths());
  ipcMain.handle("jarvis:get-desktop-pulse", async () => getDesktopPulse());
  ipcMain.handle("jarvis:get-clipboard-history", async () => clipboardHistory);
  ipcMain.handle("jarvis:clear-clipboard-history", async () => {
    clipboardHistory = [];
    lastClipboardValue = normalizeClipboardValue(clipboard.readText());
    recordAction("clipboard", "clear-history");
    return true;
  });
  ipcMain.handle("jarvis:get-recent-actions", async () => recentActions);
  ipcMain.handle("jarvis:launch-preset", async (_event, presetId) => launchPreset(presetId));
  ipcMain.handle("jarvis:get-log-tail", async (_event, relativeName, maxChars = 4000) => {
    const safeName = path.basename(String(relativeName || ""));
    const logPath = path.join(ROOT_DIR, "runtime", "logs", safeName);
    if (!fs.existsSync(logPath)) {
      return "";
    }
    const content = fs.readFileSync(logPath, "utf8");
    return content.slice(-Math.max(0, Number(maxChars) || 4000));
  });
}

app.whenReady().then(async () => {
  writeShellLog(`app ready root=${ROOT_DIR} frontend=${FRONTEND_DIR}`);
  app.setAppUserModelId("com.jarvis.desktop");
  app.setLoginItemSettings({ openAtLogin: Boolean(store.get("autoLaunch")) });
  registerIpc();
  createWindow();
  createTray();
  registerHotkey();
  startClipboardWatcher();
  void startBackend();
  backendStatusInterval = setInterval(async () => {
    const ok = await healthCheck();
    backendReady = ok;
    if (!ok && !backendProcess && !manualQuit) {
      scheduleBackendRestart("Backend health check failed");
    }
    sendBackendStatus();
  }, 15000);

  app.on("activate", () => {
    showMainWindow();
  });
});

app.on("second-instance", () => {
  showMainWindow();
});

app.on("before-quit", () => {
  manualQuit = true;
});

app.on("window-all-closed", (event) => {
  event.preventDefault();
});

app.on("will-quit", () => {
  globalShortcut.unregisterAll();
});
