import { GlassPanel } from "./GlassPanel";
import { LucideIcon } from "lucide-react";

interface MetricCardProps {
  label: string;
  value: string;
  change?: string;
  changeType?: "up" | "down" | "neutral";
  icon: LucideIcon;
  glow?: "cyan" | "blue" | "amber" | "violet" | "none";
}

export function MetricCard({ label, value, change, changeType = "neutral", icon: Icon, glow = "none" }: MetricCardProps) {
  const changeColor = changeType === "up" ? "text-[#00e676]" : changeType === "down" ? "text-[#ff3b5c]" : "text-[#6b6b80]";

  return (
    <GlassPanel glow={glow} className="p-4">
      <div className="flex items-start justify-between mb-3">
        <div className="p-2 rounded-lg bg-[rgba(255,255,255,0.04)]">
          <Icon className="w-4 h-4 text-[#6b6b80]" />
        </div>
        {change && (
          <span className={`text-xs ${changeColor}`}>{change}</span>
        )}
      </div>
      <div className="text-2xl text-white mb-1" style={{ fontWeight: 600 }}>{value}</div>
      <div className="text-xs text-[#6b6b80]">{label}</div>
    </GlassPanel>
  );
}
