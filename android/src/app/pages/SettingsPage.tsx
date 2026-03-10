import { useEffect, useState } from "react";
import { Shield, Bell, Lock, Clock, Server, Unlock, Trash2, LogOut } from "lucide-react";
import { GlassPanel } from "../components/jarvis/GlassPanel";
import {
  clearAuthToken,
  clearRemoteControlToken,
  formatRelativeTime,
  getApiBaseUrl,
  jarvisApi,
  normalizeError,
  readBooleanEntries,
  setApiBaseUrl,
  setRemoteControlToken,
  titleCase,
  toStatus,
  type BrowserRunRecord,
  type DesktopTrustStatusResponse,
  type SettingsResponse,
} from "../lib/jarvis";
import { clearMissionFeed } from "../lib/missionFeed";
import { ensureNotificationPermission } from "../lib/notifications";

function Toggle({
  label,
  desc,
  value,
  onToggle,
}: {
  label: string;
  desc: string;
  value: boolean;
  onToggle: () => void;
}) {
  return (
    <div className="flex items-start justify-between py-3">
      <div className="pr-4">
        <div className="text-[13px] text-[#e2e2ea]">{label}</div>
        <div className="text-[11px] text-[#6b6b80] mt-0.5">{desc}</div>
      </div>
      <button
        onClick={onToggle}
        className={`relative w-10 h-5 rounded-full transition-colors shrink-0 mt-0.5 ${value ? "bg-[#00d4ff]" : "bg-[#2a2a3e]"}`}
      >
        <div
          className={`absolute top-0.5 w-4 h-4 rounded-full bg-white transition-transform ${value ? "left-5.5" : "left-0.5"}`}
        />
      </button>
    </div>
  );
}

export function SettingsPage() {
  const [baseUrl, setBaseUrlInput] = useState(getApiBaseUrl());
  const [settingsResponse, setSettingsResponse] = useState<SettingsResponse | null>(null);
  const [trust, setTrust] = useState<DesktopTrustStatusResponse | null>(null);
  const [auditLog, setAuditLog] = useState<BrowserRunRecord[]>([]);
  const [error, setError] = useState("");
  const [notificationPermission, setNotificationPermission] = useState("default");

  async function load() {
    try {
      setError("");
      const [settings, trustStatus, browserRuns] = await Promise.all([
        jarvisApi.settings(),
        jarvisApi.desktopTrustStatus().catch(() => ({
          active: false,
          trusted: false,
          session_id: "",
          seconds_remaining: 0,
          device_name: "",
        })),
        jarvisApi.browserRuns(5).catch(() => ({ total: 0, runs: [] })),
      ]);
      setSettingsResponse(settings);
      setTrust(trustStatus);
      setAuditLog(browserRuns.runs || []);
      if (typeof window !== "undefined" && "Notification" in window) {
        setNotificationPermission(Notification.permission);
      }
    } catch (loadError) {
      setError(normalizeError(loadError));
    }
  }

  useEffect(() => {
    void load();
  }, []);

  const booleanSettings = readBooleanEntries(settingsResponse?.settings || {}).slice(0, 8);

  async function handleToggle(key: string, value: boolean) {
    try {
      const updated = await jarvisApi.updateSettings({ [key]: !value });
      setSettingsResponse(updated);
    } catch (toggleError) {
      setError(normalizeError(toggleError));
    }
  }

  async function unlockDesktop() {
    try {
      const unlocked = await jarvisApi.desktopUnlock();
      setRemoteControlToken(unlocked.remote_control_token);
      await load();
    } catch (unlockError) {
      setError(normalizeError(unlockError));
    }
  }

  async function lockDesktop() {
    try {
      await jarvisApi.desktopLock();
      clearRemoteControlToken();
      await load();
    } catch (lockError) {
      setError(normalizeError(lockError));
    }
  }

  function saveBaseUrl() {
    setApiBaseUrl(baseUrl);
    setError("");
  }

  function logout() {
    clearRemoteControlToken();
    clearAuthToken();
    setTrust(null);
    setError("");
  }

  async function enableNotifications() {
    const permission = await ensureNotificationPermission();
    setNotificationPermission(permission);
  }

  return (
    <div className="px-4 pt-12 pb-4 space-y-4">
      <h2 className="text-white">Settings</h2>

      {error && <div className="text-[11px] text-[#ffb800]">{error}</div>}

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 mb-2">
          <Server className="w-3.5 h-3.5 text-[#00d4ff]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>
            Backend
          </span>
        </div>
        <div className="space-y-3">
          <input
            value={baseUrl}
            onChange={(event) => setBaseUrlInput(event.target.value)}
            className="w-full bg-[#0a0a0f] border border-[rgba(255,255,255,0.06)] rounded-xl px-3 py-2 text-[12px] text-[#e2e2ea] outline-none"
          />
          <button
            onClick={saveBaseUrl}
            className="w-full py-2 rounded-xl bg-[rgba(0,212,255,0.1)] text-[#00d4ff] text-[11px] border border-[rgba(0,212,255,0.2)]"
          >
            Save Backend URL
          </button>
          <div className="text-[10px] text-[#6b6b80] leading-relaxed">
            Real phones should use your computer&apos;s LAN IP, for example `http://192.168.x.x:8000`. The
            emulator-only loopback address is `http://10.0.2.2:8000`.
          </div>
        </div>
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 mb-2">
          <Shield className="w-3.5 h-3.5 text-[#00e676]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>
            Trust & Autonomy
          </span>
        </div>
        <div className="divide-y divide-[rgba(255,255,255,0.04)]">
          <div className="py-3">
            <div className="flex items-center justify-between">
              <div>
                <div className="text-[13px] text-[#e2e2ea]">Desktop trust session</div>
                <div className="text-[11px] text-[#6b6b80] mt-0.5">
                  {trust?.trusted ? `${trust.device_name} | ${trust.seconds_remaining}s remaining` : "No trusted desktop session"}
                </div>
              </div>
              <button
                onClick={trust?.trusted ? lockDesktop : unlockDesktop}
                className="px-3 py-1.5 rounded-xl bg-[rgba(0,212,255,0.08)] text-[#00d4ff] text-[10px] border border-[rgba(0,212,255,0.12)]"
              >
                {trust?.trusted ? "Lock" : "Unlock"}
              </button>
            </div>
          </div>
          {booleanSettings.slice(0, 3).map(([key, value]) => (
            <Toggle
              key={key}
              label={titleCase(key)}
              desc={`Live backend setting: ${key}`}
              value={value}
              onToggle={() => handleToggle(key, value)}
            />
          ))}
        </div>
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 mb-2">
          <Lock className="w-3.5 h-3.5 text-[#ffb800]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>
            Desktop Session
          </span>
        </div>
        <div className="divide-y divide-[rgba(255,255,255,0.04)]">
          <div className="flex items-start justify-between py-3">
            <div className="pr-4">
              <div className="text-[13px] text-[#e2e2ea]">Trust status</div>
              <div className="text-[11px] text-[#6b6b80] mt-0.5">{trust?.trusted ? "Active trusted control" : "Locked"}</div>
            </div>
            <span
              className={`text-[10px] px-2 py-1 rounded-full border ${
                trust?.trusted
                  ? "bg-[rgba(0,230,118,0.12)] text-[#00e676] border-[rgba(0,230,118,0.2)]"
                  : "bg-[rgba(255,184,0,0.12)] text-[#ffb800] border-[rgba(255,184,0,0.2)]"
              }`}
            >
              {trust?.trusted ? "Unlocked" : "Locked"}
            </span>
          </div>
          <div className="flex items-start justify-between py-3">
            <div className="pr-4">
              <div className="text-[13px] text-[#e2e2ea]">Session device</div>
              <div className="text-[11px] text-[#6b6b80] mt-0.5">{trust?.device_name || "Unknown device"}</div>
            </div>
            <Unlock className="w-4 h-4 text-[#6b6b80] mt-1" />
          </div>
        </div>
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 mb-2">
          <Bell className="w-3.5 h-3.5 text-[#0088ff]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>
            Live Settings
          </span>
        </div>
        <div className="mb-3 p-3 rounded-xl bg-[rgba(255,255,255,0.02)] border border-[rgba(255,255,255,0.04)]">
          <div className="flex items-center justify-between">
            <div>
              <div className="text-[13px] text-[#e2e2ea]">Companion alerts</div>
              <div className="text-[11px] text-[#6b6b80] mt-0.5">Current permission: {notificationPermission}</div>
            </div>
            <button
              onClick={enableNotifications}
              className="px-3 py-1.5 rounded-xl bg-[rgba(0,136,255,0.12)] text-[#00d4ff] text-[10px] border border-[rgba(0,136,255,0.2)]"
            >
              Enable
            </button>
          </div>
        </div>
        <div className="divide-y divide-[rgba(255,255,255,0.04)]">
          {booleanSettings.slice(3).map(([key, value]) => (
            <Toggle
              key={key}
              label={titleCase(key)}
              desc={`Live backend setting: ${key}`}
              value={value}
              onToggle={() => handleToggle(key, value)}
            />
          ))}
          {booleanSettings.length === 0 && (
            <div className="py-3 text-[11px] text-[#6b6b80]">No boolean settings were exposed by the backend.</div>
          )}
        </div>
      </GlassPanel>

      <GlassPanel className="p-0 overflow-hidden">
        <div className="flex items-center gap-2 px-4 py-3 border-b border-[rgba(255,255,255,0.06)]">
          <Clock className="w-3.5 h-3.5 text-[#6b6b80]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>
            Audit Log
          </span>
        </div>
        <div className="divide-y divide-[rgba(255,255,255,0.04)]">
          {auditLog.length === 0 && <div className="px-4 py-4 text-[11px] text-[#6b6b80]">No recent browser activity found.</div>}
          {auditLog.map((log) => (
            <div key={log.run_id} className="flex items-center justify-between px-4 py-3">
              <div className="flex items-center gap-2.5">
                <div
                  className={`w-1.5 h-1.5 rounded-full ${
                    toStatus(log.status) === "success"
                      ? "bg-[#00e676]"
                      : toStatus(log.status) === "error"
                        ? "bg-[#ff3b5c]"
                        : "bg-[#00d4ff]"
                  }`}
                />
                <div>
                  <div className="text-[12px] text-[#e2e2ea]">{log.goal}</div>
                  <div className="text-[9px] text-[#4a4a5e]">{log.status}</div>
                </div>
              </div>
              <span className="text-[9px] text-[#4a4a5e]">{formatRelativeTime(log.finished_at || log.created_at)}</span>
            </div>
          ))}
        </div>
      </GlassPanel>

      <button
        onClick={() => clearMissionFeed()}
        className="w-full flex items-center justify-center gap-2 rounded-2xl border border-[rgba(255,59,92,0.2)] bg-[rgba(255,59,92,0.08)] px-4 py-3 text-[#ff808f]"
      >
        <Trash2 className="w-4 h-4" />
        <span className="text-[12px]">Clear local mission feed</span>
      </button>

      <button
        onClick={logout}
        className="w-full flex items-center justify-center gap-2 rounded-2xl border border-[rgba(0,212,255,0.16)] bg-[rgba(0,212,255,0.08)] px-4 py-3 text-[#8de7ff]"
      >
        <LogOut className="w-4 h-4" />
        <span className="text-[12px]">Logout and clear local trust</span>
      </button>
    </div>
  );
}
