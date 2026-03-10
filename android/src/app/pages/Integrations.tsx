import { useEffect, useMemo, useState } from "react";
import { Capacitor } from "@capacitor/core";
import { ExternalLink, Mail, CalendarDays, Landmark, Search, ShieldAlert, RefreshCcw } from "lucide-react";
import { GlassPanel } from "../components/jarvis/GlassPanel";
import {
  formatRelativeTime,
  jarvisApi,
  normalizeError,
  type IntegrationStatusRecord,
  type IntegrationStatusResponse,
} from "../lib/jarvis";
import { recordMissionEvent } from "../lib/missionFeed";

function iconForIntegration(name: string) {
  if (name === "gmail") {
    return Mail;
  }
  if (name === "calendar") {
    return CalendarDays;
  }
  return Landmark;
}

function statusStyles(status: string) {
  if (status === "online") {
    return "bg-[rgba(0,230,118,0.12)] text-[#00e676] border-[rgba(0,230,118,0.2)]";
  }
  if (status === "attention") {
    return "bg-[rgba(255,184,0,0.12)] text-[#ffb800] border-[rgba(255,184,0,0.2)]";
  }
  return "bg-[rgba(255,59,92,0.12)] text-[#ff808f] border-[rgba(255,59,92,0.2)]";
}

export function Integrations() {
  const [search, setSearch] = useState("");
  const [response, setResponse] = useState<IntegrationStatusResponse | null>(null);
  const [authCode, setAuthCode] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [authBusy, setAuthBusy] = useState(false);

  async function load() {
    try {
      setLoading(true);
      setError("");
      const next = await jarvisApi.integrationsStatus();
      setResponse(next);
    } catch (loadError) {
      setError(normalizeError(loadError));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  useEffect(() => {
    function handleResult(event: Event) {
      const detail = (event as CustomEvent<{ ok?: boolean; message?: string; error?: string }>).detail;
      if (detail?.message) {
        setError(detail.ok ? "" : detail.message);
      }
      void load();
    }

    window.addEventListener("jarvis:google-auth-result", handleResult);
    return () => window.removeEventListener("jarvis:google-auth-result", handleResult);
  }, []);

  const filtered = useMemo(() => {
    const items = response?.connectors || [];
    return items.filter((item) => {
      const haystack = `${item.name} ${item.label} ${item.group} ${item.details}`.toLowerCase();
      return !search || haystack.includes(search.toLowerCase());
    });
  }, [response?.connectors, search]);

  const connected = (response?.connectors || []).filter((item) => item.status === "online").length;
  const needsAttention = (response?.connectors || []).filter((item) => item.status === "attention").length;

  async function openGoogleAuth() {
    try {
      setError("");
      if (Capacitor.isNativePlatform()) {
        const authUrl = jarvisApi.googleMobileAuthStartUrl();
        window.open(authUrl, "_blank", "noopener,noreferrer");
        recordMissionEvent({
          category: "integration",
          status: "warning",
          title: "Opened Google re-auth flow",
          description: "Complete authorization in the browser. Jarvis will finish the exchange on the server and send you back to the app.",
          source: "integrations",
        });
        return;
      }

      const authResponse = await jarvisApi.googleAuthUrl();
      if (!authResponse.url) {
        throw new Error("Google re-auth URL is not available on this backend.");
      }
      window.open(authResponse.url, "_blank", "noopener,noreferrer");
      recordMissionEvent({
        category: "integration",
        status: "warning",
        title: "Opened Google re-auth flow",
        description: "Complete Gmail/Calendar authorization in the browser, then return to the app and refresh.",
        source: "integrations",
      });
    } catch (openError) {
      setError(normalizeError(openError));
    }
  }

  async function submitGoogleCode() {
    if (!authCode.trim()) {
      setError("Paste the Google authorization code first.");
      return;
    }
    try {
      setAuthBusy(true);
      setError("");
      const result = await jarvisApi.googleAuthCallback(authCode.trim());
      setAuthCode("");
      if (result.error) {
        throw new Error(result.error);
      }
      await load();
      recordMissionEvent({
        category: "integration",
        status: "success",
        title: "Google re-auth completed",
        description: result.message || "Gmail and Calendar tokens were updated.",
        source: "integrations",
      });
    } catch (submitError) {
      setError(normalizeError(submitError));
    } finally {
      setAuthBusy(false);
    }
  }

  return (
    <div className="px-4 pt-12 pb-4 space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-white">Integrations</h2>
          <p className="text-[11px] text-[#6b6b80] mt-0.5">
            {connected} online{needsAttention ? ` | ${needsAttention} need attention` : ""}
          </p>
        </div>
        <button
          onClick={() => void load()}
          className="px-3 py-1.5 rounded-xl bg-[rgba(0,212,255,0.1)] text-[#00d4ff] text-xs border border-[rgba(0,212,255,0.2)] flex items-center gap-1"
        >
          <RefreshCcw className="w-3 h-3" /> Refresh
        </button>
      </div>

      {error && <div className="text-[11px] text-[#ffb800]">{error}</div>}

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 mb-3">
          <ShieldAlert className="w-4 h-4 text-[#ffb800]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>
            Google Workspace
          </span>
        </div>
        <div className="space-y-2 text-[12px] text-[#d7d7e0]">
          <div className="flex items-center justify-between">
            <span>Authentication</span>
            <span className={response?.google?.authenticated ? "text-[#00e676]" : "text-[#ffb800]"}>
              {response?.google?.authenticated ? "Connected" : "Needs attention"}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span>Refresh token</span>
            <span className={response?.google?.has_refresh_token ? "text-[#00e676]" : "text-[#ff808f]"}>
              {response?.google?.has_refresh_token ? "Present" : "Missing"}
            </span>
          </div>
          {response?.google?.expires_at ? (
            <div className="flex items-center justify-between">
              <span>Expires</span>
              <span className="text-[#a0a0b8]">{formatRelativeTime(response.google.expires_at)}</span>
            </div>
          ) : null}
          {(response?.google?.message || response?.google?.warning) && (
            <div className="pt-2 border-t border-[rgba(255,255,255,0.04)] text-[11px] text-[#6b6b80] leading-relaxed">
              {response.google.warning || response.google.message}
            </div>
          )}
          <div className="pt-2">
            <button
              onClick={openGoogleAuth}
              className="w-full py-2 rounded-xl bg-[rgba(0,212,255,0.1)] text-[#00d4ff] text-[11px] border border-[rgba(0,212,255,0.2)] flex items-center justify-center gap-2"
            >
              <ExternalLink className="w-3.5 h-3.5" />
              Open Google Re-Auth
            </button>
          </div>
          <div className="pt-2 border-t border-[rgba(255,255,255,0.04)] space-y-2">
            <div className="text-[11px] text-[#6b6b80] leading-relaxed">
              Fallback only: if Google still lands on an unexpected page, copy the <span className="text-[#a0a0b8]">code=...</span> value from the browser URL and paste it here.
            </div>
            <input
              value={authCode}
              onChange={(event) => setAuthCode(event.target.value)}
              placeholder="Paste Google authorization code"
              className="w-full bg-[#0a0a0f] border border-[rgba(255,255,255,0.06)] rounded-xl px-3 py-2 text-[12px] text-[#e2e2ea] outline-none"
            />
            <button
              onClick={() => void submitGoogleCode()}
              disabled={authBusy || !authCode.trim()}
              className="w-full py-2 rounded-xl bg-[rgba(255,184,0,0.1)] text-[#ffb800] text-[11px] border border-[rgba(255,184,0,0.2)] disabled:opacity-40"
            >
              {authBusy ? "Exchanging code..." : "Finish Google Re-Auth"}
            </button>
          </div>
        </div>
      </GlassPanel>

      <div className="flex items-center gap-2 bg-[#12121a] border border-[rgba(255,255,255,0.06)] rounded-xl px-3 py-2.5">
        <Search className="w-4 h-4 text-[#6b6b80]" />
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search connectors..."
          className="bg-transparent text-sm text-[#e2e2ea] placeholder-[#4a4a5e] outline-none flex-1"
        />
      </div>

      <div className="grid grid-cols-2 gap-3">
        {loading && <div className="text-[11px] text-[#6b6b80]">Loading connector status...</div>}
        {!loading && filtered.length === 0 && <div className="text-[11px] text-[#6b6b80]">No connectors matched your search.</div>}
        {filtered.map((integration: IntegrationStatusRecord) => {
          const Icon = iconForIntegration(integration.name);
          return (
            <GlassPanel key={integration.name} className="p-3.5">
              <div className="flex items-start justify-between mb-2">
                <Icon className="w-5 h-5 text-[#00d4ff]" />
                <div className={`px-2 py-0.5 rounded-full border text-[9px] ${statusStyles(integration.status)}`}>
                  {integration.status}
                </div>
              </div>
              <div className="text-[12px] text-white" style={{ fontWeight: 500 }}>
                {integration.label}
              </div>
              <div className="text-[10px] text-[#4a4a5e] mt-1">{integration.group}</div>
              <div className="mt-2 text-[10px] text-[#a0a0b8] leading-relaxed min-h-[42px]">{integration.details}</div>
              <div className="flex justify-between mt-2 pt-2 border-t border-[rgba(255,255,255,0.04)]">
                <span className="text-[9px] text-[#4a4a5e]">{integration.available ? "registered" : "missing"}</span>
                <span className="text-[9px] text-[#6b6b80]">
                  {integration.requires_reauth ? "reauth" : integration.authenticated ? "ready" : "blocked"}
                </span>
              </div>
            </GlassPanel>
          );
        })}
      </div>
    </div>
  );
}
