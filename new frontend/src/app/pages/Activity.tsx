import React, { useState, useEffect, useRef } from "react";
import {
  Terminal,
  Zap,
  Send,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  Info,
  ChevronRight,
  Brain,
  Target,
  Bell,
  Clock,
  BookOpen,
  MessageSquare,
} from "lucide-react";
import { motion, AnimatePresence } from "motion/react";
import { GlassCard } from "../components/GlassCard";
import * as api from "@/lib/api";

interface LogEntry {
  id: string;
  type: "info" | "success" | "warning" | "error";
  text: string;
  time: string;
  category: string;
}

const categories = ["all", "system", "ai", "data", "user"];

const typeConfig = {
  info: { icon: Info, color: "text-blue-400" },
  success: { icon: CheckCircle2, color: "text-emerald-400" },
  warning: { icon: AlertTriangle, color: "text-amber-400" },
  error: { icon: XCircle, color: "text-red-400" },
};

export function Activity() {
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [filter, setFilter] = useState("all");
  const [command, setCommand] = useState("");
  const [commandHistory, setCommandHistory] = useState<string[]>([]);
  const [historyIndex, setHistoryIndex] = useState(-1);
  const logEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const [soulState, setSoulState] = useState<any>(null);
  const [learnings, setLearnings] = useState<any[]>([]);
  const [goals, setGoals] = useState<any[]>([]);
  const [reminders, setReminders] = useState<any[]>([]);
  const [sessions, setSessions] = useState<any[]>([]);
  const [usage, setUsage] = useState<any>(null);

  const now = () => {
    const d = new Date();
    return `${d.getHours().toString().padStart(2, "0")}:${d.getMinutes().toString().padStart(2, "0")}:${d.getSeconds().toString().padStart(2, "0")}`;
  };

  const addLog = (type: LogEntry["type"], text: string, category: string) => {
    setLogs((prev) => [...prev.slice(-80), { id: `log-${Date.now()}-${Math.random()}`, type, text, time: now(), category }]);
  };

  useEffect(() => {
    addLog("info", "Activity dashboard loaded", "system");

    api.soul.state().then((d) => {
      setSoulState(d);
      addLog("success", `Soul state: ${d?.mood || "unknown"} (intensity ${d?.intensity ?? 0}%)`, "ai");
    }).catch(() => addLog("warning", "Could not fetch soul state", "ai"));

    api.soul.learnings().then((d) => {
      const entries = d?.entries || d?.learnings || [];
      setLearnings(Array.isArray(entries) ? entries : []);
      addLog("info", `Loaded ${(Array.isArray(entries) ? entries : []).length} learnings from memory`, "data");
    }).catch(() => {});

    api.goals.list().then((d) => {
      const arr = d?.goals || [];
      setGoals(arr);
      addLog("success", `${arr.length} active goal(s) loaded`, "data");
    }).catch(() => {});

    api.reminders.list().then((d) => {
      const arr = Array.isArray(d) ? d : (d?.reminders || []);
      setReminders(arr);
      if (arr.length > 0) addLog("info", `${arr.length} pending reminder(s)`, "user");
    }).catch(() => {});

    api.chatSessions.list().then((d) => {
      const arr = Array.isArray(d) ? d : d?.sessions || [];
      setSessions(arr.slice(0, 10));
      addLog("info", `${arr.length} chat session(s) on record`, "data");
    }).catch(() => {});

    api.stats.usage().then((d) => {
      setUsage(d);
      addLog("success", `Usage: ${(d?.all_time?.tokens ?? 0).toLocaleString()} lifetime tokens, $${(d?.all_time?.cost ?? 0).toFixed(2)} cost`, "system");
    }).catch(() => {});
  }, []);

  useEffect(() => {
    if (logEndRef.current) logEndRef.current.scrollIntoView({ behavior: "smooth" });
  }, [logs]);

  const handleCommand = (e: React.FormEvent) => {
    e.preventDefault();
    if (!command.trim()) return;
    addLog("info", `> ${command}`, "system");

    const cmd = command.toLowerCase().trim();
    if (cmd === "clear") { setLogs([]); setCommand(""); return; }
    if (cmd === "help") { addLog("info", "Available: status, clear, help, goals, reminders, soul, usage, sessions", "system"); }
    else if (cmd === "status") { addLog("success", "All systems operational — dashboard live", "system"); }
    else if (cmd === "goals") { goals.forEach((g) => addLog("info", `[${g.progress ?? 0}%] ${g.title || g.name}`, "data")); }
    else if (cmd === "reminders") { reminders.forEach((r) => addLog("info", `📌 ${r.message} — ${r.scheduled_at || r.reminder_time || ""}`, "user")); }
    else if (cmd === "soul") { addLog("info", `Mood: ${soulState?.current_mood || soulState?.mood || "unknown"} | Bond: ${Math.round((soulState?.relationship_depth ?? 0) * 100)}% | Interactions: ${soulState?.total_interactions ?? 0}`, "ai"); }
    else if (cmd === "usage") { addLog("info", `Session: ${(usage?.session?.tokens ?? 0).toLocaleString()} tokens ($${(usage?.session?.cost ?? 0).toFixed(2)}) | All-time: ${(usage?.all_time?.tokens ?? 0).toLocaleString()} tokens ($${(usage?.all_time?.cost ?? 0).toFixed(2)})`, "system"); }
    else if (cmd === "sessions") { sessions.slice(0, 5).forEach((s) => addLog("info", `${s.session_id} — ${s.message_count ?? 0} msgs — ${s.preview || ""}`.slice(0, 80), "data")); }
    else { addLog("warning", `Unknown command: "${command}" — type "help" for available commands`, "system"); }

    setCommandHistory((prev) => [command, ...prev].slice(0, 20));
    setHistoryIndex(-1);
    setCommand("");
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowUp") {
      e.preventDefault();
      if (historyIndex < commandHistory.length - 1) { const i = historyIndex + 1; setHistoryIndex(i); setCommand(commandHistory[i]); }
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      if (historyIndex > 0) { const i = historyIndex - 1; setHistoryIndex(i); setCommand(commandHistory[i]); } else { setHistoryIndex(-1); setCommand(""); }
    }
  };

  const filteredLogs = filter === "all" ? logs : logs.filter((l) => l.category === filter);
  const counts = { total: logs.length, errors: logs.filter((l) => l.type === "error").length, warnings: logs.filter((l) => l.type === "warning").length, success: logs.filter((l) => l.type === "success").length };

  return (
    <div className="jarvis-page h-full overflow-y-auto space-y-5">
      <div className="jarvis-page-header">
        <div>
          <p className="jarvis-page-kicker">Live Feed</p>
          <h1 className="jarvis-page-title">Activity</h1>
          <p className="jarvis-page-subtitle">A calmer view of logs, memory signals, and live system context.</p>
        </div>
        <div className="flex items-center gap-2">
          <span className="jarvis-pill accent">{counts.total} events</span>
          <span className="jarvis-pill">{filter === "all" ? "All categories" : `${filter} only`}</span>
        </div>
      </div>
      {/* Stats Row */}
      <div className="grid grid-cols-4 gap-3">
        <GlassCard hover delay={0} className="p-3">
          <div className="flex items-center gap-2 mb-1">
            <div className="w-6 h-6 rounded-lg bg-[#7C6AEF]/10 flex items-center justify-center"><Brain className="w-3 h-3 text-[#7C6AEF]" /></div>
            <span className="text-[10px] text-white/30">Soul State</span>
          </div>
          <p className="text-lg text-white">{soulState?.mood_emoji ?? "🔍"} {soulState?.current_mood ?? soulState?.mood ?? "Loading..."}</p>
          <p className="text-[10px] text-white/20">Bond: {Math.round((soulState?.relationship_depth ?? 0) * 100)}% · {soulState?.total_interactions ?? 0} interactions</p>
        </GlassCard>
        <GlassCard hover delay={0.06} className="p-3">
          <div className="flex items-center gap-2 mb-1">
            <div className="w-6 h-6 rounded-lg bg-[#4ECDC4]/10 flex items-center justify-center"><Target className="w-3 h-3 text-[#4ECDC4]" /></div>
            <span className="text-[10px] text-white/30">Goals</span>
          </div>
          <p className="text-lg text-white">{goals.length}</p>
          <p className="text-[10px] text-white/20">active goal{goals.length !== 1 ? "s" : ""}</p>
        </GlassCard>
        <GlassCard hover delay={0.12} className="p-3">
          <div className="flex items-center gap-2 mb-1">
            <div className="w-6 h-6 rounded-lg bg-[#00D4FF]/10 flex items-center justify-center"><Bell className="w-3 h-3 text-[#00D4FF]" /></div>
            <span className="text-[10px] text-white/30">Reminders</span>
          </div>
          <p className="text-lg text-white">{reminders.length}</p>
          <p className="text-[10px] text-white/20">pending</p>
        </GlassCard>
        <GlassCard hover delay={0.18} className="p-3">
          <div className="flex items-center gap-2 mb-1">
            <div className="w-6 h-6 rounded-lg bg-[#F59E0B]/10 flex items-center justify-center"><Zap className="w-3 h-3 text-[#F59E0B]" /></div>
            <span className="text-[10px] text-white/30">Token Usage</span>
          </div>
          <p className="text-lg text-white font-mono">{(usage?.session?.tokens ?? 0).toLocaleString()}</p>
          <p className="text-[10px] text-white/20">this session · ${(usage?.session?.cost ?? 0).toFixed(3)}</p>
        </GlassCard>
      </div>

      {/* Main 3-Column Grid */}
      <div className="grid grid-cols-[260px_1fr_280px] gap-4">
        {/* Left Column — Reminders + Learnings */}
        <div className="space-y-4">
          <GlassCard delay={0.2} className="p-3">
            <div className="flex items-center gap-2 mb-3">
              <Bell className="w-3.5 h-3.5 text-[#00D4FF]" />
              <span className="text-xs text-white/60">Reminders</span>
              <span className="ml-auto text-[10px] text-white/15 font-mono">{reminders.length}</span>
            </div>
            <div className="space-y-1.5 max-h-40 overflow-y-auto">
              {reminders.length === 0 && <p className="text-[11px] text-white/15 text-center py-3">No reminders</p>}
              {reminders.map((r: any, i: number) => (
                <div key={r.id || i} className="flex items-start gap-2 p-2 rounded-lg bg-white/[0.015] border border-white/[0.04]">
                  <Clock className="w-3 h-3 text-[#00D4FF]/40 mt-0.5 flex-shrink-0" />
                  <div className="min-w-0">
                    <p className="text-[11px] text-white/50">{r.message}</p>
                    <p className="text-[9px] text-white/15">{r.scheduled_at || r.reminder_time || r.when || ""}</p>
                  </div>
                </div>
              ))}
            </div>
          </GlassCard>
          <GlassCard delay={0.26} className="p-3">
            <div className="flex items-center gap-2 mb-3">
              <BookOpen className="w-3.5 h-3.5 text-[#4ECDC4]" />
              <span className="text-xs text-white/60">Learnings</span>
              <span className="ml-auto text-[10px] text-white/15 font-mono">{learnings.length}</span>
            </div>
            <div className="space-y-1.5 max-h-48 overflow-y-auto">
              {learnings.length === 0 && <p className="text-[11px] text-white/15 text-center py-3">No learnings yet</p>}
              {learnings.slice(0, 10).map((item: any, i: number) => (
                <div key={item.id || i} className="p-2 rounded-lg bg-white/[0.015] border border-white/[0.04]">
                  <p className="text-[11px] text-white/40 leading-relaxed">{item.text || item.content || item.fact}</p>
                </div>
              ))}
            </div>
          </GlassCard>
        </div>

        {/* Center — System Log */}
        <GlassCard delay={0.2} className="flex flex-col overflow-hidden min-h-0">
          <div className="flex flex-shrink-0 items-center justify-between border-b p-3.5" style={{ borderColor: "var(--app-border)" }}>
            <div className="flex items-center gap-2.5">
              <div className="w-7 h-7 rounded-lg bg-[#00D4FF]/10 flex items-center justify-center"><Terminal className="w-3.5 h-3.5 text-[#00D4FF]" /></div>
              <div>
                <h2 className="text-xs tracking-wide text-[color:var(--app-text)]">System Log</h2>
                <p className="jarvis-mono text-[10px] text-[color:var(--app-text-faint)]">{counts.total} entries</p>
              </div>
            </div>
            <div className="flex items-center gap-2.5 text-[10px]">
              <span className="flex items-center gap-1 text-red-400"><span className="w-1.5 h-1.5 rounded-full bg-red-400" />{counts.errors}</span>
              <span className="flex items-center gap-1 text-amber-400"><span className="w-1.5 h-1.5 rounded-full bg-amber-400" />{counts.warnings}</span>
              <span className="flex items-center gap-1 text-emerald-400"><span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />{counts.success}</span>
            </div>
          </div>
          <div className="flex flex-shrink-0 gap-1 border-b px-3.5 py-2" style={{ borderColor: "var(--app-border)" }}>
            {categories.map((cat) => (
              <button
                key={cat}
                onClick={() => setFilter(cat)}
                className={`rounded-full border px-2.5 py-1 text-[10px] capitalize transition-all ${
                  filter === cat ? "text-[color:var(--app-accent)]" : "text-[color:var(--app-text-faint)]"
                }`}
                style={{
                  borderColor: filter === cat ? "color-mix(in srgb, var(--app-accent) 24%, var(--app-border))" : "transparent",
                  background: filter === cat ? "color-mix(in srgb, var(--app-accent) 10%, var(--app-surface-strong))" : "transparent",
                }}
              >
                {cat}
              </button>
            ))}
          </div>
          <div className="flex-1 overflow-y-auto px-3.5 py-1.5 min-h-0 font-mono text-xs space-y-px">
            <AnimatePresence initial={false}>
              {filteredLogs.map((log) => {
                const config = typeConfig[log.type];
                const Icon = config.icon;
                return (
                  <motion.div key={log.id} initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }} transition={{ duration: 0.2 }} className="flex items-start gap-2.5 py-1 px-2 rounded-md hover:bg-white/[0.015] transition-colors group">
                    <span className="text-white/15 w-[55px] flex-shrink-0 pt-px text-[10px]">{log.time}</span>
                    <Icon className={`w-3 h-3 flex-shrink-0 mt-0.5 ${config.color}`} />
                    <span className={`flex-1 text-[11px] ${config.color} opacity-70 group-hover:opacity-100 transition-opacity`}>{log.text}</span>
                    <span className="text-white/8 text-[9px] uppercase tracking-wider flex-shrink-0 pt-px opacity-0 group-hover:opacity-100 transition-opacity">{log.category}</span>
                  </motion.div>
                );
              })}
            </AnimatePresence>
            <div ref={logEndRef} />
          </div>
          <form onSubmit={handleCommand} className="border-t border-white/[0.04] flex-shrink-0">
            <div className="flex items-center px-3.5 py-2.5 gap-2.5">
              <ChevronRight className="w-3.5 h-3.5 text-[#00D4FF]/60 flex-shrink-0" />
              <input ref={inputRef} type="text" value={command} onChange={(e) => setCommand(e.target.value)} onKeyDown={handleKeyDown} placeholder='Type a command... try "help"' className="flex-1 bg-transparent text-[11px] text-white font-mono placeholder-white/15 focus:outline-none" />
              <button type="submit" className="p-1 rounded-md text-white/20 hover:text-[#00D4FF] hover:bg-[#00D4FF]/8 transition-all"><Send className="w-3 h-3" /></button>
            </div>
          </form>
        </GlassCard>

        {/* Right Column — Goals + Recent Sessions */}
        <div className="space-y-4">
          <GlassCard delay={0.24} className="p-3">
            <div className="flex items-center gap-2 mb-3">
              <Target className="w-3.5 h-3.5 text-[#4ECDC4]" />
              <span className="text-xs text-white/60">Active Goals</span>
              <span className="ml-auto text-[10px] text-white/15 font-mono">{goals.length}</span>
            </div>
            <div className="space-y-2 max-h-48 overflow-y-auto">
              {goals.length === 0 && <p className="text-[11px] text-white/15 text-center py-3">No goals set</p>}
              {goals.map((g: any, i: number) => (
                <div key={g.id || i} className="p-2.5 rounded-lg bg-white/[0.015] border border-white/[0.04]">
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-[11px] text-white/55">{g.title || g.name}</span>
                    <span className="text-[10px] text-[#4ECDC4] font-mono">{g.progress ?? 0}%</span>
                  </div>
                  <div className="h-1.5 bg-white/[0.04] rounded-full overflow-hidden">
                    <motion.div className="h-full rounded-full bg-gradient-to-r from-[#4ECDC4] to-[#00D4FF]" initial={{ width: 0 }} animate={{ width: `${g.progress ?? 0}%` }} transition={{ duration: 0.8, ease: "easeOut" }} />
                  </div>
                  {g.deadline && <p className="text-[9px] text-white/15 mt-1">{g.deadline}</p>}
                </div>
              ))}
            </div>
          </GlassCard>
          <GlassCard delay={0.3} className="p-3">
            <div className="flex items-center gap-2 mb-3">
              <MessageSquare className="w-3.5 h-3.5 text-[#7C6AEF]" />
              <span className="text-xs text-white/60">Recent Sessions</span>
              <span className="ml-auto text-[10px] text-white/15 font-mono">{sessions.length}</span>
            </div>
            <div className="space-y-1.5 max-h-48 overflow-y-auto">
              {sessions.length === 0 && <p className="text-[11px] text-white/15 text-center py-3">No sessions</p>}
              {sessions.slice(0, 8).map((s: any, i: number) => (
                <div key={s.session_id || i} className="p-2 rounded-lg bg-white/[0.015] border border-white/[0.04]">
                  <p className="text-[11px] text-white/40 truncate">{s.preview || s.last_message || s.session_id}</p>
                  <div className="flex items-center gap-2 mt-0.5">
                    <span className="text-[9px] text-white/15 font-mono">{s.message_count ?? 0} msgs</span>
                    {s.updated_at && <span className="text-[9px] text-white/10">{new Date(s.updated_at * 1000).toLocaleDateString()}</span>}
                  </div>
                </div>
              ))}
            </div>
          </GlassCard>
        </div>
      </div>
    </div>
  );
}
