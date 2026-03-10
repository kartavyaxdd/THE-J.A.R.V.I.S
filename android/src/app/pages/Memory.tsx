import { useEffect, useState } from "react";
import { Brain, Search, Network, FileText, Sparkles } from "lucide-react";
import { GlassPanel } from "../components/jarvis/GlassPanel";
import { StatusChip } from "../components/jarvis/StatusChip";
import { formatRelativeTime, isUnavailableError, jarvisApi, normalizeError } from "../lib/jarvis";

const typeColors: Record<string, { bg: string; text: string; label: string }> = {
  preference: { bg: "bg-[rgba(139,92,246,0.1)]", text: "text-[#8b5cf6]", label: "Pref" },
  fact: { bg: "bg-[rgba(0,212,255,0.1)]", text: "text-[#00d4ff]", label: "Fact" },
  episodic: { bg: "bg-[rgba(255,184,0,0.1)]", text: "text-[#ffb800]", label: "Event" },
};

export function Memory() {
  const [search, setSearch] = useState("");
  const [soulState, setSoulState] = useState<any>(null);
  const [learnings, setLearnings] = useState<any[]>([]);
  const [categories, setCategories] = useState<Record<string, number>>({});
  const [error, setError] = useState("");
  const [serviceUnavailable, setServiceUnavailable] = useState(false);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        const [stateResponse, learningResponse] = await Promise.allSettled([jarvisApi.soulState(), jarvisApi.soulLearnings()]);
        if (!cancelled) {
          if (stateResponse.status === "fulfilled") {
            setSoulState(stateResponse.value);
          }
          if (learningResponse.status === "fulfilled") {
            setLearnings(learningResponse.value.recent_learnings || []);
            setCategories(learningResponse.value.categories || {});
          }
          const failures = [stateResponse, learningResponse].filter((result) => result.status === "rejected");
          if (failures.length) {
            const firstFailure = (failures[0] as PromiseRejectedResult).reason;
            if (isUnavailableError(firstFailure)) {
              setServiceUnavailable(true);
              setError("Soul and learning services are unavailable on this backend right now.");
            } else {
              setError(normalizeError(firstFailure));
            }
          } else {
            setServiceUnavailable(false);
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

  const filtered = learnings.filter((item) => !search || JSON.stringify(item).toLowerCase().includes(search.toLowerCase()));

  return (
    <div className="px-4 pt-12 pb-4 space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-white">Memory</h2>
        <StatusChip label={String(soulState?.total_interactions || 0)} status="active" />
      </div>

      {error && <div className="text-[11px] text-[#ffb800]">{error}</div>}
      {serviceUnavailable && <div className="text-[11px] text-[#6b6b80]">Memory graphs and recent learnings will appear once the soul services are initialized.</div>}

      <div className="grid grid-cols-4 gap-2">
        {[
          { label: "Facts", value: String(Object.values(categories).reduce((sum, count) => sum + count, 0)), icon: Brain, color: "text-[#00d4ff]" },
          { label: "Mood", value: String(soulState?.current_mood || "n/a"), icon: FileText, color: "text-[#8b5cf6]" },
          { label: "Traits", value: String(Object.keys(soulState?.personality_traits || {}).length), icon: Network, color: "text-[#ffb800]" },
          { label: "Sources", value: String(Object.keys(categories).length), icon: Sparkles, color: "text-[#00e676]" },
        ].map((stat) => (
          <GlassPanel key={stat.label} className="p-3 text-center">
            <stat.icon className={`w-3.5 h-3.5 ${stat.color} mx-auto mb-1`} />
            <div className="text-sm text-white" style={{ fontWeight: 600 }}>{stat.value}</div>
            <div className="text-[9px] text-[#6b6b80]">{stat.label}</div>
          </GlassPanel>
        ))}
      </div>

      <div className="flex items-center gap-2 bg-[#12121a] border border-[rgba(255,255,255,0.06)] rounded-xl px-3 py-2.5">
        <Search className="w-4 h-4 text-[#6b6b80]" />
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search memories..."
          className="bg-transparent text-sm text-[#e2e2ea] placeholder-[#4a4a5e] outline-none flex-1"
        />
      </div>

      <GlassPanel glow="violet" className="p-4">
        <div className="flex items-center gap-2 mb-3">
          <Network className="w-3.5 h-3.5 text-[#8b5cf6]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>Knowledge Graph</span>
        </div>
        <div className="h-28 flex items-center justify-center border border-dashed border-[rgba(139,92,246,0.15)] rounded-lg relative overflow-hidden">
          {Object.entries(categories).slice(0, 5).map(([name], index) => {
            const positions = [
              { x: "15%", y: "25%" },
              { x: "50%", y: "15%" },
              { x: "75%", y: "40%" },
              { x: "30%", y: "65%" },
              { x: "65%", y: "70%" },
            ][index] || { x: "50%", y: "50%" };
            const colors = ["#00d4ff", "#8b5cf6", "#ffb800", "#00e676", "#ff3b5c"];
            const color = colors[index % colors.length];
            return (
              <div key={name} className="absolute" style={{ left: positions.x, top: positions.y }}>
                <div className="w-6 h-6 rounded-full flex items-center justify-center" style={{ backgroundColor: `${color}22`, border: `1px solid ${color}44` }}>
                  <span className="text-[7px]" style={{ color, fontWeight: 600 }}>{name[0]?.toUpperCase()}</span>
                </div>
              </div>
            );
          })}
        </div>
      </GlassPanel>

      <GlassPanel className="p-0 overflow-hidden divide-y divide-[rgba(255,255,255,0.04)]">
        {filtered.length === 0 && <div className="px-4 py-4 text-[11px] text-[#6b6b80]">No learning journal entries found.</div>}
        {filtered.map((item, index) => {
          const inferredType = String(item.type || item.category || "fact").toLowerCase();
          const palette = typeColors[inferredType] || typeColors.fact;
          const title = String(item.fact || item.summary || item.title || JSON.stringify(item).slice(0, 80));
          const source = String(item.source || item.origin || item.category || "Soul");
          const tags = Array.isArray(item.tags) ? item.tags : [source];

          return (
            <div key={index} className="px-4 py-3">
              <div className="flex items-center gap-2 mb-1">
                <span className={`text-[9px] px-1.5 py-0.5 rounded-full ${palette.bg} ${palette.text}`}>
                  {palette.label}
                </span>
                <span className="text-[9px] text-[#4a4a5e]">{formatRelativeTime((item.timestamp as string | undefined) || undefined)}</span>
                <span className="text-[9px] text-[#00e676] ml-auto">{String(item.confidence || 100)}%</span>
              </div>
              <div className="text-[12px] text-[#e2e2ea]">{title}</div>
              <div className="flex items-center gap-2 mt-1">
                <span className="text-[9px] text-[#6b6b80]">{source}</span>
                {tags.map((tag: string) => (
                  <span key={tag} className="text-[8px] px-1.5 py-0.5 rounded-full bg-[rgba(255,255,255,0.03)] text-[#4a4a5e] border border-[rgba(255,255,255,0.06)]">
                    {tag}
                  </span>
                ))}
              </div>
            </div>
          );
        })}
      </GlassPanel>
    </div>
  );
}
