import { LucideIcon } from "lucide-react";

interface ActivityItemProps {
  icon: LucideIcon;
  title: string;
  description: string;
  time: string;
  color?: "cyan" | "blue" | "amber" | "violet" | "green" | "red";
}

const colorMap = {
  cyan: { bg: "bg-[rgba(0,212,255,0.1)]", text: "text-[#00d4ff]" },
  blue: { bg: "bg-[rgba(0,136,255,0.1)]", text: "text-[#0088ff]" },
  amber: { bg: "bg-[rgba(255,184,0,0.1)]", text: "text-[#ffb800]" },
  violet: { bg: "bg-[rgba(139,92,246,0.1)]", text: "text-[#8b5cf6]" },
  green: { bg: "bg-[rgba(0,230,118,0.1)]", text: "text-[#00e676]" },
  red: { bg: "bg-[rgba(255,59,92,0.1)]", text: "text-[#ff3b5c]" },
};

export function ActivityItem({ icon: Icon, title, description, time, color = "cyan" }: ActivityItemProps) {
  return (
    <div className="flex items-start gap-3 px-4 py-3 hover:bg-[rgba(255,255,255,0.02)] transition-colors rounded-lg">
      <div className={`p-2 rounded-lg ${colorMap[color].bg} shrink-0 mt-0.5`}>
        <Icon className={`w-3.5 h-3.5 ${colorMap[color].text}`} />
      </div>
      <div className="flex-1 min-w-0">
        <div className="text-sm text-[#e2e2ea] truncate">{title}</div>
        <div className="text-xs text-[#6b6b80] mt-0.5 truncate">{description}</div>
      </div>
      <span className="text-[10px] text-[#4a4a5e] shrink-0 mt-1">{time}</span>
    </div>
  );
}
