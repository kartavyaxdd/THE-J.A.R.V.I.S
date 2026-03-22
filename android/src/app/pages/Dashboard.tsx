import { useEffect, useMemo, useState } from "react";
import {
  Zap,
  Brain,
  MessageSquare,
  Globe,
  CheckCircle2,
  ArrowUpRight,
  Target,
  Activity,
  Bot,
  Cpu,
  BellRing,
  AlarmClock,
  Monitor,
  Shield,
  Sparkles,
  Workflow,
  Mic,
} from "lucide-react";
import { useNavigate } from "react-router";
import { GlassPanel } from "../components/jarvis/GlassPanel";
import { MetricCard } from "../components/jarvis/MetricCard";
import { StatusChip } from "../components/jarvis/StatusChip";
import { CommandBar } from "../components/jarvis/CommandBar";
import { ActivityItem } from "../components/jarvis/ActivityItem";
import { getAssistantReadinessSteps, getAssistantRuntimeAlert } from "../lib/assistantReadiness";
import {
  formatRelativeTime,
  isUnavailableError,
  jarvisApi,
  normalizeError,
  type BrowserRunRecord,
  type ChatSessionRecord,
  type DeepHealthResponse,
  type DesktopTrustStatusResponse,
  type GoalRecord,
  type ReminderRecord,
  type SoulStateResponse,
} from "../lib/jarvis";
import { getMissionFeed, recordMissionEvent, subscribeMissionFeed, type MissionEvent } from "../lib/missionFeed";
import { addAssistantListener, getAssistantState, isAssistantNativeAvailable, summonAssistant, type AssistantSnapshot } from "../lib/assistantNative";

export function Dashboard() {
  const navigate = useNavigate();
  const [time, setTime] = useState(new Date());
  const [loading, setLoading] = useState(true);
  const [actionBusy, setActionBusy] = useState(false);
  const [error, setError] = useState("");
  const [health, setHealth] = useState<DeepHealthResponse | null>(null);
  const [soul, setSoul] = useState<SoulStateResponse | null>(null);
  const [goals, setGoals] = useState<GoalRecord[]>([]);
  const [reminders, setReminders] = useState<ReminderRecord[]>([]);
  const [browserRuns, setBrowserRuns] = useState<BrowserRunRecord[]>([]);
  const [sessions, setSessions] = useState<ChatSessionRecord[]>([]);
  const [workflowCount, setWorkflowCount] = useState(0);
  const [desktopTrust, setDesktopTrust] = useState<DesktopTrustStatusResponse | null>(null);
  const [assistant, setAssistant] = useState<AssistantSnapshot | null>(null);
  const [missionFeed, setMissionFeed] = useState<MissionEvent[]>(getMissionFeed().slice(0, 4));
  const [commandResult, setCommandResult] = useState("");
  const [soulUnavailable, setSoulUnavailable] = useState(false);
  const [workflowUnavailable, setWorkflowUnavailable] = useState(false);

  useEffect(() => {
    const interval = window.setInterval(() => setTime(new Date()), 1000);
    return () => window.clearInterval(interval);
  }, []);

  useEffect(() => subscribeMissionFeed((events) => setMissionFeed(events.slice(0, 4))), []);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        setError("");
        const [
          healthResult,
          soulResult,
          goalsResult,
          remindersResult,
          browserResult,
          sessionResult,
          workflowResult,
          trustResult,
        ] = await Promise.allSettled([
          jarvisApi.healthDeep(),
          jarvisApi.soulState(),
          jarvisApi.goals(),
          jarvisApi.reminders(),
          jarvisApi.browserRuns(5),
          jarvisApi.chatSessions(),
          jarvisApi.workflows(),
          jarvisApi.desktopTrustStatus().catch(() => ({
            active: false,
            trusted: false,
            session_id: "",
            trusted_until: null,
            seconds_remaining: 0,
            device_name: "",
          })),
        ]);

        if (cancelled) {
          return;
        }

        if (healthResult.status === "fulfilled") {
          setHealth(healthResult.value);
        }
        if (soulResult.status === "fulfilled") {
          setSoul(soulResult.value);
          setSoulUnavailable(false);
        } else if (isUnavailableError(soulResult.reason)) {
          setSoul(null);
          setSoulUnavailable(true);
        }
        if (goalsResult.status === "fulfilled") {
          setGoals(goalsResult.value.goals || []);
        }
        if (remindersResult.status === "fulfilled") {
          setReminders(remindersResult.value || []);
        }
        if (browserResult.status === "fulfilled") {
          setBrowserRuns(browserResult.value.runs || []);
        }
        if (sessionResult.status === "fulfilled") {
          setSessions(sessionResult.value || []);
        }
        if (workflowResult.status === "fulfilled") {
          setWorkflowCount(workflowResult.value.total || workflowResult.value.workflows?.length || 0);
          setWorkflowUnavailable(false);
        } else if (isUnavailableError(workflowResult.reason)) {
          setWorkflowCount(0);
          setWorkflowUnavailable(true);
        }
        if (trustResult.status === "fulfilled") {
          setDesktopTrust(trustResult.value);
        }
        if (isAssistantNativeAvailable()) {
          setAssistant(await getAssistantState().catch(() => null));
        }
      } catch (loadError) {
        if (!cancelled) {
          setError(normalizeError(loadError));
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    void load();
    const interval = window.setInterval(load, 15000);
    return () => {
      cancelled = true;
      window.clearInterval(interval);
    };
  }, []);

  useEffect(() => {
    if (!isAssistantNativeAvailable()) {
      return;
    }
    let disposed = false;
    let subscription: { remove: () => Promise<void> } | null = null;
    void addAssistantListener("assistant_state", (payload) => {
      if (disposed) {
        return;
      }
      setAssistant(payload as AssistantSnapshot);
    }).then((nextSubscription) => {
      subscription = nextSubscription || null;
    });

    return () => {
      disposed = true;
      if (subscription) {
        void subscription.remove();
      }
    };
  }, []);

  const greeting = time.getHours() < 12 ? "Good morning" : time.getHours() < 18 ? "Good afternoon" : "Good evening";
  const serviceEntries = Object.entries(health?.services || {});
  const onlineServices = serviceEntries.filter(([, value]) => value).length;
  const topGoals = goals.slice(0, 3);
  const assistantLaunchBlockers = assistant?.launchReadiness?.blockers || [];
  const assistantReadinessSteps = getAssistantReadinessSteps(assistant);
  const assistantRuntimeAlert = getAssistantRuntimeAlert(assistant);
  const recentActivity = [
    ...browserRuns.slice(0, 2).map((run) => ({
      icon: Globe,
      title: run.goal,
      description: run.error_message || `${run.steps_executed || 0} steps / ${run.status}`,
      time: formatRelativeTime(run.finished_at || run.created_at),
      color: run.status === "failed" ? ("red" as const) : ("blue" as const),
    })),
    ...reminders.slice(0, 2).map((reminder) => ({
      icon: AlarmClock,
      title: reminder.message || reminder.title || "Reminder",
      description: reminder.scheduled_at || reminder.when || reminder.due_at || "Pending",
      time: formatRelativeTime(reminder.scheduled_at || reminder.when || reminder.due_at || undefined),
      color: "amber" as const,
    })),
    ...missionFeed.slice(0, 1).map((event) => ({
      icon: event.category === "desktop" ? Monitor : event.category === "voice" ? Mic : MessageSquare,
      title: event.title,
      description: event.description,
      time: formatRelativeTime(event.timestamp),
      color:
        event.status === "error"
          ? ("red" as const)
          : event.status === "warning"
            ? ("amber" as const)
            : ("cyan" as const),
    })),
  ].slice(0, 5);

  const metrics = [
    {
      label: "Goals",
      value: String(goals.length),
      change: topGoals.length ? `${topGoals.filter((goal) => (goal.progress || 0) >= 100).length} done` : "No goals",
      changeType: "neutral" as const,
      icon: CheckCircle2,
      glow: "cyan" as const,
    },
    {
      label: "Online Services",
      value: `${onlineServices}/${serviceEntries.length || 0}`,
      change: health?.status || "unknown",
      changeType: "neutral" as const,
      icon: Bot,
      glow: "blue" as const,
    },
    {
      label: "Messages Today",
      value: String(soul?.messages_today || 0),
      change: `${soul?.total_interactions || 0} total`,
      changeType: "up" as const,
      icon: Brain,
      glow: "violet" as const,
    },
    {
      label: "Automations",
      value: String(workflowCount),
      change: workflowUnavailable ? "service offline" : `${reminders.length} reminders`,
      changeType: "neutral" as const,
      icon: Zap,
      glow: "amber" as const,
    },
  ];

  async function handleAssistantCommand(query: string) {
    try {
      setActionBusy(true);
      setError("");
      const response = await jarvisApi.chat(query);
      setCommandResult(response.response);
      recordMissionEvent({
        category: "chat",
        status: "success",
        title: "Mission command executed",
        description: response.response,
        source: "dashboard-command",
      });
    } catch (commandError) {
      const message = normalizeError(commandError);
      setError(message);
      recordMissionEvent({
        category: "chat",
        status: "error",
        title: "Mission command failed",
        description: message,
        source: "dashboard-command",
      });
    } finally {
      setActionBusy(false);
    }
  }

  const quickActions = useMemo(
    () => [
      {
        label: "Talk",
        icon: Mic,
        onClick: () => (isAssistantNativeAvailable() ? void summonAssistant("voice") : navigate("/voice")),
      },
      {
        label: "Type",
        icon: MessageSquare,
        onClick: () => navigate("/chat"),
      },
      {
        label: "Act",
        icon: Sparkles,
        onClick: () => handleAssistantCommand("Help me take the next high-value action right now."),
      },
      {
        label: "Browser",
        icon: Globe,
        onClick: () => navigate("/browser"),
      },
      {
        label: "Desktop",
        icon: Monitor,
        onClick: () => navigate("/desktop"),
      },
      {
        label: "Memory",
        icon: Workflow,
        onClick: () => navigate("/memory"),
      },
    ],
    [navigate],
  );

  return (
    <div className="px-4 pt-12 pb-4 space-y-4">
      <div>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-[#00d4ff] to-[#0088ff] flex items-center justify-center">
              <Zap className="w-4 h-4 text-[#0a0a0f]" />
            </div>
            <div>
              <p className="text-[10px] text-[#4a4a5e] uppercase tracking-widest">J.A.R.V.I.S.</p>
              <h2 className="text-white text-base" style={{ fontWeight: 600 }}>{greeting}</h2>
            </div>
          </div>
          <div className="w-8 h-8 rounded-full bg-gradient-to-br from-[#8b5cf6] to-[#0088ff] flex items-center justify-center">
            <span className="text-[10px] text-white" style={{ fontWeight: 600 }}>AK</span>
          </div>
        </div>
        <div className="flex items-center gap-2 mt-3">
          <StatusChip label={health?.status === "healthy" ? "Systems Nominal" : "Degraded"} status={health?.status === "healthy" ? "active" : "warning"} pulse />
          <StatusChip label={desktopTrust?.trusted ? "Desktop Trusted" : "Desktop Locked"} status={desktopTrust?.trusted ? "success" : "warning"} />
          {assistant && (
            <StatusChip
              label={assistantLaunchBlockers.length === 0 ? "Assistant Ready" : `${assistantLaunchBlockers.length} Assistant Gates`}
              status={assistantLaunchBlockers.length === 0 ? "success" : "warning"}
            />
          )}
        </div>
      </div>

      <CommandBar
        placeholder="Issue a mission command..."
        onSubmit={(query) => {
          void handleAssistantCommand(query);
        }}
      />

      {error && (
        <GlassPanel className="p-4">
          <div className="flex items-center gap-2 text-[#ffb800]">
            <BellRing className="w-4 h-4" />
            <span className="text-xs">{error}</span>
          </div>
        </GlassPanel>
      )}

      {assistantRuntimeAlert && (
        <GlassPanel className="p-4">
          <div
            className={`text-[11px] ${
              assistantRuntimeAlert.tone === "error"
                ? "text-[#ffb3c1]"
                : assistantRuntimeAlert.tone === "warning"
                  ? "text-[#ffcf70]"
                  : "text-[#8de7ff]"
            }`}
            style={{ fontWeight: 600 }}
          >
            {assistantRuntimeAlert.title}
          </div>
          <div className="text-[11px] text-[#a0a0b8] mt-1 leading-relaxed">{assistantRuntimeAlert.description}</div>
        </GlassPanel>
      )}

      {commandResult && (
        <GlassPanel className="p-4">
          <div className="flex items-center gap-2 mb-2">
            <MessageSquare className="w-3.5 h-3.5 text-[#00d4ff]" />
            <span className="text-xs text-white" style={{ fontWeight: 500 }}>Latest Jarvis Response</span>
          </div>
          <p className="text-[12px] text-[#cdd7e8] leading-relaxed">{commandResult}</p>
        </GlassPanel>
      )}

      <div className="grid grid-cols-2 gap-3">
        {metrics.map((metric) => (
          <MetricCard key={metric.label} {...metric} />
        ))}
      </div>

      <div className="grid grid-cols-2 gap-3">
        <GlassPanel className="p-4">
          <div className="flex items-center gap-2 mb-2">
            <Monitor className="w-3.5 h-3.5 text-[#00d4ff]" />
            <span className="text-xs text-white" style={{ fontWeight: 500 }}>Desktop Heads-Up</span>
          </div>
          <div className="text-[12px] text-[#e2e2ea]">
            {desktopTrust?.trusted ? (desktopTrust.device_name || "Trusted desktop session active") : "No trusted desktop session"}
          </div>
          <div className="text-[11px] text-[#6b6b80] mt-1">
            {desktopTrust?.trusted
              ? "Desktop access is available. Open the Desktop page when you want a live snapshot or remote control."
              : "Open Desktop when you want Jarvis to capture or inspect your main machine."}
          </div>
        </GlassPanel>
        <GlassPanel className="p-4">
          <div className="flex items-center gap-2 mb-2">
            <Shield className="w-3.5 h-3.5 text-[#00e676]" />
            <span className="text-xs text-white" style={{ fontWeight: 500 }}>Companion State</span>
          </div>
          <div className="text-[12px] text-[#e2e2ea]">{assistant ? `Assistant ${assistant.state}` : desktopTrust?.trusted ? "Trusted desktop link active" : "Remote control locked"}</div>
          <div className="text-[11px] text-[#6b6b80] mt-1">
            {assistant
              ? assistantLaunchBlockers.length === 0
                ? assistant.launchReadiness?.summary || "Voice, notification, and launch surfaces are ready on this phone."
                : `Needs attention: ${assistantLaunchBlockers.join(", ")}.`
              : desktopTrust?.trusted
                ? `${desktopTrust.seconds_remaining}s remaining on the current trust window.`
                : `${reminders.length} reminders and ${browserRuns.length} recent automations waiting.`}
          </div>
          {assistant && (
            <div className="mt-3 rounded-2xl border border-[rgba(255,255,255,0.04)] bg-[rgba(255,255,255,0.02)] px-3 py-3">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <div className="text-[11px] text-[#e2e2ea]">Entry surface</div>
                  <div className="text-[10px] text-[#6b6b80] mt-0.5">{assistant.launchReadiness?.entrySurfaceLabel || "Setup required"}</div>
                </div>
                <button
                  onClick={() => navigate("/voice")}
                  className="px-3 py-1.5 rounded-xl bg-[rgba(0,212,255,0.1)] text-[#00d4ff] text-[10px] border border-[rgba(0,212,255,0.18)]"
                >
                  Open runtime
                </button>
              </div>
              {assistantReadinessSteps.length > 0 && (
                <div className="mt-2 text-[10px] text-[#d7c798] leading-relaxed">
                  Next fix: {assistantReadinessSteps[0].title}
                </div>
              )}
            </div>
          )}
        </GlassPanel>
      </div>

      <GlassPanel className="p-4">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <Sparkles className="w-3.5 h-3.5 text-[#ffb800]" />
            <span className="text-xs text-white" style={{ fontWeight: 500 }}>Fast Actions</span>
          </div>
          <span className="text-[10px] text-[#6b6b80]">{actionBusy ? "Working..." : "Ready"}</span>
        </div>
        <div className="grid grid-cols-3 gap-2">
          {quickActions.map((action) => (
            <button
              key={action.label}
              onClick={action.onClick}
              className="flex flex-col items-start gap-2 rounded-2xl border border-[rgba(255,255,255,0.05)] bg-[rgba(255,255,255,0.02)] px-3 py-3 text-left"
            >
              <action.icon className="w-4 h-4 text-[#00d4ff]" />
              <span className="text-[11px] text-[#d7d7e0]">{action.label}</span>
            </button>
          ))}
        </div>
      </GlassPanel>

      <GlassPanel className="p-0 overflow-hidden">
        <div className="flex items-center justify-between px-4 py-3 border-b border-[rgba(255,255,255,0.06)]">
          <div className="flex items-center gap-2">
            <Activity className="w-3.5 h-3.5 text-[#00d4ff]" />
            <span className="text-xs text-white" style={{ fontWeight: 500 }}>Mission Feed</span>
          </div>
          <button onClick={() => navigate("/activity")} className="text-[10px] text-[#6b6b80] flex items-center gap-0.5">
            Open <ArrowUpRight className="w-2.5 h-2.5" />
          </button>
        </div>
        <div className="p-1">
          {loading && <div className="px-4 py-5 text-xs text-[#6b6b80]">Loading live activity...</div>}
          {!loading && recentActivity.length === 0 && <div className="px-4 py-5 text-xs text-[#6b6b80]">No recent backend activity.</div>}
          {recentActivity.map((activity, index) => (
            <ActivityItem key={index} {...activity} />
          ))}
        </div>
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 mb-3">
          <Target className="w-3.5 h-3.5 text-[#ffb800]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>Priority Goals</span>
        </div>
        <div className="space-y-3">
          {topGoals.length === 0 && <div className="text-[11px] text-[#6b6b80]">No active goals found in the backend.</div>}
          {topGoals.map((goal) => (
            <div key={goal.id}>
              <div className="flex items-center justify-between mb-1">
                <span className="text-[11px] text-[#a0a0b8]">{goal.title}</span>
                <span className="text-[10px] text-[#6b6b80]">{goal.progress || 0}%</span>
              </div>
              <div className="h-1.5 bg-[rgba(255,255,255,0.04)] rounded-full overflow-hidden">
                <div className="h-full rounded-full" style={{ width: `${goal.progress || 0}%`, backgroundColor: "#00d4ff" }} />
              </div>
            </div>
          ))}
        </div>
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 mb-3">
          <Cpu className="w-3.5 h-3.5 text-[#6b6b80]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>System Health</span>
        </div>
        <div className="space-y-2.5">
          {[
            { label: "Core Engine", status: health?.status || "unknown", ok: health?.status === "healthy" },
            { label: "Agent Runtime", status: `${onlineServices} online`, ok: onlineServices > 0 },
            { label: "Relationship", status: soul?.relationship_level || "n/a", ok: Boolean(soul) },
            { label: "Desktop Companion", status: desktopTrust?.trusted ? "Trusted" : "Locked", ok: Boolean(desktopTrust?.trusted) },
          ].map((service) => (
            <div key={service.label} className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <div className={`w-1.5 h-1.5 rounded-full ${service.ok ? "bg-[#00e676]" : "bg-[#ff3b5c]"}`} />
                <span className="text-[11px] text-[#a0a0b8]">{service.label}</span>
              </div>
              <span className="text-[10px] text-[#6b6b80]">{service.status}</span>
            </div>
          ))}
        </div>
        {(soulUnavailable || workflowUnavailable) && (
          <div className="mt-3 pt-3 border-t border-[rgba(255,255,255,0.04)] text-[10px] text-[#6b6b80]">
            {soulUnavailable ? "Soul service unavailable. " : ""}
            {workflowUnavailable ? "Workflow service unavailable." : ""}
          </div>
        )}
      </GlassPanel>
    </div>
  );
}
