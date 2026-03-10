import { ReactNode } from "react";

interface GlassPanelProps {
  children: ReactNode;
  className?: string;
  glow?: "cyan" | "blue" | "amber" | "violet" | "none";
  onClick?: () => void;
}

const glowMap = {
  cyan: "shadow-[0_0_20px_rgba(0,212,255,0.08)] border-[rgba(0,212,255,0.15)]",
  blue: "shadow-[0_0_20px_rgba(0,136,255,0.08)] border-[rgba(0,136,255,0.15)]",
  amber: "shadow-[0_0_20px_rgba(255,184,0,0.08)] border-[rgba(255,184,0,0.15)]",
  violet: "shadow-[0_0_20px_rgba(139,92,246,0.08)] border-[rgba(139,92,246,0.15)]",
  none: "border-[rgba(255,255,255,0.06)]",
};

export function GlassPanel({ children, className = "", glow = "none", onClick }: GlassPanelProps) {
  return (
    <div
      onClick={onClick}
      className={`
        bg-[#12121a]/80 backdrop-blur-xl border rounded-xl
        ${glowMap[glow]}
        ${onClick ? "cursor-pointer hover:bg-[#1a1a2e]/80 transition-colors" : ""}
        ${className}
      `}
    >
      {children}
    </div>
  );
}
