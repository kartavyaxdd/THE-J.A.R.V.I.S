import { useEffect, useState } from "react";
import { Play, Pause, CheckCircle2, ArrowRight, Zap } from "lucide-react";
import { GlassPanel } from "../components/jarvis/GlassPanel";
import { StatusChip } from "../components/jarvis/StatusChip";
import { formatRelativeTime, isUnavailableError, jarvisApi, normalizeError, type WorkflowExecutionRecord, type WorkflowRecord } from "../lib/jarvis";

export function WorkflowsPage() {
  const [selected, setSelected] = useState(0);
  const [workflows, setWorkflows] = useState<WorkflowRecord[]>([]);
  const [executions, setExecutions] = useState<WorkflowExecutionRecord[]>([]);
  const [error, setError] = useState("");
  const [serviceUnavailable, setServiceUnavailable] = useState(false);
  const workflow = workflows[selected];

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        setError("");
        const response = await jarvisApi.workflows();
        if (!cancelled) {
          setWorkflows(response.workflows || []);
          setSelected(0);
          setServiceUnavailable(false);
        }
      } catch (loadError) {
        if (!cancelled) {
          if (isUnavailableError(loadError)) {
            setServiceUnavailable(true);
            setError("Workflow service is not available on this backend right now.");
          } else {
            setError(normalizeError(loadError));
          }
        }
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;

    async function loadExecutions() {
      if (!workflow?.id) {
        setExecutions([]);
        return;
      }
      try {
        const response = await jarvisApi.workflowExecutions(workflow.id);
        if (!cancelled) {
          setExecutions(response.executions || []);
        }
      } catch (loadError) {
        if (!cancelled) {
          if (!isUnavailableError(loadError)) {
            setError(normalizeError(loadError));
          }
        }
      }
    }

    loadExecutions();
    return () => {
      cancelled = true;
    };
  }, [workflow?.id]);

  async function runWorkflow() {
    if (!workflow?.id) {
      return;
    }
    try {
      setError("");
      await jarvisApi.workflowExecute(workflow.id);
      const response = await jarvisApi.workflowExecutions(workflow.id);
      setExecutions(response.executions || []);
    } catch (runError) {
      if (isUnavailableError(runError)) {
        setServiceUnavailable(true);
        setError("Workflow execution is unavailable because the backend workflow service is offline.");
      } else {
        setError(normalizeError(runError));
      }
    }
  }

  return (
    <div className="px-4 pt-12 pb-4 space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-white">Workflows</h2>
        <button className="px-3 py-1.5 rounded-xl bg-[rgba(0,212,255,0.1)] text-[#00d4ff] text-xs border border-[rgba(0,212,255,0.2)] flex items-center gap-1.5">
          <Zap className="w-3 h-3" /> New
        </button>
      </div>

      {error && <div className="text-[11px] text-[#ffb800]">{error}</div>}
      {serviceUnavailable && <div className="text-[11px] text-[#6b6b80]">Workflow UI is available, but it depends on the optional backend workflow module.</div>}

      <div className="space-y-2">
        {workflows.length === 0 && <div className="text-[11px] text-[#6b6b80]">No workflows have been created yet.</div>}
        {workflows.map((item, index) => (
          <button
            key={item.id}
            onClick={() => setSelected(index)}
            className={`w-full text-left px-4 py-3 rounded-xl border transition-colors ${
              selected === index
                ? "bg-[rgba(0,212,255,0.05)] border-[rgba(0,212,255,0.12)]"
                : "bg-[#12121a]/80 border-[rgba(255,255,255,0.04)] active:bg-[rgba(255,255,255,0.04)]"
            }`}
          >
            <div className="flex items-center justify-between">
              <span className="text-[13px] text-[#e2e2ea]">{item.name}</span>
              <StatusChip label={item.enabled ? "Enabled" : "Disabled"} status={item.enabled ? "active" : "idle"} />
            </div>
            <div className="flex items-center gap-3 mt-1">
              <span className="text-[10px] text-[#4a4a5e]">{item.steps?.length || 0} steps</span>
              <span className="text-[10px] text-[#4a4a5e]">{item.execution_count || 0} runs</span>
              <span className="text-[10px] text-[#00e676]">{item.error_count || 0} errors</span>
            </div>
          </button>
        ))}
      </div>

      {workflow && (
        <GlassPanel glow="cyan" className="p-4">
          <div className="flex items-center justify-between mb-4">
            <div>
              <div className="text-sm text-white" style={{ fontWeight: 500 }}>{workflow.name}</div>
              <div className="text-[10px] text-[#6b6b80] mt-0.5">{workflow.description || "No description"}</div>
            </div>
            <div className="flex gap-1.5">
              <button onClick={runWorkflow} className="p-2 rounded-lg bg-[rgba(0,230,118,0.1)] text-[#00e676] border border-[rgba(0,230,118,0.15)]">
                <Play className="w-3.5 h-3.5" />
              </button>
              <button className="p-2 rounded-lg bg-[rgba(255,255,255,0.04)] text-[#6b6b80] border border-[rgba(255,255,255,0.06)]">
                <Pause className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          <div className="flex items-center gap-1.5 flex-wrap">
            {(workflow.steps || []).map((step, index) => (
              <div key={step.id} className="flex items-center gap-1.5">
                <div className="px-2.5 py-1.5 rounded-lg bg-[rgba(255,255,255,0.03)] border border-[rgba(255,255,255,0.06)] text-[10px] text-[#a0a0b8] flex items-center gap-1.5">
                  <CheckCircle2 className="w-2.5 h-2.5 text-[#00e676]" />
                  {step.name || step.id}
                </div>
                {index < (workflow.steps || []).length - 1 && <ArrowRight className="w-2.5 h-2.5 text-[#3a3a4e]" />}
              </div>
            ))}
          </div>

          <div className="grid grid-cols-3 gap-2 mt-4">
            <div className="text-center py-2 rounded-lg bg-[rgba(255,255,255,0.02)]">
              <div className="text-base text-white" style={{ fontWeight: 600 }}>{workflow.execution_count || 0}</div>
              <div className="text-[9px] text-[#6b6b80]">Runs</div>
            </div>
            <div className="text-center py-2 rounded-lg bg-[rgba(255,255,255,0.02)]">
              <div className="text-base text-[#00e676]" style={{ fontWeight: 600 }}>{Math.max(0, (workflow.execution_count || 0) - (workflow.error_count || 0))}</div>
              <div className="text-[9px] text-[#6b6b80]">Healthy</div>
            </div>
            <div className="text-center py-2 rounded-lg bg-[rgba(255,255,255,0.02)]">
              <div className="text-base text-[#a0a0b8]" style={{ fontWeight: 600 }}>{workflow.steps?.length || 0}</div>
              <div className="text-[9px] text-[#6b6b80]">Steps</div>
            </div>
          </div>

          <div className="mt-4 space-y-2">
            <div className="text-[10px] text-[#6b6b80] uppercase tracking-wide">Recent Executions</div>
            {executions.length === 0 && <div className="text-[11px] text-[#6b6b80]">No execution history yet.</div>}
            {executions.slice(0, 4).map((execution) => (
              <div key={execution.id} className="flex items-center justify-between rounded-lg bg-[rgba(255,255,255,0.02)] px-3 py-2">
                <div>
                  <div className="text-[11px] text-[#e2e2ea] capitalize">{execution.status}</div>
                  <div className="text-[9px] text-[#4a4a5e]">
                    {execution.steps_executed || 0}/{execution.steps_total || 0} steps • {formatRelativeTime(execution.finished_at || execution.started_at)}
                  </div>
                </div>
                <StatusChip label={execution.status} status={execution.status === "completed" ? "success" : execution.status === "running" ? "active" : "warning"} />
              </div>
            ))}
          </div>
        </GlassPanel>
      )}
    </div>
  );
}
