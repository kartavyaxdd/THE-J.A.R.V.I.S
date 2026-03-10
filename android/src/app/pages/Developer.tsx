import { useEffect, useState } from "react";
import { GitBranch, Bug, FileCode, XCircle } from "lucide-react";
import { GlassPanel } from "../components/jarvis/GlassPanel";
import { StatusChip } from "../components/jarvis/StatusChip";
import { formatRelativeTime, isUnavailableError, jarvisApi, normalizeError, titleCase } from "../lib/jarvis";

export function Developer() {
  const [health, setHealth] = useState<any>(null);
  const [workflows, setWorkflows] = useState<any[]>([]);
  const [browserRuns, setBrowserRuns] = useState<any[]>([]);
  const [error, setError] = useState("");
  const [workflowUnavailable, setWorkflowUnavailable] = useState(false);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        const [healthResponse, workflowsResponse, browserResponse] = await Promise.allSettled([
          jarvisApi.healthDeep(),
          jarvisApi.workflows(),
          jarvisApi.browserRuns(8),
        ]);
        if (!cancelled) {
          if (healthResponse.status === "fulfilled") {
            setHealth(healthResponse.value);
          }
          if (workflowsResponse.status === "fulfilled") {
            setWorkflows(workflowsResponse.value.workflows || []);
            setWorkflowUnavailable(false);
          } else if (isUnavailableError(workflowsResponse.reason)) {
            setWorkflows([]);
            setWorkflowUnavailable(true);
          }
          if (browserResponse.status === "fulfilled") {
            setBrowserRuns(browserResponse.value.runs || []);
          }
        }
      } catch (loadError) {
        if (!cancelled) {
          setError(normalizeError(loadError));
        }
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, []);

  const services = Object.entries(health?.services || {});
  const failures = browserRuns.filter((run) => run.status === "failed");

  return (
    <div className="px-4 pt-12 pb-4 space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-white">Developer</h2>
        <StatusChip label={`${services.length} services`} status="active" />
      </div>

      {error && <div className="text-[11px] text-[#ffb800]">{error}</div>}

      <div className="grid grid-cols-2 gap-3">
        {services.map(([name, ok]) => (
          <GlassPanel key={name} glow={ok ? "none" : "amber"} className="p-3">
            <div className="flex items-center justify-between mb-2">
              <FileCode className="w-3.5 h-3.5 text-[#6b6b80]" />
              <div className={`w-1.5 h-1.5 rounded-full ${ok ? "bg-[#00e676]" : "bg-[#ffb800]"}`} />
            </div>
            <div className="text-[12px] text-white" style={{ fontWeight: 500 }}>{titleCase(name)}</div>
            <div className="flex items-center gap-1.5 mt-1">
              <span className="text-[9px] text-[#8b5cf6]">Service</span>
              <span className="text-[9px] text-[#4a4a5e] flex items-center gap-0.5">
                <GitBranch className="w-2 h-2" />runtime
              </span>
            </div>
            <div className="flex justify-between mt-2 pt-2 border-t border-[rgba(255,255,255,0.04)]">
              <span className="text-[9px] text-[#6b6b80]">{ok ? "Healthy" : "Offline"}</span>
              <span className={`text-[9px] ${ok ? "text-[#00e676]" : "text-[#ffb800]"}`}>{String(ok)}</span>
            </div>
          </GlassPanel>
        ))}
      </div>

      <GlassPanel className="p-0 overflow-hidden">
        <div className="flex items-center gap-2 px-4 py-3 border-b border-[rgba(255,255,255,0.06)]">
          <GitBranch className="w-3.5 h-3.5 text-[#8b5cf6]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>Workflow Runtime</span>
        </div>
        <div className="divide-y divide-[rgba(255,255,255,0.04)]">
          {workflowUnavailable && <div className="px-4 py-4 text-[11px] text-[#6b6b80]">Workflow service is currently unavailable.</div>}
          {workflows.slice(0, 5).map((workflow) => (
            <div key={workflow.id} className="px-4 py-3">
              <div className="flex items-center justify-between">
                <span className="text-[12px] text-[#e2e2ea]">{workflow.name}</span>
                <StatusChip label={workflow.enabled ? "Enabled" : "Disabled"} status={workflow.enabled ? "success" : "idle"} />
              </div>
              <span className="text-[9px] text-[#4a4a5e]">{workflow.steps?.length || 0} steps • {workflow.execution_count || 0} runs</span>
            </div>
          ))}
        </div>
      </GlassPanel>

      <GlassPanel className="p-0 overflow-hidden">
        <div className="flex items-center gap-2 px-4 py-3 border-b border-[rgba(255,255,255,0.06)]">
          <Bug className="w-3.5 h-3.5 text-[#ff3b5c]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>Failures</span>
          <span className="ml-auto text-[9px] text-[#ff3b5c] bg-[rgba(255,59,92,0.1)] px-1.5 py-0.5 rounded-full">{failures.length}</span>
        </div>
        <div className="divide-y divide-[rgba(255,255,255,0.04)]">
          {failures.length === 0 && <div className="px-4 py-4 text-[11px] text-[#6b6b80]">No recent browser failures found.</div>}
          {failures.map((failure) => (
            <div key={failure.run_id} className="px-4 py-3">
              <div className="flex items-center gap-1.5">
                <XCircle className="w-3 h-3 text-[#ff3b5c] shrink-0" />
                <span className="text-[12px] text-[#e2e2ea] font-mono">{failure.goal}</span>
                <span className="text-[9px] text-[#4a4a5e] ml-auto">{formatRelativeTime(failure.finished_at || failure.created_at)}</span>
              </div>
              <p className="text-[10px] text-[#ff3b5c]/70 mt-0.5 ml-4 font-mono">{failure.error_message || failure.error_code || "Unknown failure"}</p>
            </div>
          ))}
        </div>
      </GlassPanel>
    </div>
  );
}
