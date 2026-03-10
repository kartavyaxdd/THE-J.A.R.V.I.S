export interface DesktopShellStatus {
  isDesktop: boolean;
  backendUrl: string;
  backendRunning: boolean;
  backendReady: boolean;
  backendPid: number | null;
  lastBackendError: string;
  autoLaunch: boolean;
  minimizeToTray: boolean;
  alwaysOnTop: boolean;
  hotkey: string;
  platform: string;
  frontendMode: string;
  system: {
    hostname: string;
    release: string;
    arch: string;
    cpuCount: number;
    totalMemory: number;
    freeMemory: number;
    usedMemory: number;
    homeDir: string;
    tempDir: string;
    userDataDir: string;
    logsDir: string;
  };
  knownPaths: Record<string, string>;
}

export interface DesktopKnownPaths {
  home: string;
  desktop: string;
  documents: string;
  downloads: string;
  pictures: string;
  music: string;
  videos: string;
  userData: string;
  logs: string;
  repoRoot: string;
}

export interface DesktopPulse {
  timestamp: string;
  uptimeSeconds: number;
  hostname: string;
  backendReady: boolean;
  backendRunning: boolean;
  clipboardEntries: number;
  recentActionCount: number;
  memory: {
    total: number;
    free: number;
    used: number;
  };
  loadavg: number[];
  frontendMode: string;
}

export interface DesktopClipboardEntry {
  id: string;
  text: string;
  preview: string;
  source: string;
  at: string;
}

export interface DesktopRecentAction {
  id: string;
  type: string;
  label: string;
  detail: string;
  at: string;
}

type DesktopBridge = {
  isDesktop: boolean;
  getBackendUrl: () => string;
  getShellStatus: () => Promise<DesktopShellStatus>;
  setAutoLaunch: (enabled: boolean) => Promise<DesktopShellStatus>;
  setMinimizeToTray: (enabled: boolean) => Promise<DesktopShellStatus>;
  setAlwaysOnTop: (enabled: boolean) => Promise<DesktopShellStatus>;
  showWindow: () => Promise<boolean>;
  minimizeWindow: () => Promise<boolean>;
  restartBackend: () => Promise<DesktopShellStatus>;
  copyText: (value: string) => Promise<boolean>;
  readClipboardText: () => Promise<string>;
  notify: (payload: { title: string; body: string }) => Promise<boolean>;
  pickFile: () => Promise<string | null>;
  pickFolder: () => Promise<string | null>;
  readFileText: (filePath: string) => Promise<string>;
  openPath: (filePath: string) => Promise<boolean>;
  showItemInFolder: (filePath: string) => Promise<boolean>;
  openExternal: (target: string) => Promise<boolean>;
  getKnownPaths: () => Promise<DesktopKnownPaths>;
  getDesktopPulse: () => Promise<DesktopPulse>;
  getClipboardHistory: () => Promise<DesktopClipboardEntry[]>;
  clearClipboardHistory: () => Promise<boolean>;
  getRecentActions: () => Promise<DesktopRecentAction[]>;
  launchPreset: (presetId: string) => Promise<boolean>;
  getLogTail: (fileName: string, maxChars?: number) => Promise<string>;
  onBackendStatus: (handler: (status: DesktopShellStatus) => void) => () => void;
  onHotkey: (handler: () => void) => () => void;
};

declare global {
  interface Window {
    jarvisDesktop?: DesktopBridge;
  }
}

export function isDesktopShell(): boolean {
  return Boolean(window.jarvisDesktop?.isDesktop);
}

export function getDesktopBridge(): DesktopBridge | null {
  return window.jarvisDesktop || null;
}

export function getDesktopBackendUrl(): string {
  return window.jarvisDesktop?.getBackendUrl?.() || "";
}

export async function copyText(value: string): Promise<boolean> {
  if (window.jarvisDesktop?.copyText) {
    return window.jarvisDesktop.copyText(value);
  }
  await navigator.clipboard.writeText(value);
  return true;
}

export async function desktopNotify(title: string, body: string): Promise<boolean> {
  if (window.jarvisDesktop?.notify) {
    return window.jarvisDesktop.notify({ title, body });
  }
  if (typeof Notification !== "undefined") {
    if (Notification.permission === "granted") {
      new Notification(title, { body });
      return true;
    }
    if (Notification.permission !== "denied") {
      const permission = await Notification.requestPermission();
      if (permission === "granted") {
        new Notification(title, { body });
        return true;
      }
    }
  }
  return false;
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) {
    return "0 B";
  }
  const units = ["B", "KB", "MB", "GB", "TB"];
  let value = bytes;
  let unitIndex = 0;
  while (value >= 1024 && unitIndex < units.length - 1) {
    value /= 1024;
    unitIndex += 1;
  }
  return `${value.toFixed(value >= 10 || unitIndex === 0 ? 0 : 1)} ${units[unitIndex]}`;
}
