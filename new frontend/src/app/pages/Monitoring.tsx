import React, { useState, useEffect } from "react";
import { motion, AnimatePresence } from "motion/react";
import {
  Brain,
  Heart,
  Sparkles,
  Zap,
  BookOpen,
  Wrench,
  Play,
  Plus,
  Search,
  DollarSign,
  MessageSquare,
  Terminal,
  Bell,
  Target,
  Shield,
  Trash2,
  Calendar,
  Clock,
  X,
  Check,
} from "lucide-react";
import { GlassCard } from "../components/GlassCard";
import { MiniChart } from "../components/MiniChart";
import * as api from "@/lib/api";

/* ═══════════════════════════════════════════
   Types
   ═══════════════════════════════════════════ */

interface Reminder {
  id: string;
  message: string;
  when: string;
  createdAt: string;
}

interface Milestone {
  id: string;
  label: string;
  completed: boolean;
}

interface Goal {
  id: string;
  title: string;
  description: string;
  deadline: string;
  progress: number;
  milestones: Milestone[];
}

/* ═══════════════════════════════════════════
   Sub-components
   ═══════════════════════════════════════════ */

function StaticBar({ value, color, label, delay = 0 }: { value: number; color: string; label: string; delay?: number }) {
  return (
    <div>
      <div className="flex items-center justify-between mb-1.5">
        <span className="text-[11px] text-[color:var(--app-text-soft)]">{label}</span>
        <span className="jarvis-mono text-[11px] text-[color:var(--app-text-faint)]">{value}%</span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-[color:var(--app-surface-quiet)]">
        <motion.div className="h-full rounded-full" style={{ backgroundColor: color }} initial={{ width: 0 }} animate={{ width: `${value}%` }} transition={{ duration: 0.8, delay, ease: "easeOut" }} />
      </div>
    </div>
  );
}

function UsageBar({ label, used, limit, color, delay = 0 }: { label: string; used: number; limit: number; color: string; delay?: number }) {
  const pct = Math.min((used / limit) * 100, 100);
  const isWarning = pct >= 80;
  const isDanger = pct >= 95;
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <span className="text-[11px] text-[color:var(--app-text-soft)]">{label}</span>
        <span className="text-[11px] font-mono" style={{ color: isDanger ? "#FF6B6B" : isWarning ? "#FCC419" : "var(--app-text-faint)" }}>${used.toFixed(2)} / ${limit.toFixed(2)}</span>
      </div>
      <div className="h-2.5 overflow-hidden rounded-full bg-[color:var(--app-surface-quiet)]">
        <motion.div className="h-full rounded-full" style={{ backgroundColor: isDanger ? "#FF6B6B" : isWarning ? "#FCC419" : color }} initial={{ width: 0 }} animate={{ width: `${pct}%` }} transition={{ duration: 0.8, delay, ease: "easeOut" }} />
      </div>
      <div className="flex items-center justify-between">
        <span className="text-[9px] text-[color:var(--app-text-faint)]">{pct.toFixed(1)}% used</span>
        <span className="text-[9px] text-[color:var(--app-text-faint)]">${(limit - used).toFixed(2)} remaining</span>
      </div>
    </div>
  );
}

/* ═══════════════════════════════════════════
   Main Component
   ═══════════════════════════════════════════ */

export function Monitoring() {
  /* ─── Data from APIs ─── */
  const [tokenData, setTokenData] = useState<any>(null);
  const [soulState, setSoulState] = useState<any>(null);
  const [learnings, setLearnings] = useState<any[]>([]);
  const [costControls, setCostControls] = useState<any>(null);
  const [personalityTraits, setPersonalityTraits] = useState<any[]>([]);

  /* ─── Reminders ─── */
  const [reminders, setReminders] = useState<Reminder[]>([]);
  const [showReminderForm, setShowReminderForm] = useState(false);
  const [newReminder, setNewReminder] = useState({ message: "", when: "" });

  /* ─── Goals ─── */
  const [goals, setGoals] = useState<Goal[]>([]);

  /* ─── Skills ─── */
  const [skillSearch, setSkillSearch] = useState("");
  const [allSkills, setAllSkills] = useState<any[]>([]);
  const [runningSkill, setRunningSkill] = useState<string | null>(null);

  /* ─── Fetch all data on mount ─── */
  useEffect(() => {
    api.stats.usage().then((d) => setTokenData(d)).catch(() => {});
    api.soul.state().then((d) => setSoulState(d)).catch(() => {});
    api.soul.learnings().then((d) => {
      const entries = d?.entries || d?.learnings || [];
      setLearnings(Array.isArray(entries) ? entries : []);
    }).catch(() => {});
    api.soul.introspection().then((d) => {
      const traits = d?.personality_traits || d?.traits || [];
      setPersonalityTraits(
        Array.isArray(traits)
          ? traits.map((t: any, i: number) => ({
              trait: t.name || t.trait || `Trait ${i + 1}`,
              value: Math.round((t.value ?? t.score ?? 0.5) * 100),
              color: ["#7C6AEF", "#4ECDC4", "#F59E0B", "#00D4FF", "#FF6B6B", "#0066FF"][i % 6],
            }))
          : []
      );
    }).catch(() => {});
    api.stats.costControls().then((d) => setCostControls(d)).catch(() => {});
    api.reminders.list().then((d) => {
      const arr = Array.isArray(d) ? d : (d?.reminders || []);
      setReminders(arr.map((r: any) => ({ id: r.id, message: r.message, when: r.scheduled_at || r.reminder_time || r.when || "", createdAt: r.created_at || "" })));
    }).catch(() => {});
    api.goals.list().then((d) => {
      const arr = d?.goals || [];
      setGoals(arr.map((g: any) => ({
        id: g.id,
        title: g.title || g.name,
        description: g.description || "",
        deadline: g.deadline || "",
        progress: g.progress ?? 0,
        milestones: (g.milestones || []).map((m: any) => ({ id: m.id, label: m.title || m.label, completed: m.completed ?? false })),
      })));
    }).catch(() => {});
    api.skills.list().then((d) => {
      const arr = d?.skills || [];
      setAllSkills(arr);
    }).catch(() => {});
  }, []);

  /* ─── Reminder actions ─── */
  const addReminder = async () => {
    if (!newReminder.message.trim() || !newReminder.when.trim()) return;
    try {
      await api.reminders.create(newReminder.message, newReminder.when);
      const d = await api.reminders.list();
      const arr = Array.isArray(d) ? d : (d?.reminders || []);
      setReminders(arr.map((r: any) => ({ id: r.id, message: r.message, when: r.scheduled_at || r.reminder_time || "", createdAt: r.created_at || "" })));
    } catch {}
    setNewReminder({ message: "", when: "" });
    setShowReminderForm(false);
  };

  const deleteReminder = async (id: string) => {
    try {
      await api.reminders.remove(id);
      setReminders((prev) => prev.filter((r) => r.id !== id));
    } catch {}
  };

  /* ─── Goal milestone toggle ─── */
  const toggleMilestone = async (goalId: string, milestoneId: string) => {
    try {
      await api.goals.completeMilestone(goalId, milestoneId);
      setGoals((prev) =>
        prev.map((g) => {
          if (g.id !== goalId) return g;
          const updated = g.milestones.map((m) => (m.id === milestoneId ? { ...m, completed: !m.completed } : m));
          const completed = updated.filter((m) => m.completed).length;
          return { ...g, milestones: updated, progress: Math.round((completed / updated.length) * 100) };
        })
      );
    } catch {}
  };

  /* ─── Skills ─── */
  const filteredSkills = allSkills.filter(
    (s) =>
      (s.name || "").toLowerCase().includes(skillSearch.toLowerCase()) ||
      (s.tags || []).some((t: string) => t.includes(skillSearch.toLowerCase()))
  );

  const handleRunSkill = async (name: string) => {
    setRunningSkill(name);
    try { await api.skills.run(name); } catch {}
    setTimeout(() => setRunningSkill(null), 2500);
  };

  /* ─── Cost controls save ─── */
  const [dailyLimit, setDailyLimit] = useState<number>(25);
  const [monthlyLimit, setMonthlyLimit] = useState<number>(500);
  useEffect(() => {
    if (costControls) {
      setDailyLimit(costControls.daily_limit ?? 25);
      setMonthlyLimit(costControls.monthly_limit ?? 500);
    }
  }, [costControls]);

  const saveLimits = async () => {
    try {
      await api.stats.updateCostControls({ daily_limit: dailyLimit, monthly_limit: monthlyLimit });
    } catch {}
  };

  /* ─── Derived values ─── */
  const sessionTokens = tokenData?.session?.tokens ?? 0;
  const sessionCost = tokenData?.session?.cost ?? 0;
  const sessionRequests = tokenData?.session?.requests ?? 0;
  const allTimeTokens = tokenData?.all_time?.tokens ?? 0;
  const allTimeCost = tokenData?.all_time?.cost ?? 0;
  const allTimeRequests = tokenData?.all_time?.requests ?? 0;
  const dailyCosts = tokenData?.daily_costs || [];
  const modelBreakdown = tokenData?.model_breakdown || [];

  const moodEmoji = soulState?.mood_emoji ?? "🔍";
  const moodLabel = soulState?.current_mood ?? soulState?.mood ?? "Curious";
  const intensity = Math.round((soulState?.mood_intensity ?? soulState?.intensity ?? 0.5) * (soulState?.mood_intensity <= 1 ? 100 : 1));
  const bond = Math.round((soulState?.relationship_depth ?? soulState?.bond ?? 0.5) * (soulState?.relationship_depth <= 1 ? 100 : 1));
  const relationship = soulState?.relationship_level ?? soulState?.relationship ?? "acquaintance";
  const interactions = soulState?.total_interactions ?? soulState?.interactions ?? 0;

  const todayUsage = costControls?.today_usage ?? 0;
  const monthUsage = costControls?.month_usage ?? 0;

  return (
    <div className="jarvis-page h-full overflow-y-auto space-y-5">
      <div className="jarvis-page-header">
        <div>
          <p className="jarvis-page-kicker">Systems</p>
          <h1 className="jarvis-page-title">Monitoring</h1>
          <p className="jarvis-page-subtitle">Soul state, usage, cost controls, reminders, and skills in one calmer control surface.</p>
        </div>
        <div className="flex items-center gap-2">
          <span className="jarvis-pill accent">{sessionRequests} live requests</span>
          <span className="jarvis-pill">{goals.length} active goals</span>
        </div>
      </div>
      {/* ═══ Row 1: Token Usage + Soul State ═══ */}
      <div className="grid grid-cols-2 gap-4">
        <GlassCard delay={0} className="p-4">
          <div className="flex items-center gap-2 mb-4">
            <div className="w-7 h-7 rounded-lg bg-[#F59E0B]/10 flex items-center justify-center"><DollarSign className="w-3.5 h-3.5 text-[#F59E0B]" /></div>
            <span className="text-xs text-white/70">Token Usage & Cost</span>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div className="space-y-3">
              <span className="text-[10px] text-white/25 uppercase tracking-widest">This Session</span>
              <div><p className="text-2xl text-white font-mono tracking-tight">{sessionTokens.toLocaleString()}</p><p className="text-[10px] text-white/20">tokens</p></div>
              <div className="flex items-center gap-4">
                <div><p className="text-sm text-[#4ECDC4] font-mono">${sessionCost.toFixed(2)}</p><p className="text-[9px] text-white/15">cost</p></div>
                <div><p className="text-sm text-[#7C6AEF] font-mono">{sessionRequests}</p><p className="text-[9px] text-white/15">requests</p></div>
              </div>
              {modelBreakdown.length > 0 && (
                <div className="space-y-2 pt-2 border-t border-white/[0.03]">
                  <span className="text-[9px] text-white/15 uppercase tracking-widest">By Model</span>
                  {modelBreakdown.map((m: any, i: number) => (
                    <div key={m.name || i} className="flex items-center gap-2">
                      <span className="text-[10px] text-white/25 w-16 truncate">{m.name || m.model}</span>
                      <div className="flex-1 h-1 bg-white/[0.03] rounded-full overflow-hidden">
                        <motion.div className="h-full rounded-full" style={{ backgroundColor: ["#7C6AEF", "#00D4FF", "#4ECDC4"][i % 3] }} initial={{ width: 0 }} animate={{ width: `${m.pct ?? m.percentage ?? 0}%` }} transition={{ duration: 0.8, ease: "easeOut" }} />
                      </div>
                      <span className="text-[10px] text-white/15 w-6 text-right font-mono">{m.pct ?? m.percentage ?? 0}%</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
            <div className="space-y-3 pl-4 border-l border-white/[0.04]">
              <span className="text-[10px] text-white/25 uppercase tracking-widest">All Time</span>
              <div><p className="text-2xl text-white font-mono tracking-tight">{allTimeTokens > 1_000_000 ? `${(allTimeTokens / 1_000_000).toFixed(1)}M` : allTimeTokens.toLocaleString()}</p><p className="text-[10px] text-white/20">tokens</p></div>
              <div className="flex items-center gap-4">
                <div><p className="text-sm text-[#4ECDC4] font-mono">${allTimeCost.toFixed(2)}</p><p className="text-[9px] text-white/15">cost</p></div>
                <div><p className="text-sm text-[#7C6AEF] font-mono">{allTimeRequests.toLocaleString()}</p><p className="text-[9px] text-white/15">requests</p></div>
              </div>
              {dailyCosts.length > 0 && (
                <div className="pt-2 border-t border-white/[0.03]">
                  <span className="text-[9px] text-white/15 uppercase tracking-widest">Daily Cost (7d)</span>
                  <div className="mt-1"><MiniChart data={dailyCosts} color="#4ECDC4" height={32} width={160} /></div>
                </div>
              )}
            </div>
          </div>
        </GlassCard>

        <GlassCard delay={0.06} className="p-4">
          <div className="flex items-center gap-2 mb-4">
            <div className="w-7 h-7 rounded-lg bg-[#7C6AEF]/10 flex items-center justify-center"><Heart className="w-3.5 h-3.5 text-[#7C6AEF]" /></div>
            <span className="text-xs text-white/70">Soul State</span>
          </div>
          <div className="flex items-center gap-3 mb-4">
            <div className="w-12 h-12 rounded-xl bg-[#7C6AEF]/8 border border-[#7C6AEF]/15 flex items-center justify-center"><span className="text-xl">{moodEmoji}</span></div>
            <div><p className="text-lg text-white/80">{moodLabel}</p><p className="text-[10px] text-white/20">Current mood state</p></div>
          </div>
          <div className="space-y-3 mb-4">
            <div>
              <div className="flex items-center justify-between mb-1"><span className="text-[10px] text-white/30">Intensity</span><span className="text-[10px] text-[#7C6AEF] font-mono">{intensity}%</span></div>
              <div className="h-2 bg-white/[0.04] rounded-full overflow-hidden"><motion.div className="h-full rounded-full bg-gradient-to-r from-[#7C6AEF] to-[#0066FF]" initial={{ width: 0 }} animate={{ width: `${intensity}%` }} transition={{ duration: 0.8, ease: "easeOut" }} /></div>
            </div>
            <div>
              <div className="flex items-center justify-between mb-1"><span className="text-[10px] text-white/30">Bond</span><span className="text-[10px] text-[#4ECDC4] font-mono">{bond}%</span></div>
              <div className="h-2 bg-white/[0.04] rounded-full overflow-hidden"><motion.div className="h-full rounded-full bg-gradient-to-r from-[#4ECDC4] to-[#00D4FF]" initial={{ width: 0 }} animate={{ width: `${bond}%` }} transition={{ duration: 0.8, ease: "easeOut" }} /></div>
            </div>
          </div>
          <div className="flex items-center gap-4 pt-3 border-t border-white/[0.03]">
            <div className="flex items-center gap-1.5"><Sparkles className="w-3 h-3 text-[#F59E0B]/40" /><span className="text-[10px] text-white/25">{(relationship || "").replace(/_/g, " ")}</span></div>
            <div className="flex items-center gap-1.5"><MessageSquare className="w-3 h-3 text-[#7C6AEF]/40" /><span className="text-[10px] text-white/25 font-mono">{interactions.toLocaleString()} interactions</span></div>
          </div>
        </GlassCard>
      </div>

      {/* ═══ Row 2: Personality + Learnings + Skills ═══ */}
      <div className="grid grid-cols-3 gap-4">
        <GlassCard delay={0.1} className="p-4">
          <div className="flex items-center gap-2 mb-4">
            <div className="w-7 h-7 rounded-lg bg-[#7C6AEF]/10 flex items-center justify-center"><Brain className="w-3.5 h-3.5 text-[#7C6AEF]" /></div>
            <span className="text-xs text-white/70">Personality Traits</span>
            <span className="ml-auto text-[10px] text-white/15 font-mono">{personalityTraits.length}</span>
          </div>
          <div className="space-y-3">
            {personalityTraits.length === 0 && <p className="text-[11px] text-white/15 text-center py-4">No data yet</p>}
            {personalityTraits.map((t: any, i: number) => (
              <StaticBar key={t.trait} label={t.trait} value={t.value} color={t.color} delay={0.15 + i * 0.04} />
            ))}
          </div>
        </GlassCard>

        <GlassCard delay={0.14} className="p-4 flex flex-col">
          <div className="flex items-center gap-2 mb-4 flex-shrink-0">
            <div className="w-7 h-7 rounded-lg bg-[#4ECDC4]/10 flex items-center justify-center"><BookOpen className="w-3.5 h-3.5 text-[#4ECDC4]" /></div>
            <span className="text-xs text-white/70">Recent Learnings</span>
            <span className="ml-auto text-[10px] text-white/15 font-mono">{learnings.length}</span>
          </div>
          <div className="space-y-1.5 overflow-y-auto flex-1 min-h-0">
            {learnings.length === 0 && <p className="text-[11px] text-white/15 text-center py-4">No learnings yet</p>}
            {learnings.map((item: any, i: number) => (
              <motion.div key={item.id || i} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.18 + i * 0.03 }} className="flex items-start gap-2.5 p-2 rounded-lg hover:bg-white/[0.02] transition-colors">
                <div className="w-5 h-5 rounded-md bg-[#4ECDC4]/8 flex items-center justify-center flex-shrink-0 mt-0.5"><Sparkles className="w-2.5 h-2.5 text-[#4ECDC4]/60" /></div>
                <div className="flex-1 min-w-0">
                  <p className="text-[11px] text-white/50 leading-relaxed">{item.text || item.content || item.fact}</p>
                  <div className="flex items-center gap-2 mt-1">
                    <span className="text-[9px] text-white/15">{item.time || item.timestamp || ""}</span>
                    {(item.confidence != null) && (
                      <div className="flex items-center gap-1">
                        <div className="w-8 h-0.5 bg-white/[0.04] rounded-full overflow-hidden"><div className="h-full rounded-full bg-[#4ECDC4]/50" style={{ width: `${Math.round((item.confidence ?? 0) * (item.confidence > 1 ? 1 : 100))}%` }} /></div>
                        <span className="text-[9px] text-white/10 font-mono">{Math.round((item.confidence ?? 0) * (item.confidence > 1 ? 1 : 100))}%</span>
                      </div>
                    )}
                  </div>
                </div>
              </motion.div>
            ))}
          </div>
        </GlassCard>

        <GlassCard delay={0.18} className="p-4 flex flex-col">
          <div className="flex items-center gap-2 mb-3 flex-shrink-0">
            <div className="w-7 h-7 rounded-lg bg-[#F59E0B]/10 flex items-center justify-center"><Wrench className="w-3.5 h-3.5 text-[#F59E0B]" /></div>
            <span className="text-xs text-white/70">Automation Skills</span>
            <span className="ml-auto text-[10px] text-white/15 font-mono">{allSkills.length}</span>
          </div>
          <div className="relative mb-3 flex-shrink-0">
            <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3 h-3 text-white/15" />
            <input type="text" value={skillSearch} onChange={(e) => setSkillSearch(e.target.value)} placeholder="Filter skills..." className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg pl-7 pr-3 py-1.5 text-[11px] text-white placeholder-white/15 focus:outline-none focus:border-[#F59E0B]/20" />
          </div>
          <div className="space-y-2 overflow-y-auto flex-1 min-h-0">
            {filteredSkills.length === 0 && <p className="text-[11px] text-white/15 text-center py-4">No skills found</p>}
            {filteredSkills.map((skill: any, i: number) => (
              <motion.div key={skill.name || i} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.22 + i * 0.03 }} className="p-2.5 rounded-xl bg-white/[0.015] border border-white/[0.04] hover:bg-white/[0.03] transition-colors">
                <div className="flex items-center gap-2 mb-1">
                  <span className="text-[11px] text-white/60 flex-1">{skill.name}</span>
                  <motion.button whileTap={{ scale: 0.9 }} onClick={() => handleRunSkill(skill.name)} className={`p-1 rounded-md transition-all ${runningSkill === skill.name ? "bg-[#4ECDC4]/15 text-[#4ECDC4]" : "text-white/15 hover:text-[#F59E0B] hover:bg-[#F59E0B]/8"}`}>
                    {runningSkill === skill.name ? <motion.div animate={{ rotate: 360 }} transition={{ duration: 1, repeat: Infinity, ease: "linear" }}><Zap className="w-3 h-3" /></motion.div> : <Play className="w-3 h-3" />}
                  </motion.button>
                </div>
                <p className="text-[10px] text-white/20 mb-1.5">{skill.description}</p>
                {skill.command && (
                  <div className="flex items-center gap-1.5 px-2 py-1 rounded-md bg-white/[0.02] border border-white/[0.03] mb-1.5 overflow-hidden">
                    <Terminal className="w-2.5 h-2.5 text-white/10 flex-shrink-0" />
                    <code className="text-[9px] text-white/15 font-mono truncate">{skill.command}</code>
                  </div>
                )}
                <div className="flex items-center gap-2 flex-wrap">
                  {(skill.tags || []).map((tag: string) => <span key={tag} className="text-[8px] text-[#F59E0B]/40 bg-[#F59E0B]/5 px-1.5 py-0.5 rounded">{tag}</span>)}
                  {skill.runs != null && <span className="ml-auto text-[9px] text-white/10 font-mono">{skill.runs} runs</span>}
                </div>
              </motion.div>
            ))}
          </div>
        </GlassCard>
      </div>

      {/* ═══ Row 3: Reminders + Goals + Cost Controls ═══ */}
      <div className="grid grid-cols-3 gap-4">
        <GlassCard delay={0.22} className="p-4 flex flex-col">
          <div className="flex items-center gap-2 mb-3 flex-shrink-0">
            <div className="w-7 h-7 rounded-lg bg-[#00D4FF]/10 flex items-center justify-center"><Bell className="w-3.5 h-3.5 text-[#00D4FF]" /></div>
            <span className="text-xs text-white/70">Reminders</span>
            <span className="text-[10px] text-white/15 font-mono ml-1">{reminders.length}</span>
            <button onClick={() => setShowReminderForm((v) => !v)} className="ml-auto w-6 h-6 rounded-lg bg-[#00D4FF]/8 hover:bg-[#00D4FF]/15 flex items-center justify-center transition-colors">
              {showReminderForm ? <X className="w-3 h-3 text-[#00D4FF]" /> : <Plus className="w-3 h-3 text-[#00D4FF]" />}
            </button>
          </div>
          <AnimatePresence>
            {showReminderForm && (
              <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} className="overflow-hidden flex-shrink-0">
                <div className="p-3 mb-3 rounded-xl bg-white/[0.02] border border-white/[0.05] space-y-2">
                  <input type="text" value={newReminder.message} onChange={(e) => setNewReminder((p) => ({ ...p, message: e.target.value }))} placeholder="Reminder message..." className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-1.5 text-[11px] text-white placeholder-white/15 focus:outline-none focus:border-[#00D4FF]/20" />
                  <input type="text" value={newReminder.when} onChange={(e) => setNewReminder((p) => ({ ...p, when: e.target.value }))} placeholder="When (e.g. 'in 10 minutes', 'at 7pm')..." className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-1.5 text-[11px] text-white placeholder-white/15 focus:outline-none focus:border-[#00D4FF]/20" />
                  <div className="flex items-center gap-2 justify-end">
                    <button onClick={() => { setShowReminderForm(false); setNewReminder({ message: "", when: "" }); }} className="px-3 py-1 text-[10px] text-white/30 hover:text-white/50 transition-colors">Cancel</button>
                    <button onClick={addReminder} className="px-3 py-1 text-[10px] text-[#00D4FF] bg-[#00D4FF]/10 hover:bg-[#00D4FF]/15 rounded-lg transition-colors">Save</button>
                  </div>
                </div>
              </motion.div>
            )}
          </AnimatePresence>
          <div className="space-y-1.5 overflow-y-auto flex-1 min-h-0">
            {reminders.length === 0 && <p className="text-[11px] text-white/15 text-center py-6">No reminders set</p>}
            {reminders.map((r, i) => (
              <motion.div key={r.id} initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.25 + i * 0.03 }} className="flex items-start gap-2.5 p-2.5 rounded-xl bg-white/[0.015] border border-white/[0.04] hover:bg-white/[0.025] transition-colors group">
                <div className="w-5 h-5 rounded-md bg-[#00D4FF]/8 flex items-center justify-center flex-shrink-0 mt-0.5"><Clock className="w-2.5 h-2.5 text-[#00D4FF]/50" /></div>
                <div className="flex-1 min-w-0">
                  <p className="text-[11px] text-white/55 leading-relaxed">{r.message}</p>
                  <div className="flex items-center gap-2 mt-1"><Calendar className="w-2.5 h-2.5 text-white/10" /><span className="text-[9px] text-white/20">{r.when}</span></div>
                </div>
                <button onClick={() => deleteReminder(r.id)} className="p-1 text-white/0 group-hover:text-white/20 hover:!text-[#FF6B6B] rounded-md transition-colors flex-shrink-0"><Trash2 className="w-3 h-3" /></button>
              </motion.div>
            ))}
          </div>
        </GlassCard>

        <GlassCard delay={0.26} className="p-4 flex flex-col">
          <div className="flex items-center gap-2 mb-3 flex-shrink-0">
            <div className="w-7 h-7 rounded-lg bg-[#4ECDC4]/10 flex items-center justify-center"><Target className="w-3.5 h-3.5 text-[#4ECDC4]" /></div>
            <span className="text-xs text-white/70">Goals</span>
            <span className="text-[10px] text-white/15 font-mono ml-1">{goals.length}</span>
          </div>
          <div className="space-y-3 overflow-y-auto flex-1 min-h-0">
            {goals.length === 0 && <p className="text-[11px] text-white/15 text-center py-6">No goals set</p>}
            {goals.map((goal, gi) => (
              <motion.div key={goal.id} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.28 + gi * 0.04 }} className="p-3 rounded-xl bg-white/[0.015] border border-white/[0.04]">
                <div className="flex items-center justify-between mb-1">
                  <span className="text-[11px] text-white/60">{goal.title}</span>
                  <span className="text-[10px] text-[#4ECDC4] font-mono">{goal.progress}%</span>
                </div>
                {goal.description && <p className="text-[10px] text-white/20 mb-2">{goal.description}</p>}
                <div className="h-1.5 bg-white/[0.04] rounded-full overflow-hidden mb-2.5">
                  <motion.div className="h-full rounded-full bg-gradient-to-r from-[#4ECDC4] to-[#00D4FF]" initial={{ width: 0 }} animate={{ width: `${goal.progress}%` }} transition={{ duration: 0.8, delay: 0.3 + gi * 0.04, ease: "easeOut" }} />
                </div>
                <div className="space-y-1.5">
                  {goal.milestones.map((m) => (
                    <button key={m.id} onClick={() => toggleMilestone(goal.id, m.id)} className="flex items-center gap-2 w-full text-left group/ms hover:bg-white/[0.02] rounded-md px-1.5 py-1 transition-colors">
                      <div className={`w-3.5 h-3.5 rounded flex items-center justify-center flex-shrink-0 border transition-colors ${m.completed ? "bg-[#4ECDC4]/20 border-[#4ECDC4]/30" : "bg-white/[0.02] border-white/[0.08] group-hover/ms:border-white/[0.15]"}`}>
                        {m.completed && <Check className="w-2 h-2 text-[#4ECDC4]" />}
                      </div>
                      <span className={`text-[10px] transition-colors ${m.completed ? "text-white/25 line-through" : "text-white/40"}`}>{m.label}</span>
                    </button>
                  ))}
                </div>
                {goal.deadline && (
                  <div className="flex items-center gap-1.5 mt-2 pt-2 border-t border-white/[0.03]"><Calendar className="w-2.5 h-2.5 text-white/10" /><span className="text-[9px] text-white/15">{goal.deadline}</span></div>
                )}
              </motion.div>
            ))}
          </div>
        </GlassCard>

        <GlassCard delay={0.3} className="p-4">
          <div className="flex items-center gap-2 mb-4">
            <div className="w-7 h-7 rounded-lg bg-[#FF6B6B]/10 flex items-center justify-center"><Shield className="w-3.5 h-3.5 text-[#FF6B6B]" /></div>
            <span className="text-xs text-white/70">Cost Controls</span>
          </div>
          <div className="space-y-5">
            <UsageBar label="Today" used={todayUsage} limit={dailyLimit} color="#00D4FF" delay={0.32} />
            <UsageBar label="This Month" used={monthUsage} limit={monthlyLimit} color="#7C6AEF" delay={0.36} />
          </div>
          <div className="mt-5 pt-4 border-t border-white/[0.03] space-y-3">
            <span className="text-[10px] text-white/25 uppercase tracking-widest">Limits</span>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-[10px] text-white/20 block mb-1">Daily Limit</label>
                <div className="relative">
                  <span className="absolute left-2.5 top-1/2 -translate-y-1/2 text-[11px] text-white/20">$</span>
                  <input type="number" value={dailyLimit} onChange={(e) => setDailyLimit(Number(e.target.value))} className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg pl-6 pr-3 py-1.5 text-[11px] text-white font-mono focus:outline-none focus:border-[#00D4FF]/20" />
                </div>
              </div>
              <div>
                <label className="text-[10px] text-white/20 block mb-1">Monthly Limit</label>
                <div className="relative">
                  <span className="absolute left-2.5 top-1/2 -translate-y-1/2 text-[11px] text-white/20">$</span>
                  <input type="number" value={monthlyLimit} onChange={(e) => setMonthlyLimit(Number(e.target.value))} className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg pl-6 pr-3 py-1.5 text-[11px] text-white font-mono focus:outline-none focus:border-[#00D4FF]/20" />
                </div>
              </div>
            </div>
            <button onClick={saveLimits} className="w-full mt-1 py-2 rounded-xl bg-[#7C6AEF]/10 hover:bg-[#7C6AEF]/15 text-[11px] text-[#7C6AEF] transition-colors">Save Limits</button>
          </div>
          <div className="mt-4 pt-3 border-t border-white/[0.03] grid grid-cols-2 gap-3">
            <div className="text-center"><p className="text-sm text-[#4ECDC4] font-mono">${Math.max(0, dailyLimit - todayUsage).toFixed(2)}</p><p className="text-[9px] text-white/15">daily remaining</p></div>
            <div className="text-center"><p className="text-sm text-[#7C6AEF] font-mono">${Math.max(0, monthlyLimit - monthUsage).toFixed(2)}</p><p className="text-[9px] text-white/15">monthly remaining</p></div>
          </div>
        </GlassCard>
      </div>

      <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.4 }} className="text-center py-2">
        <p className="text-[10px] text-white/[0.06] font-mono">JARVIS · Monitoring Module v1.0</p>
      </motion.div>
    </div>
  );
}
