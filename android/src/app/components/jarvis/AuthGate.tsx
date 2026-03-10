import { useCallback, useEffect, useRef, useState } from "react";
import { Server, RefreshCcw, Save } from "lucide-react";
import {
  getApiBaseUrl,
  setApiBaseUrl,
} from "../../lib/jarvis";

export function AuthGate({ children }: { children: React.ReactNode }) {
  const [loading, setLoading] = useState(true);
  const [authenticated, setAuthenticated] = useState(true);
  const [baseUrl, setBaseUrl] = useState(getApiBaseUrl());
  const [error, setError] = useState("");
  const probeStateRef = useRef("");
  const inFlightRef = useRef<Promise<void> | null>(null);

  const checkAuth = useCallback(async (reason: "bootstrap" | "config" | "manual" = "manual") => {
    const configuredBaseUrl = getApiBaseUrl();
    const nextProbeState = configuredBaseUrl;

    if (reason === "config" && probeStateRef.current === nextProbeState) {
      return;
    }

    if (inFlightRef.current) {
      await inFlightRef.current;
      return;
    }

    const runner = (async () => {
      probeStateRef.current = nextProbeState;

      try {
        setLoading(true);
        setError("");
        if (!configuredBaseUrl) {
          setAuthenticated(false);
          setError("Backend URL not configured. Save your Jarvis server URL on this phone before continuing.");
          return;
        }
        setAuthenticated(true);
      } catch (authError) {
        setError(String(authError || "Could not validate backend configuration."));
        setAuthenticated(false);
      } finally {
        setLoading(false);
        inFlightRef.current = null;
      }
    })();

    inFlightRef.current = runner;

    try {
      await runner;
    } finally {
      inFlightRef.current = null;
    }
  }, []);

  useEffect(() => {
    let disposed = false;

    const guardedCheck = async () => {
      await checkAuth("bootstrap");
      if (disposed) {
        return;
      }
    };

    void guardedCheck();
    const handleConfigChange = (event: Event) => {
      const detail = event instanceof CustomEvent ? (event.detail as Record<string, unknown> | undefined) : undefined;
      if (detail && !("apiBaseUrl" in detail)) {
        return;
      }
      void checkAuth("config");
    };
    window.addEventListener("jarvis:config-changed", handleConfigChange);
    return () => {
      disposed = true;
      window.removeEventListener("jarvis:config-changed", handleConfigChange);
    };
  }, [checkAuth]);

  function handleSaveBaseUrl() {
    setApiBaseUrl(baseUrl);
    setError("");
  }

  if (loading) {
    return (
      <div className="h-screen w-screen bg-[#0a0a0f] flex items-center justify-center px-6 text-center">
        <div>
          <div className="w-14 h-14 rounded-2xl bg-[rgba(0,212,255,0.1)] border border-[rgba(0,212,255,0.2)] flex items-center justify-center mx-auto mb-4">
            <RefreshCcw className="w-6 h-6 text-[#00d4ff] animate-spin" />
          </div>
          <div className="text-white">Connecting to J.A.R.V.I.S.</div>
          <div className="text-[12px] text-[#6b6b80] mt-2">{getApiBaseUrl()}</div>
        </div>
      </div>
    );
  }

  if (authenticated) {
    return <>{children}</>;
  }

  return (
    <div className="h-screen w-screen bg-[#0a0a0f] px-6 py-12 flex items-center justify-center">
      <div className="w-full max-w-sm rounded-[28px] border border-[rgba(255,255,255,0.06)] bg-[rgba(18,18,26,0.9)] p-6 shadow-[0_0_60px_rgba(0,0,0,0.35)]">
        <h1 className="text-white text-lg" style={{ fontWeight: 600 }}>Connect J.A.R.V.I.S.</h1>
        <p className="text-[12px] text-[#6b6b80] mt-2 leading-relaxed">
          Enter your Jarvis server URL and the app will connect directly without any PIN or app lock.
        </p>

        <div className="mt-5 rounded-2xl border border-[rgba(255,255,255,0.05)] bg-[rgba(255,255,255,0.02)] px-3 py-3 space-y-3">
          <div className="flex items-center gap-2 text-[11px] text-[#6b6b80]">
            <Server className="w-3.5 h-3.5" />
            <span>Backend URL</span>
          </div>
          <input
            type="url"
            value={baseUrl}
            onChange={(event) => setBaseUrl(event.target.value)}
            className="w-full rounded-xl border border-[rgba(255,255,255,0.06)] bg-[#0a0a0f] px-3 py-2 text-[12px] text-[#e2e2ea] outline-none"
          />
          <div className="flex gap-2">
            <button
              onClick={handleSaveBaseUrl}
              className="flex-1 rounded-2xl border border-[rgba(0,212,255,0.16)] bg-[rgba(0,212,255,0.08)] px-4 py-3 text-[#00d4ff] text-[12px] flex items-center justify-center gap-2"
            >
              <Save className="w-3.5 h-3.5" />
              Save URL
            </button>
            <button
              onClick={() => void checkAuth("manual")}
              className="flex-1 rounded-2xl border border-[rgba(255,255,255,0.08)] bg-[rgba(255,255,255,0.03)] px-4 py-3 text-[#aeb6c8] text-[12px] flex items-center justify-center gap-2"
            >
              <RefreshCcw className="w-3.5 h-3.5" />
              Retry
            </button>
          </div>
          <div className="text-[10px] text-[#6b6b80] leading-relaxed">
            Use your computer&apos;s LAN IP on a real phone, for example <span className="text-[#aeb6c8]">http://192.168.x.x:8000</span>. Use <span className="text-[#aeb6c8]">http://10.0.2.2:8000</span> only in the Android emulator.
          </div>
        </div>

        {error && <div className="mt-4 text-[11px] text-[#ffb800]">{error}</div>}
      </div>
    </div>
  );
}
