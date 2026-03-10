import { useEffect, useMemo, useState } from "react";
import {
  Globe,
  Workflow,
  Brain,
  MessageSquare,
  Search,
  AlarmClock,
  Monitor,
  Mic,
  RefreshCcw,
} from "lucide-react";
import { GlassPanel } from "../components/jarvis/GlassPanel";
import { StatusChip } from "../components/jarvis/StatusChip";
import { formatRelativeTime, isUnavailableError, jarvisApi, normalizeError, type DesktopTrustStatusResponse } from "../lib/jarvis";
import { getMissionFeed, subscribeMissionFeed, type MissionEvent } from "../lib/missionFeed";

type ActivityRow = {
  key: string;
  icon: typeof Globe;
  title: string;
  desc: string;
  time: string;
  color: string;
  bg: string;
  lane: "backend" | "device";
};

function missionEventToRow(event: MissionEvent): ActivityRow {
  const icon =
    event.category === "desktop"
      ? Monitor
      : event.category === "voice"
        ? Mic
        : event.category === "workflow"
          ? Workflow
          : event.category === "reminder"
            ? AlarmClock
            : event.category === "browser"
              ? Globe
              : MessageSquare;

  const tint =
    event.status === "error"
      ? { color: "text-[#ff3b5c]", bg: "bg-[rgba(255,59,92,0.1)]" }
      : event.status === "warning"
        ? { color: "text-[#ffb800]", bg: "bg-[rgba(255,184,0,0.1)]" }
        : event.status === "success"
          ? { color: "text-[#00e676]", bg: "bg-[rgba(0,230,118,0.1)]" }
          : { color: "text-[#00d4ff]", bg: "bg-[rgba(0,212,255,0.1)]" };

  return {
    key: event.id,
    icon,
    title: event.title,
    desc: event.description,
    time: formatRelativeTime(event.timestamp),
    color: tint.color,
    bg: tint.bg,
    lane: "device",
  };
}

export function ActivityFeed() {
  const [search, setSearch] = useState("");
  const [backendItems, setBackendItems] = useState<ActivityRow[]>([]);
  const [missionItems, setMissionItems] = useState<ActivityRow[]>(getMissionFeed().map(missionEventToRow));
  const [trust, setTrust] = useState<DesktopTrustStatusResponse | null>(null);
  const [error, setError] = useState("");

  async function load() {
    try {
      setError("");
      const [browserRuns, reminders, workflows, sessions, soul, trustResponse] = await Promise.allSettled([
        jarvisApi.browserRuns(10),
        jarvisApi.reminders(),
        jarvisApi.workflows(),
        jarvisApi.chatSessions(),
        jarvisApi.soulState(),
        jarvisApi.desktopTrustStatus().catch(() => ({
          active: false,
          trusted: false,
          session_id: "",
          trusted_until: null,
          seconds_remaining: 0,
          device_name: "",
        })),
      ]);

      const nextItems: ActivityRow[] = [
        ...(browserRuns.status === "fulfilled" ? browserRuns.value.runs.map((run) => ({
          key: `browser-${run.run_id}`,
          icon: Globe,
          title: run.goal,
          desc: run.error_message || `${run.steps_executed || 0} steps / ${run.status}`,
          time: formatRelativeTime(run.finished_at || run.created_at),
          color: run.status === "failed" ? "text-[#ff3b5c]" : "text-[#0088ff]",
          bg: run.status === "failed" ? "bg-[rgba(255,59,92,0.1)]" : "bg-[rgba(0,136,255,0.1)]",
          lane: "backend" as const,
        })) : []),
        ...(reminders.status === "fulfilled" ? reminders.value.map((reminder, index) => ({
          key: `reminder-${reminder.id || index}`,
          icon: AlarmClock,
          title: reminder.message || reminder.title || "Reminder",
          desc: reminder.scheduled_at || reminder.when || reminder.due_at || "Pending reminder",
          time: formatRelativeTime(reminder.scheduled_at || reminder.when || reminder.due_at || undefined),
          color: "text-[#ffb800]",
          bg: "bg-[rgba(255,184,0,0.1)]",
          lane: "backend" as const,
        })) : []),
        ...(workflows.status === "fulfilled" ? workflows.value.workflows.slice(0, 4).map((workflow) => ({
          key: `workflow-${workflow.id}`,
          icon: Workflow,
          title: workflow.name,
          desc: `${workflow.steps?.length || 0} steps / ${workflow.enabled ? "enabled" : "disabled"}`,
          time: formatRelativeTime(workflow.updated_at || workflow.last_executed || undefined),
          color: workflow.enabled ? "text-[#8b5cf6]" : "text-[#6b6b80]",
          bg: workflow.enabled ? "bg-[rgba(139,92,246,0.1)]" : "bg-[rgba(255,255,255,0.04)]",
          lane: "backend" as const,
        })) : []),
        ...(sessions.status === "fulfilled" ? sessions.value.slice(0, 4).map((session) => ({
          key: `session-${session.session_id}`,
          icon: MessageSquare,
          title: session.preview || "Recent conversation",
          desc: `${session.device_name || "Unknown device"} / ${session.message_count || 0} messages`,
          time: formatRelativeTime(session.modified || session.created_at),
          color: "text-[#00d4ff]",
          bg: "bg-[rgba(0,212,255,0.1)]",
          lane: "backend" as const,
        })) : []),
        ...(soul.status === "fulfilled" ? [{
          key: "soul-state",
          icon: Brain,
          title: `Soul / ${soul.value.current_mood}`,
          desc: `${soul.value.messages_today} messages today / ${soul.value.relationship_level}`,
          time: "live",
          color: "text-[#00e676]",
          bg: "bg-[rgba(0,230,118,0.1)]",
          lane: "backend" as const,
        }] : []),
      ];

      setBackendItems(nextItems);
      if (trustResponse.status === "fulfilled") {
        setTrust(trustResponse.value);
      }
      const unavailable = [browserRuns, reminders, workflows, sessions, soul].filter(
        (result) => result.status === "rejected" && !isUnavailableError(result.reason),
      );
      if (unavailable.length) {
        setError(normalizeError((unavailable[0] as PromiseRejectedResult).reason));
      }
    } catch (loadError) {
      setError(normalizeError(loadError));
    }
  }

  useEffect(() => {
    void load();
    const interval = window.setInterval(load, 15000);
    return () => window.clearInterval(interval);
  }, []);

  useEffect(() => subscribeMissionFeed((events) => setMissionItems(events.map(missionEventToRow))), []);

  const filtered = useMemo(() => {
    const allItems = [...missionItems, ...backendItems];
    return allItems.filter((item) => {
      const haystack = `${item.title} ${item.desc}`.toLowerCase();
      return !search || haystack.includes(search.toLowerCase());
    });
  }, [backendItems, missionItems, search]);

  return (
    <div className="px-4 pt-12 pb-4 space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-white">Mission Feed</h2>
          <p className="text-[11px] text-[#6b6b80] mt-1">Unified activity across device runtime and backend automations.</p>
        </div>
        <StatusChip
          label={trust?.trusted ? "Desktop trusted" : "Live"}
          status={trust?.trusted ? "success" : "active"}
          pulse
        />
      </div>

      {error && <div className="text-[11px] text-[#ffb800]">{error}</div>}

      <div className="grid grid-cols-2 gap-3">
        <GlassPanel className="p-4">
          <div className="text-[10px] uppercase tracking-[0.2em] text-[#4a4a5e] mb-1">Device events</div>
          <div className="text-lg text-white">{missionItems.length}</div>
          <div className="text-[11px] text-[#6b6b80] mt-1">Voice, desktop, and phone-originated actions</div>
        </GlassPanel>
        <GlassPanel className="p-4">
          <div className="text-[10px] uppercase tracking-[0.2em] text-[#4a4a5e] mb-1">Backend runs</div>
          <div className="text-lg text-white">{backendItems.length}</div>
          <div className="text-[11px] text-[#6b6b80] mt-1">Browser, workflows, reminders, and session metadata</div>
        </GlassPanel>
      </div>

      <div className="flex items-center gap-2 bg-[#12121a] border border-[rgba(255,255,255,0.06)] rounded-xl px-3 py-2.5">
        <Search className="w-4 h-4 text-[#6b6b80]" />
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search feed..."
          className="bg-transparent text-sm text-[#e2e2ea] placeholder-[#4a4a5e] outline-none flex-1"
        />
        <button onClick={() => void load()} className="text-[#6b6b80]">
          <RefreshCcw className="w-4 h-4" />
        </button>
      </div>

      <GlassPanel className="p-0 overflow-hidden divide-y divide-[rgba(255,255,255,0.04)]">
        {filtered.map((item) => (
          <div key={item.key} className="flex items-center gap-3 px-4 py-3 active:bg-[rgba(255,255,255,0.03)]">
            <div className={`p-2 rounded-lg ${item.bg} shrink-0`}>
              <item.icon className={`w-4 h-4 ${item.color}`} />
            </div>
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2">
                <div className="text-[13px] text-[#e2e2ea] truncate">{item.title}</div>
                <span className="text-[9px] uppercase tracking-[0.2em] text-[#4a4a5e]">{item.lane}</span>
              </div>
              <div className="text-[11px] text-[#6b6b80] mt-0.5 truncate">{item.desc}</div>
            </div>
            <span className="text-[10px] text-[#4a4a5e] shrink-0">{item.time}</span>
          </div>
        ))}
        {filtered.length === 0 && <div className="px-4 py-10 text-center text-[13px] text-[#4a4a5e]">No results</div>}
      </GlassPanel>
    </div>
  );
}
