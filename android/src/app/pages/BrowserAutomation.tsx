import { useEffect, useState } from "react";
import { Globe, Play, CheckCircle2, XCircle, Eye } from "lucide-react";
import { GlassPanel } from "../components/jarvis/GlassPanel";
import { StatusChip } from "../components/jarvis/StatusChip";
import { formatRelativeTime, jarvisApi, normalizeError, type BrowserRunRecord } from "../lib/jarvis";

export function BrowserAutomation() {
  const [selectedRun, setSelectedRun] = useState(0);
  const [runs, setRuns] = useState<BrowserRunRecord[]>([]);
  const [details, setDetails] = useState<BrowserRunRecord | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;

    async function loadRuns() {
      try {
        setError("");
        const response = await jarvisApi.browserRuns(12);
        if (!cancelled) {
          setRuns(response.runs || []);
          setSelectedRun(0);
        }
      } catch (loadError) {
        if (!cancelled) {
          setError(normalizeError(loadError));
        }
      }
    }

    loadRuns();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;

    async function loadDetails() {
      const run = runs[selectedRun];
      if (!run?.run_id) {
        setDetails(null);
        return;
      }
      try {
        const response = await jarvisApi.browserRun(run.run_id, true);
        if (!cancelled) {
          setDetails(response);
        }
      } catch (loadError) {
        if (!cancelled) {
          setError(normalizeError(loadError));
        }
      }
    }

    loadDetails();
    return () => {
      cancelled = true;
    };
  }, [runs, selectedRun]);

  const selected = runs[selectedRun];
  const stepLogs = details?.step_logs || [];

  return (
    <div className="px-4 pt-12 pb-4 space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-white">Browser</h2>
        <button className="px-3 py-1.5 rounded-xl bg-[rgba(0,212,255,0.1)] text-[#00d4ff] text-xs border border-[rgba(0,212,255,0.2)] flex items-center gap-1.5">
          <Play className="w-3 h-3" /> New Run
        </button>
      </div>

      {error && <div className="text-[11px] text-[#ffb800]">{error}</div>}

      <div className="flex gap-2 overflow-x-auto pb-1 -mx-1 px-1">
        {runs.length === 0 && <div className="text-[11px] text-[#6b6b80]">No browser agent runs recorded yet.</div>}
        {runs.map((run, index) => (
          <button
            key={run.run_id}
            onClick={() => setSelectedRun(index)}
            className={`shrink-0 px-3 py-2 rounded-xl border text-left ${
              selectedRun === index
                ? "bg-[rgba(0,212,255,0.06)] border-[rgba(0,212,255,0.15)]"
                : "bg-[rgba(255,255,255,0.02)] border-[rgba(255,255,255,0.04)]"
            }`}
          >
            <div className="flex items-center gap-1.5">
              {run.status === "succeeded" ? (
                <CheckCircle2 className="w-3 h-3 text-[#00e676]" />
              ) : (
                <XCircle className="w-3 h-3 text-[#ff3b5c]" />
              )}
              <span className="text-[11px] text-[#e2e2ea] whitespace-nowrap">{run.goal}</span>
            </div>
            <span className="text-[9px] text-[#4a4a5e] mt-0.5 block">{formatRelativeTime(run.finished_at || run.created_at)}</span>
          </button>
        ))}
      </div>

      <GlassPanel glow="cyan" className="p-4">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <Globe className="w-3.5 h-3.5 text-[#00d4ff]" />
            <span className="text-xs text-white" style={{ fontWeight: 500 }}>{selected?.goal || "No run selected"}</span>
          </div>
          <StatusChip label={selected?.status || "idle"} status={selected?.status === "succeeded" ? "success" : selected?.status === "failed" ? "error" : "active"} />
        </div>
        <div className="space-y-1">
          {stepLogs.length === 0 && <div className="text-[11px] text-[#6b6b80]">No detailed step logs for this run.</div>}
          {stepLogs.map((step: any, index) => (
            <div key={index} className="flex items-center gap-2.5 py-2 px-2 rounded-lg hover:bg-[rgba(255,255,255,0.02)]">
              <CheckCircle2 className={`w-3.5 h-3.5 shrink-0 ${step.status === "failed" ? "text-[#ff3b5c]" : "text-[#00e676]"}`} />
              <div className="flex-1 min-w-0">
                <div className="text-[12px] text-[#e2e2ea]">{String(step.title || step.step || step.action || "Step")}</div>
                <div className="text-[10px] text-[#4a4a5e] font-mono truncate">{String(step.detail || step.error || step.message || "")}</div>
              </div>
              <span className="text-[9px] text-[#4a4a5e] shrink-0">{String(step.duration_ms || step.duration || "")}</span>
            </div>
          ))}
        </div>
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 mb-3">
          <Eye className="w-3.5 h-3.5 text-[#8b5cf6]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>Results</span>
        </div>
        <div className="bg-[#0a0a0f] rounded-lg p-3 border border-[rgba(255,255,255,0.04)]" style={{ fontFamily: "'JetBrains Mono', monospace" }}>
          <pre className="text-[10px] text-[#a0a0b8] whitespace-pre-wrap leading-relaxed">{JSON.stringify(details?.final_data || {}, null, 2)}</pre>
        </div>
      </GlassPanel>
    </div>
  );
}
