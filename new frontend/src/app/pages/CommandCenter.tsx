import React, { useEffect, useMemo, useState } from "react";
import { motion } from "motion/react";
import {
  Activity,
  Bell,
  Clipboard,
  Copy,
  ExternalLink,
  FolderOpen,
  HardDrive,
  Monitor,
  RefreshCcw,
  Rocket,
  SquareTerminal,
  WandSparkles,
} from "lucide-react";
import { GlassCard } from "../components/GlassCard";
import {
  copyText,
  desktopNotify,
  formatBytes,
  getDesktopBridge,
  isDesktopShell,
  type DesktopClipboardEntry,
  type DesktopPulse,
  type DesktopRecentAction,
  type DesktopShellStatus,
} from "@/lib/desktop";

const launchPresets = [
  { id: "powershell", label: "PowerShell", icon: SquareTerminal, description: "Spawn a terminal in the Jarvis repo." },
  { id: "vscode", label: "VS Code", icon: Rocket, description: "Open the repo in VS Code." },
  { id: "explorer", label: "Explorer", icon: FolderOpen, description: "Open the repo in File Explorer." },
  { id: "notepad", label: "Notepad", icon: Clipboard, description: "Launch Notepad instantly." },
  { id: "calculator", label: "Calculator", icon: Activity, description: "Launch Calculator." },
  { id: "taskmanager", label: "Task Manager", icon: Monitor, description: "Inspect running processes." },
];

export function CommandCenter() {
  const [status, setStatus] = useState<DesktopShellStatus | null>(null);
  const [pulse, setPulse] = useState<DesktopPulse | null>(null);
  const [clipboardHistory, setClipboardHistory] = useState<DesktopClipboardEntry[]>([]);
  const [recentActions, setRecentActions] = useState<DesktopRecentAction[]>([]);
  const [busy, setBusy] = useState<string | null>(null);

  const desktop = isDesktopShell();

  async function refreshAll() {
    const bridge = getDesktopBridge();
    if (!bridge) {
      return;
    }
    const [nextStatus, nextPulse, nextClipboard, nextActions] = await Promise.all([
      bridge.getShellStatus(),
      bridge.getDesktopPulse(),
      bridge.getClipboardHistory(),
      bridge.getRecentActions(),
    ]);
    setStatus(nextStatus);
    setPulse(nextPulse);
    setClipboardHistory(nextClipboard);
    setRecentActions(nextActions);
  }

  useEffect(() => {
    if (!desktop) {
      return;
    }
    void refreshAll();
    const bridge = getDesktopBridge();
    if (!bridge) {
      return;
    }
    const dispose = bridge.onBackendStatus((nextStatus) => setStatus(nextStatus));
    const interval = window.setInterval(() => {
      void Promise.all([
        bridge.getDesktopPulse().then(setPulse),
        bridge.getClipboardHistory().then(setClipboardHistory),
        bridge.getRecentActions().then(setRecentActions),
      ]);
    }, 4000);
    return () => {
      dispose();
      window.clearInterval(interval);
    };
  }, [desktop]);

  const uptimeLabel = useMemo(() => {
    const seconds = pulse?.uptimeSeconds ?? 0;
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    return `${hours}h ${minutes}m`;
  }, [pulse?.uptimeSeconds]);

  async function withBusy(key: string, action: () => Promise<void>) {
    setBusy(key);
    try {
      await action();
      await refreshAll();
    } finally {
      setBusy(null);
    }
  }

  if (!desktop) {
    return (
      <div className="h-full flex items-center justify-center p-6">
        <GlassCard className="max-w-lg p-8 text-center">
          <p className="text-lg text-white/70">Command Center is desktop-only.</p>
          <p className="mt-2 text-sm text-white/35">Run J.A.R.V.I.S from the Electron desktop shell to unlock native OS features.</p>
        </GlassCard>
      </div>
    );
  }

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="mx-auto max-w-7xl space-y-6">
        <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} className="flex items-end justify-between gap-4">
          <div>
            <p className="text-[11px] uppercase tracking-[0.25em] text-[#00D4FF]/55">Desktop OS Layer</p>
            <h2 className="mt-2 text-3xl text-white/85">Command Center</h2>
            <p className="mt-2 max-w-2xl text-sm text-white/35">
              Launch apps, inspect system state, mine clipboard memory, and drive native desktop actions from one place.
            </p>
          </div>
          <button
            onClick={() => void withBusy("refresh", refreshAll)}
            className="inline-flex items-center gap-2 rounded-xl border border-white/[0.06] bg-white/[0.03] px-4 py-2 text-sm text-white/65 hover:bg-white/[0.05]"
          >
            <RefreshCcw className={`h-4 w-4 ${busy === "refresh" ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </motion.div>

        <div className="grid gap-4 lg:grid-cols-4">
          <GlassCard className="p-4" delay={0.04}>
            <p className="text-[11px] uppercase tracking-[0.2em] text-white/28">Backend</p>
            <div className="mt-3 flex items-center gap-3">
              <div className={`h-3 w-3 rounded-full ${status?.backendReady ? "bg-[#4ECDC4] shadow-[0_0_12px_#4ECDC4]" : "bg-[#F59E0B]"}`} />
              <p className="text-lg text-white/80">{status?.backendReady ? "Online" : "Recovering"}</p>
            </div>
            <p className="mt-2 text-xs text-white/30">{status?.backendUrl || "No backend URL"}</p>
          </GlassCard>

          <GlassCard className="p-4" delay={0.08}>
            <p className="text-[11px] uppercase tracking-[0.2em] text-white/28">Clipboard Memory</p>
            <p className="mt-3 text-3xl text-white/85">{pulse?.clipboardEntries ?? 0}</p>
            <p className="mt-2 text-xs text-white/30">Captured snippets ready to reuse.</p>
          </GlassCard>

          <GlassCard className="p-4" delay={0.12}>
            <p className="text-[11px] uppercase tracking-[0.2em] text-white/28">Recent Actions</p>
            <p className="mt-3 text-3xl text-white/85">{pulse?.recentActionCount ?? 0}</p>
            <p className="mt-2 text-xs text-white/30">Native desktop actions recorded by the shell.</p>
          </GlassCard>

          <GlassCard className="p-4" delay={0.16}>
            <p className="text-[11px] uppercase tracking-[0.2em] text-white/28">System Uptime</p>
            <p className="mt-3 text-3xl text-white/85">{uptimeLabel}</p>
            <p className="mt-2 text-xs text-white/30">{pulse?.hostname || "Local machine"}</p>
          </GlassCard>
        </div>

        <div className="grid gap-6 xl:grid-cols-[1.2fr_0.8fr]">
          <GlassCard className="p-5" delay={0.18}>
            <div className="flex items-center gap-3">
              <div className="rounded-xl bg-[#00D4FF]/10 p-2">
                <WandSparkles className="h-4 w-4 text-[#00D4FF]" />
              </div>
              <div>
                <p className="text-sm text-white/70">Quick Launch</p>
                <p className="text-[11px] text-white/28">High-value native actions and app launches.</p>
              </div>
            </div>
            <div className="mt-5 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {launchPresets.map((preset) => (
                <button
                  key={preset.id}
                  onClick={() =>
                    void withBusy(`launch-${preset.id}`, async () => {
                      await getDesktopBridge()?.launchPreset(preset.id);
                    })
                  }
                  className="rounded-2xl border border-white/[0.06] bg-white/[0.03] p-4 text-left hover:bg-white/[0.05]"
                >
                  <div className="flex items-center justify-between">
                    <preset.icon className="h-4 w-4 text-[#4ECDC4]" />
                    <span className="text-[10px] text-white/25">{busy === `launch-${preset.id}` ? "Launching..." : "Run"}</span>
                  </div>
                  <p className="mt-4 text-sm text-white/72">{preset.label}</p>
                  <p className="mt-1 text-[11px] leading-5 text-white/28">{preset.description}</p>
                </button>
              ))}
            </div>

            <div className="mt-5 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
              {[
                { id: "desktop", label: "Open Desktop", path: status?.knownPaths.desktop, icon: FolderOpen },
                { id: "downloads", label: "Open Downloads", path: status?.knownPaths.downloads, icon: FolderOpen },
                { id: "logs", label: "Reveal Logs", path: status?.knownPaths.logs, icon: HardDrive },
                { id: "notify", label: "Test Notification", path: "", icon: Bell },
              ].map((action) => (
                <button
                  key={action.id}
                  onClick={() =>
                    void withBusy(`quick-${action.id}`, async () => {
                      const bridge = getDesktopBridge();
                      if (!bridge) {
                        return;
                      }
                      if (action.id === "notify") {
                        await desktopNotify("J.A.R.V.I.S Command Center", "Native desktop actions are live.");
                        return;
                      }
                      if (action.path) {
                        await bridge.openPath(action.path);
                      }
                    })
                  }
                  className="flex items-center gap-3 rounded-xl border border-white/[0.06] bg-black/20 px-4 py-3 text-left hover:bg-black/30"
                >
                  <action.icon className="h-4 w-4 text-[#00D4FF]" />
                  <span className="text-xs text-white/65">{action.label}</span>
                </button>
              ))}
            </div>
          </GlassCard>

          <GlassCard className="p-5" delay={0.22}>
            <div className="flex items-center gap-3">
              <div className="rounded-xl bg-[#7C6AEF]/10 p-2">
                <Activity className="h-4 w-4 text-[#7C6AEF]" />
              </div>
              <div>
                <p className="text-sm text-white/70">System Pulse</p>
                <p className="text-[11px] text-white/28">Live machine and shell telemetry.</p>
              </div>
            </div>
            <div className="mt-5 space-y-4">
              <div className="rounded-2xl border border-white/[0.06] bg-white/[0.03] p-4">
                <div className="flex items-center justify-between">
                  <p className="text-xs text-white/55">Memory pressure</p>
                  <p className="text-xs text-white/30">{formatBytes(pulse?.memory.used ?? 0)} / {formatBytes(pulse?.memory.total ?? 0)}</p>
                </div>
                <div className="mt-3 h-2 overflow-hidden rounded-full bg-white/[0.05]">
                  <motion.div
                    className="h-full rounded-full bg-gradient-to-r from-[#7C6AEF] via-[#00D4FF] to-[#4ECDC4]"
                    animate={{ width: `${pulse?.memory.total ? ((pulse.memory.used / pulse.memory.total) * 100).toFixed(1) : 0}%` }}
                  />
                </div>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="rounded-xl border border-white/[0.06] bg-black/20 p-3">
                  <p className="text-[10px] uppercase tracking-[0.2em] text-white/28">Frontend</p>
                  <p className="mt-2 text-sm text-white/75">{pulse?.frontendMode || "unknown"}</p>
                </div>
                <div className="rounded-xl border border-white/[0.06] bg-black/20 p-3">
                  <p className="text-[10px] uppercase tracking-[0.2em] text-white/28">Host</p>
                  <p className="mt-2 text-sm text-white/75">{pulse?.hostname || "unknown"}</p>
                </div>
                <div className="rounded-xl border border-white/[0.06] bg-black/20 p-3">
                  <p className="text-[10px] uppercase tracking-[0.2em] text-white/28">Clipboard cache</p>
                  <p className="mt-2 text-sm text-white/75">{pulse?.clipboardEntries ?? 0} entries</p>
                </div>
                <div className="rounded-xl border border-white/[0.06] bg-black/20 p-3">
                  <p className="text-[10px] uppercase tracking-[0.2em] text-white/28">Actions logged</p>
                  <p className="mt-2 text-sm text-white/75">{pulse?.recentActionCount ?? 0}</p>
                </div>
              </div>
            </div>
          </GlassCard>
        </div>

        <div className="grid gap-6 xl:grid-cols-[1fr_1fr]">
          <GlassCard className="p-5" delay={0.26}>
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="rounded-xl bg-[#4ECDC4]/10 p-2">
                  <Clipboard className="h-4 w-4 text-[#4ECDC4]" />
                </div>
                <div>
                  <p className="text-sm text-white/70">Clipboard Memory</p>
                  <p className="text-[11px] text-white/28">Jarvis now remembers what has moved through your clipboard.</p>
                </div>
              </div>
              <button
                onClick={() =>
                  void withBusy("clear-clipboard", async () => {
                    await getDesktopBridge()?.clearClipboardHistory();
                  })
                }
                className="rounded-lg border border-white/[0.06] bg-white/[0.03] px-3 py-1.5 text-[11px] text-white/55 hover:bg-white/[0.05]"
              >
                {busy === "clear-clipboard" ? "Clearing..." : "Clear"}
              </button>
            </div>
            <div className="mt-5 max-h-[480px] space-y-3 overflow-auto pr-1">
              {clipboardHistory.length === 0 && <p className="text-sm text-white/30">Clipboard history will start filling as you copy things in Windows.</p>}
              {clipboardHistory.map((entry) => (
                <div key={entry.id} className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-4">
                  <div className="flex items-center justify-between gap-3">
                    <div>
                      <p className="text-xs text-white/65">{entry.preview}</p>
                      <p className="mt-1 text-[10px] uppercase tracking-[0.2em] text-white/20">{entry.source} • {new Date(entry.at).toLocaleTimeString()}</p>
                    </div>
                    <button
                      onClick={() => void copyText(entry.text)}
                      className="rounded-lg border border-white/[0.06] bg-black/20 px-3 py-2 text-[11px] text-white/55 hover:bg-black/30"
                    >
                      <Copy className="mr-1 inline h-3 w-3" />
                      Re-copy
                    </button>
                  </div>
                  <pre className="mt-3 max-h-28 overflow-auto whitespace-pre-wrap text-[11px] leading-5 text-white/42">{entry.text}</pre>
                </div>
              ))}
            </div>
          </GlassCard>

          <GlassCard className="p-5" delay={0.3}>
            <div className="flex items-center gap-3">
              <div className="rounded-xl bg-[#00D4FF]/10 p-2">
                <Rocket className="h-4 w-4 text-[#00D4FF]" />
              </div>
              <div>
                <p className="text-sm text-white/70">Recent Native Actions</p>
                <p className="text-[11px] text-white/28">A running trace of what the shell has done for you.</p>
              </div>
            </div>
            <div className="mt-5 space-y-3">
              {recentActions.length === 0 && <p className="text-sm text-white/30">Native action history is empty.</p>}
              {recentActions.map((entry) => (
                <div key={entry.id} className="rounded-xl border border-white/[0.06] bg-black/20 p-3">
                  <div className="flex items-center justify-between gap-3">
                    <div>
                      <p className="text-xs text-white/72">{entry.label}</p>
                      <p className="mt-1 text-[10px] uppercase tracking-[0.2em] text-white/20">{entry.type}</p>
                    </div>
                    <p className="text-[10px] text-white/18">{new Date(entry.at).toLocaleTimeString()}</p>
                  </div>
                  {entry.detail && <p className="mt-2 text-[11px] break-all text-white/35">{entry.detail}</p>}
                </div>
              ))}
            </div>

            <div className="mt-5 rounded-2xl border border-white/[0.06] bg-white/[0.02] p-4">
              <p className="text-xs text-white/60">High-leverage native shortcuts</p>
              <div className="mt-3 grid gap-2 sm:grid-cols-2">
                <button
                  onClick={() => void getDesktopBridge()?.openExternal("https://www.google.com")}
                  className="rounded-xl border border-white/[0.06] bg-black/20 px-3 py-2 text-left text-xs text-white/65 hover:bg-black/30"
                >
                  <ExternalLink className="mr-2 inline h-3.5 w-3.5 text-[#00D4FF]" />
                  Open browser
                </button>
                <button
                  onClick={() => void getDesktopBridge()?.openPath(status?.knownPaths.repoRoot || "")}
                  className="rounded-xl border border-white/[0.06] bg-black/20 px-3 py-2 text-left text-xs text-white/65 hover:bg-black/30"
                >
                  <FolderOpen className="mr-2 inline h-3.5 w-3.5 text-[#00D4FF]" />
                  Open repo root
                </button>
              </div>
            </div>
          </GlassCard>
        </div>
      </div>
    </div>
  );
}
