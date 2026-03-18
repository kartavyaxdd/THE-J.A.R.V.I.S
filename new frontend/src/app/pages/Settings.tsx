import React, { useState, useEffect } from "react";
import { motion } from "motion/react";
import { GlassCard } from "../components/GlassCard";
import {
  Mic,
  Bell,
  Zap,
  Monitor,
  RefreshCcw,
  FolderOpen,
  ExternalLink,
  Clipboard,
  SquareTerminal,
  HardDrive,
  Minimize2,
} from "lucide-react";
import * as api from "@/lib/api";
import { copyText, formatBytes, getDesktopBridge, isDesktopShell, type DesktopShellStatus } from "@/lib/desktop";

interface ToggleProps {
  enabled: boolean;
  onChange: () => void;
  color?: string;
}

function Toggle({ enabled, onChange, color = "#00D4FF" }: ToggleProps) {
  return (
    <button
      onClick={onChange}
      className="relative h-6 w-11 rounded-full border transition-all duration-200"
      style={{
        borderColor: enabled ? `${color}25` : "var(--app-border)",
        backgroundColor: enabled ? `${color}20` : "var(--app-surface-quiet)",
      }}
    >
      <motion.div
        animate={{ x: enabled ? 21 : 3 }}
        transition={{ duration: 0.2 }}
        className="absolute top-0.5 h-5 w-5 rounded-full shadow-[var(--app-shadow-sm)]"
        style={{ backgroundColor: enabled ? color : "var(--app-text-faint)" }}
      />
    </button>
  );
}

interface SelectProps {
  value: string;
  options: { value: string; label: string }[];
  onChange: (val: string) => void;
}

function SelectField({ value, options, onChange }: SelectProps) {
  return (
    <select
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="jarvis-select cursor-pointer rounded-full px-3 py-2 text-[11px]"
    >
      {options.map((o) => (
        <option key={o.value} value={o.value}>
          {o.label}
        </option>
      ))}
    </select>
  );
}

interface InputProps {
  value: string | number;
  type?: "text" | "number";
  min?: number;
  max?: number;
  onChange: (val: string) => void;
}

function InputField({ value, type = "text", min, max, onChange }: InputProps) {
  return (
    <input
      type={type}
      value={value}
      min={min}
      max={max}
      onChange={(e) => onChange(e.target.value)}
      className="jarvis-input w-28 rounded-full px-3 py-2 text-[11px]"
    />
  );
}

export function Settings() {
  const [settings, setSettings] = useState<Record<string, any>>({});
  const [voiceOptions, setVoiceOptions] = useState<{ value: string; label: string }[]>([]);
  const [schemaDefaults, setSchemaDefaults] = useState<Record<string, any>>({});
  const [loading, setLoading] = useState(true);
  const [saved, setSaved] = useState(false);
  const [desktopStatus, setDesktopStatus] = useState<DesktopShellStatus | null>(null);
  const [desktopLogTail, setDesktopLogTail] = useState("");
  const [desktopBusy, setDesktopBusy] = useState<string | null>(null);
  const desktopAvailable = isDesktopShell();

  useEffect(() => {
    api.settings.get().then((d) => {
      const s = d?.settings || d || {};
      const defaults = d?.schema?.defaults || {};
      const enums = d?.schema?.enums || {};
      setSettings(s);
      setSchemaDefaults(defaults);
      if (Array.isArray(enums.tts_voice) && enums.tts_voice.length > 0) {
        setVoiceOptions(enums.tts_voice.map((v: any) => ({ value: v.value || v, label: v.label || v })));
      }
      setLoading(false);
    }).catch(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!isDesktopShell()) {
      return;
    }
    const bridge = getDesktopBridge();
    if (!bridge) {
      return;
    }

    void bridge.getShellStatus().then(setDesktopStatus).catch(() => undefined);
    const dispose = bridge.onBackendStatus((status) => setDesktopStatus(status));
    return dispose;
  }, []);

  useEffect(() => {
    if (!desktopAvailable || !desktopStatus) {
      return;
    }
    const bridge = getDesktopBridge();
    if (!bridge) {
      return;
    }
    void bridge.getLogTail("desktop-shell.log", 5000).then(setDesktopLogTail).catch(() => undefined);
  }, [desktopAvailable, desktopStatus?.backendReady]);

  const updateSetting = async (key: string, value: any) => {
    const next = { ...settings, [key]: value };
    setSettings(next);
    try {
      await api.settings.update({ [key]: value });
      setSaved(true);
      setTimeout(() => setSaved(false), 1500);
    } catch {}
  };

  const toggleBool = (key: string) => updateSetting(key, !settings[key]);
  const hasKey = (key: string) => Object.prototype.hasOwnProperty.call(schemaDefaults, key);

  async function toggleDesktopSetting(key: "autoLaunch" | "minimizeToTray") {
    const bridge = getDesktopBridge();
    if (!bridge || !desktopStatus) {
      return;
    }
    const next =
      key === "autoLaunch"
        ? await bridge.setAutoLaunch(!desktopStatus.autoLaunch)
        : await bridge.setMinimizeToTray(!desktopStatus.minimizeToTray);
    setDesktopStatus(next);
  }

  async function restartDesktopBackend() {
    const bridge = getDesktopBridge();
    if (!bridge) {
      return;
    }
    const next = await bridge.restartBackend();
    setDesktopStatus(next);
  }

  async function withDesktopAction(key: string, action: () => Promise<void>) {
    setDesktopBusy(key);
    try {
      await action();
    } finally {
      setDesktopBusy(null);
    }
  }

  async function refreshDesktopDiagnostics() {
    const bridge = getDesktopBridge();
    if (!bridge) {
      return;
    }
    const [status, logTail] = await Promise.all([
      bridge.getShellStatus(),
      bridge.getLogTail("desktop-shell.log", 5000).catch(() => ""),
    ]);
    setDesktopStatus(status);
    setDesktopLogTail(logTail);
  }

  async function toggleAlwaysOnTop() {
    const bridge = getDesktopBridge();
    if (!bridge || !desktopStatus) {
      return;
    }
    const next = await bridge.setAlwaysOnTop(!desktopStatus.alwaysOnTop);
    setDesktopStatus(next);
  }

  if (loading) {
    return (
      <div className="flex h-full items-center justify-center">
        <p className="text-sm text-[color:var(--app-text-faint)]">Loading settings...</p>
      </div>
    );
  }

  const sections = [
    {
      title: "Voice & Audio",
      icon: Mic,
      color: "#7C6AEF",
      items: [
        ...(hasKey("voice_enabled") ? [{ type: "toggle" as const, label: "Voice Interface", desc: "Enable voice commands and responses", key: "voice_enabled", color: "#7C6AEF" }] : []),
        ...(hasKey("auto_listen") ? [{ type: "toggle" as const, label: "Auto-Listen Mode", desc: "Always listen for wake word", key: "auto_listen", color: "#7C6AEF" }] : []),
        ...(hasKey("voice_continuous_mode") ? [{ type: "toggle" as const, label: "Continuous Voice", desc: "Keep listening until manually stopped", key: "voice_continuous_mode", color: "#7C6AEF" }] : []),
        ...(hasKey("wake_word") ? [{ type: "input" as const, inputType: "text" as const, label: "Wake Word", desc: "Word that activates voice command mode", key: "wake_word", color: "#7C6AEF" }] : []),
        ...(hasKey("voice_silence_ms") ? [{ type: "input" as const, inputType: "number" as const, min: 500, max: 3000, label: "Silence Timeout (ms)", desc: "End command after this much silence", key: "voice_silence_ms", color: "#7C6AEF" }] : []),
        ...(voiceOptions.length > 0
          ? [{ type: "select" as const, label: "TTS Voice", desc: "Text-to-speech voice", key: "tts_voice", color: "#7C6AEF", options: voiceOptions }]
          : []),
      ],
    },
    ...(hasKey("notification_sound")
      ? [{
          title: "Notifications",
          icon: Bell,
          color: "#00D4FF",
          items: [
            { type: "toggle" as const, label: "Notification Sound", desc: "Play sound for system alerts", key: "notification_sound", color: "#00D4FF" },
          ],
        }]
      : []),
    ...(hasKey("welcome_chips")
      ? [{
          title: "System",
          icon: Zap,
          color: "#4ECDC4",
          items: [
            { type: "toggle" as const, label: "Welcome Chips", desc: "Show quick actions on empty chat", key: "welcome_chips", color: "#4ECDC4" },
          ],
        }]
      : []),
  ];

  return (
    <div className="jarvis-page h-full overflow-y-auto">
      <div className="mx-auto max-w-3xl space-y-6">
        <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} className="jarvis-page-header">
          <div>
            <p className="jarvis-page-kicker">Preferences</p>
            <h2 className="jarvis-page-title">Settings</h2>
            <p className="jarvis-page-subtitle">Configure J.A.R.V.I.S system behavior, voice defaults, and local shell options.</p>
          </div>
          <div className="flex items-center gap-3">
            {saved && (
              <motion.span initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="jarvis-pill success">
                Saved
              </motion.span>
            )}
          </div>
        </motion.div>

        {sections.map((section, si) => (
          <GlassCard key={section.title} delay={si * 0.1} className="overflow-hidden">
            <div className="flex items-center gap-3 border-b p-4" style={{ borderColor: "var(--app-border)" }}>
              <div className="w-8 h-8 rounded-xl flex items-center justify-center" style={{ backgroundColor: `${section.color}12` }}>
                <section.icon className="w-4 h-4" style={{ color: section.color }} />
              </div>
              <span className="text-sm text-[color:var(--app-text)]">{section.title}</span>
            </div>
            <div className="divide-y" style={{ borderColor: "var(--app-border)" }}>
              {section.items.map((item: any) => (
                <div key={item.key} className="flex items-center justify-between px-4 py-3.5 transition-colors hover:bg-[color:var(--app-surface-quiet)]">
                  <div className="space-y-0.5">
                    <p className="text-xs text-[color:var(--app-text)]">{item.label}</p>
                    <p className="text-[11px] text-[color:var(--app-text-soft)]">{item.desc}</p>
                  </div>
                  {item.type === "toggle" ? (
                    <Toggle enabled={!!settings[item.key]} onChange={() => toggleBool(item.key)} color={item.color} />
                  ) : item.type === "select" ? (
                    <SelectField value={settings[item.key] || ""} options={item.options} onChange={(v) => updateSetting(item.key, v)} />
                  ) : item.type === "input" ? (
                    <InputField
                      type={item.inputType}
                      value={settings[item.key] ?? ""}
                      min={item.min}
                      max={item.max}
                      onChange={(v) => updateSetting(item.key, item.inputType === "number" ? Number(v) : v)}
                    />
                  ) : null}
                </div>
              ))}
            </div>
          </GlassCard>
        ))}

        {desktopAvailable && desktopStatus && (
          <GlassCard delay={0.25} className="overflow-hidden">
            <div className="p-4 border-b border-white/[0.04] flex items-center gap-3">
              <div className="w-8 h-8 rounded-xl flex items-center justify-center bg-[#00D4FF]/12">
                <Monitor className="w-4 h-4 text-[#00D4FF]" />
              </div>
              <span className="text-sm text-white/70">Desktop Shell</span>
            </div>
            <div className="divide-y divide-white/[0.03]">
              <div className="flex items-center justify-between px-4 py-3.5">
                <div className="space-y-0.5">
                  <p className="text-xs text-white/70">Backend service</p>
                  <p className="text-[11px] text-white/25">
                    {desktopStatus.backendReady ? `Healthy at ${desktopStatus.backendUrl}` : desktopStatus.lastBackendError || "Starting local backend service"}
                  </p>
                </div>
                <span className={`text-[11px] ${desktopStatus.backendReady ? "text-[#4ECDC4]" : "text-[#F59E0B]"}`}>
                  {desktopStatus.backendReady ? "Ready" : "Offline"}
                </span>
              </div>
              <div className="flex items-center justify-between px-4 py-3.5 hover:bg-white/[0.015] transition-colors">
                <div className="space-y-0.5">
                  <p className="text-xs text-white/70">Start on login</p>
                  <p className="text-[11px] text-white/25">Launch the desktop shell automatically when Windows starts.</p>
                </div>
                <Toggle enabled={desktopStatus.autoLaunch} onChange={() => void toggleDesktopSetting("autoLaunch")} color="#00D4FF" />
              </div>
              <div className="flex items-center justify-between px-4 py-3.5 hover:bg-white/[0.015] transition-colors">
                <div className="space-y-0.5">
                  <p className="text-xs text-white/70">Minimize to tray</p>
                  <p className="text-[11px] text-white/25">Keep Jarvis running in the background when the window is closed.</p>
                </div>
                <Toggle enabled={desktopStatus.minimizeToTray} onChange={() => void toggleDesktopSetting("minimizeToTray")} color="#00D4FF" />
              </div>
              <div className="flex items-center justify-between px-4 py-3.5 hover:bg-white/[0.015] transition-colors">
                <div className="space-y-0.5">
                  <p className="text-xs text-white/70">Always on top</p>
                  <p className="text-[11px] text-white/25">Keep the Jarvis desktop window above other windows while working.</p>
                </div>
                <Toggle enabled={desktopStatus.alwaysOnTop} onChange={() => void toggleAlwaysOnTop()} color="#00D4FF" />
              </div>
              <div className="flex items-center justify-between px-4 py-3.5">
                <div className="space-y-0.5">
                  <p className="text-xs text-white/70">Global summon hotkey</p>
                  <p className="text-[11px] text-white/25">Bring Jarvis to the front from anywhere on the desktop.</p>
                </div>
                <span className="text-[11px] text-white/40 font-mono">{desktopStatus.hotkey}</span>
              </div>
              <div className="flex items-center justify-between px-4 py-3.5">
                <div className="space-y-0.5">
                  <p className="text-xs text-white/70">Crash recovery</p>
                  <p className="text-[11px] text-white/25">The shell restarts the local backend if it dies unexpectedly.</p>
                </div>
                <button
                  onClick={() => void restartDesktopBackend()}
                  className="inline-flex items-center gap-2 rounded-lg border border-white/[0.06] bg-white/[0.03] px-3 py-1.5 text-[11px] text-white/55 hover:bg-white/[0.05]"
                >
                  <RefreshCcw className="w-3.5 h-3.5" />
                  Restart
                </button>
              </div>
            </div>
          </GlassCard>
        )}

        {desktopAvailable && desktopStatus && (
          <GlassCard delay={0.3} className="overflow-hidden">
            <div className="p-4 border-b border-white/[0.04] flex items-center gap-3">
              <div className="w-8 h-8 rounded-xl flex items-center justify-center bg-[#4ECDC4]/12">
                <HardDrive className="w-4 h-4 text-[#4ECDC4]" />
              </div>
              <span className="text-sm text-white/70">OS Features</span>
            </div>
            <div className="space-y-4 p-4">
              <div className="grid gap-3 sm:grid-cols-2">
                {[
                  { label: "Open Desktop", key: "desktop", icon: FolderOpen, path: desktopStatus.knownPaths.desktop },
                  { label: "Open Downloads", key: "downloads", icon: FolderOpen, path: desktopStatus.knownPaths.downloads },
                  { label: "Open Documents", key: "documents", icon: FolderOpen, path: desktopStatus.knownPaths.documents },
                  { label: "Open Logs", key: "logs", icon: SquareTerminal, path: desktopStatus.knownPaths.logs },
                  { label: "Open Repo Root", key: "repo", icon: FolderOpen, path: desktopStatus.knownPaths.repoRoot },
                ].map((item) => (
                  <button
                    key={item.key}
                    onClick={() =>
                      void withDesktopAction(item.key, async () => {
                        await getDesktopBridge()?.openPath(item.path);
                      })
                    }
                    className="flex items-center justify-between rounded-xl border border-white/[0.06] bg-white/[0.03] px-3 py-2.5 text-left text-white/70 hover:bg-white/[0.05]"
                  >
                    <span className="inline-flex items-center gap-2 text-xs">
                      <item.icon className="h-3.5 w-3.5 text-[#4ECDC4]" />
                      {item.label}
                    </span>
                    <span className="text-[10px] text-white/25">{desktopBusy === item.key ? "..." : "Open"}</span>
                  </button>
                ))}
                <button
                  onClick={() =>
                    void withDesktopAction("pick-folder", async () => {
                      const picked = await getDesktopBridge()?.pickFolder();
                      if (picked) {
                        await copyText(picked);
                      }
                    })
                  }
                  className="flex items-center justify-between rounded-xl border border-white/[0.06] bg-white/[0.03] px-3 py-2.5 text-left text-white/70 hover:bg-white/[0.05]"
                >
                  <span className="inline-flex items-center gap-2 text-xs">
                    <FolderOpen className="h-3.5 w-3.5 text-[#4ECDC4]" />
                    Pick Folder
                  </span>
                  <span className="text-[10px] text-white/25">{desktopBusy === "pick-folder" ? "..." : "Copy path"}</span>
                </button>
                <button
                  onClick={() =>
                    void withDesktopAction("notify", async () => {
                      await getDesktopBridge()?.notify({
                        title: "J.A.R.V.I.S Desktop",
                        body: "Native notifications are working.",
                      });
                    })
                  }
                  className="flex items-center justify-between rounded-xl border border-white/[0.06] bg-white/[0.03] px-3 py-2.5 text-left text-white/70 hover:bg-white/[0.05]"
                >
                  <span className="inline-flex items-center gap-2 text-xs">
                    <Bell className="h-3.5 w-3.5 text-[#4ECDC4]" />
                    Test Notification
                  </span>
                  <span className="text-[10px] text-white/25">{desktopBusy === "notify" ? "..." : "Send"}</span>
                </button>
                <button
                  onClick={() =>
                    void withDesktopAction("clipboard", async () => {
                      const text = await getDesktopBridge()?.readClipboardText();
                      await copyText(text || "");
                    })
                  }
                  className="flex items-center justify-between rounded-xl border border-white/[0.06] bg-white/[0.03] px-3 py-2.5 text-left text-white/70 hover:bg-white/[0.05]"
                >
                  <span className="inline-flex items-center gap-2 text-xs">
                    <Clipboard className="h-3.5 w-3.5 text-[#4ECDC4]" />
                    Refresh Clipboard
                  </span>
                  <span className="text-[10px] text-white/25">{desktopBusy === "clipboard" ? "..." : "Round-trip"}</span>
                </button>
                <button
                  onClick={() =>
                    void withDesktopAction("minimize", async () => {
                      await getDesktopBridge()?.minimizeWindow();
                    })
                  }
                  className="flex items-center justify-between rounded-xl border border-white/[0.06] bg-white/[0.03] px-3 py-2.5 text-left text-white/70 hover:bg-white/[0.05]"
                >
                  <span className="inline-flex items-center gap-2 text-xs">
                    <Minimize2 className="h-3.5 w-3.5 text-[#4ECDC4]" />
                    Minimize Window
                  </span>
                  <span className="text-[10px] text-white/25">{desktopBusy === "minimize" ? "..." : "Now"}</span>
                </button>
                <button
                  onClick={() =>
                    void withDesktopAction("release-notes", async () => {
                      await getDesktopBridge()?.openExternal("https://github.com/electron/electron/releases");
                    })
                  }
                  className="flex items-center justify-between rounded-xl border border-white/[0.06] bg-white/[0.03] px-3 py-2.5 text-left text-white/70 hover:bg-white/[0.05]"
                >
                  <span className="inline-flex items-center gap-2 text-xs">
                    <ExternalLink className="h-3.5 w-3.5 text-[#4ECDC4]" />
                    Open External URL
                  </span>
                  <span className="text-[10px] text-white/25">{desktopBusy === "release-notes" ? "..." : "Browser"}</span>
                </button>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
                  <p className="text-[11px] text-white/45">Machine</p>
                  <p className="mt-1 text-xs text-white/75">{desktopStatus.system.hostname}</p>
                  <p className="text-[11px] text-white/30">{desktopStatus.platform} {desktopStatus.system.release} ({desktopStatus.system.arch})</p>
                </div>
                <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
                  <p className="text-[11px] text-white/45">Resources</p>
                  <p className="mt-1 text-xs text-white/75">{desktopStatus.system.cpuCount} CPU threads</p>
                  <p className="text-[11px] text-white/30">
                    {formatBytes(desktopStatus.system.usedMemory)} used / {formatBytes(desktopStatus.system.totalMemory)} total
                  </p>
                </div>
              </div>

              <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3 space-y-2">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-[11px] text-white/45">Desktop diagnostics</p>
                    <p className="text-[11px] text-white/25">Known paths and the latest shell log tail.</p>
                  </div>
                  <button
                    onClick={() => void withDesktopAction("refresh-diagnostics", refreshDesktopDiagnostics)}
                    className="inline-flex items-center gap-2 rounded-lg border border-white/[0.06] bg-white/[0.03] px-3 py-1.5 text-[11px] text-white/55 hover:bg-white/[0.05]"
                  >
                    <RefreshCcw className="h-3.5 w-3.5" />
                    Refresh
                  </button>
                </div>
                <div className="grid gap-2 sm:grid-cols-2">
                  {Object.entries(desktopStatus.knownPaths).map(([key, value]) => (
                    <button
                      key={key}
                      onClick={() =>
                        void withDesktopAction(`path-${key}`, async () => {
                          await copyText(value);
                        })
                      }
                      className="rounded-lg border border-white/[0.05] bg-black/20 px-2.5 py-2 text-left"
                    >
                      <p className="text-[10px] uppercase tracking-wide text-white/30">{key}</p>
                      <p className="mt-1 line-clamp-2 text-[11px] text-white/60">{value}</p>
                    </button>
                  ))}
                </div>
                <div className="rounded-lg border border-white/[0.05] bg-black/30 p-3">
                  <p className="mb-2 text-[10px] uppercase tracking-wide text-white/30">desktop-shell.log</p>
                  <pre className="max-h-48 overflow-auto whitespace-pre-wrap text-[10px] leading-4 text-white/55">
                    {desktopLogTail || "No diagnostics loaded yet. Press Refresh."}
                  </pre>
                </div>
              </div>
            </div>
          </GlassCard>
        )}

        <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.5 }} className="text-center py-4 space-y-1">
          <p className="text-[11px] text-white/15 font-mono">JARVIS · Build {new Date().toISOString().slice(0, 10).replace(/-/g, "")}</p>
        </motion.div>
      </div>
    </div>
  );
}
