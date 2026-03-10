const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("jarvisDesktop", {
  isDesktop: true,
  getBackendUrl: () => "http://127.0.0.1:18400",
  getShellStatus: () => ipcRenderer.invoke("jarvis:get-shell-status"),
  setAutoLaunch: (enabled) => ipcRenderer.invoke("jarvis:set-auto-launch", enabled),
  setMinimizeToTray: (enabled) => ipcRenderer.invoke("jarvis:set-minimize-to-tray", enabled),
  setAlwaysOnTop: (enabled) => ipcRenderer.invoke("jarvis:set-always-on-top", enabled),
  showWindow: () => ipcRenderer.invoke("jarvis:show-window"),
  minimizeWindow: () => ipcRenderer.invoke("jarvis:minimize-window"),
  restartBackend: () => ipcRenderer.invoke("jarvis:restart-backend"),
  copyText: (value) => ipcRenderer.invoke("jarvis:copy-text", value),
  readClipboardText: () => ipcRenderer.invoke("jarvis:read-clipboard"),
  notify: (payload) => ipcRenderer.invoke("jarvis:notify", payload),
  pickFile: () => ipcRenderer.invoke("jarvis:pick-file"),
  pickFolder: () => ipcRenderer.invoke("jarvis:pick-folder"),
  readFileText: (filePath) => ipcRenderer.invoke("jarvis:read-file-text", filePath),
  openPath: (filePath) => ipcRenderer.invoke("jarvis:open-path", filePath),
  showItemInFolder: (filePath) => ipcRenderer.invoke("jarvis:show-item-in-folder", filePath),
  openExternal: (target) => ipcRenderer.invoke("jarvis:open-external", target),
  getKnownPaths: () => ipcRenderer.invoke("jarvis:get-known-paths"),
  getDesktopPulse: () => ipcRenderer.invoke("jarvis:get-desktop-pulse"),
  getClipboardHistory: () => ipcRenderer.invoke("jarvis:get-clipboard-history"),
  clearClipboardHistory: () => ipcRenderer.invoke("jarvis:clear-clipboard-history"),
  getRecentActions: () => ipcRenderer.invoke("jarvis:get-recent-actions"),
  launchPreset: (presetId) => ipcRenderer.invoke("jarvis:launch-preset", presetId),
  getLogTail: (fileName, maxChars) => ipcRenderer.invoke("jarvis:get-log-tail", fileName, maxChars),
  onBackendStatus: (handler) => {
    const listener = (_event, payload) => handler(payload);
    ipcRenderer.on("jarvis:backend-status", listener);
    return () => ipcRenderer.removeListener("jarvis:backend-status", listener);
  },
  onHotkey: (handler) => {
    const listener = () => handler();
    ipcRenderer.on("jarvis:hotkey", listener);
    return () => ipcRenderer.removeListener("jarvis:hotkey", listener);
  },
});
