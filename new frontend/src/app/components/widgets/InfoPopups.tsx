import React, { useState, useEffect, useCallback } from "react";
import { motion, AnimatePresence } from "motion/react";
import {
  Info,
  Lightbulb,
  TrendingUp,
  Zap,
  Shield,
  Globe,
  Brain,
  X,
  Sparkles,
} from "lucide-react";

interface Popup {
  id: string;
  title: string;
  message: string;
  icon: React.ElementType;
  color: string;
  type: "insight" | "alert" | "tip" | "update";
}

const popupPool: Omit<Popup, "id">[] = [
  {
    title: "Anomaly Detected",
    message: "Network latency spike in EU-West-2 region. Auto-routing traffic through backup CDN.",
    icon: Shield,
    color: "#F59E0B",
    type: "alert",
  },
  {
    title: "Performance Insight",
    message: "Your query response time improved 18% this week. Cache optimization is paying off.",
    icon: TrendingUp,
    color: "#4ECDC4",
    type: "insight",
  },
  {
    title: "Quick Tip",
    message: "Try saying \"JARVIS, summarize my inbox\" to get a digest of unread messages.",
    icon: Lightbulb,
    color: "#F59E0B",
    type: "tip",
  },
  {
    title: "Model Update",
    message: "NLM v4.7.3 is available. Includes 12% faster inference and improved context window.",
    icon: Brain,
    color: "#7C6AEF",
    type: "update",
  },
  {
    title: "Global Status",
    message: "All 7 satellite relays are operational. Total global coverage at 99.8%.",
    icon: Globe,
    color: "#00D4FF",
    type: "insight",
  },
  {
    title: "Energy Optimization",
    message: "Reduced idle power consumption by 23% by hibernating unused compute nodes.",
    icon: Zap,
    color: "#4ECDC4",
    type: "insight",
  },
  {
    title: "Smart Reminder",
    message: "Based on your patterns, you usually review PRs around this time. 3 PRs are waiting.",
    icon: Sparkles,
    color: "#7C6AEF",
    type: "tip",
  },
];

export function InfoPopups() {
  const [popups, setPopups] = useState<Popup[]>([]);
  const [poolIndex, setPoolIndex] = useState(0);

  const addPopup = useCallback(() => {
    const template = popupPool[poolIndex % popupPool.length];
    const newPopup: Popup = { ...template, id: `popup-${Date.now()}` };
    setPopups((prev) => [...prev.slice(-2), newPopup]); // Keep max 3
    setPoolIndex((prev) => prev + 1);

    // Auto-remove after 8 seconds
    setTimeout(() => {
      setPopups((prev) => prev.filter((p) => p.id !== newPopup.id));
    }, 8000);
  }, [poolIndex]);

  useEffect(() => {
    // First popup after 3s
    const initial = setTimeout(addPopup, 3000);
    // Then every 10-15s
    const interval = setInterval(addPopup, 11000);
    return () => {
      clearTimeout(initial);
      clearInterval(interval);
    };
  }, [addPopup]);

  const dismiss = (id: string) => {
    setPopups((prev) => prev.filter((p) => p.id !== id));
  };

  return (
    <div className="fixed top-20 right-6 z-50 flex flex-col gap-2 w-72 pointer-events-none">
      <AnimatePresence>
        {popups.map((popup) => {
          const Icon = popup.icon;
          return (
            <motion.div
              key={popup.id}
              initial={{ opacity: 0, x: 80, scale: 0.9 }}
              animate={{ opacity: 1, x: 0, scale: 1 }}
              exit={{ opacity: 0, x: 60, scale: 0.95 }}
              transition={{ type: "spring", damping: 25, stiffness: 300 }}
              className="pointer-events-auto bg-[#0D0D18]/90 border border-white/[0.08] rounded-xl backdrop-blur-2xl shadow-[0_8px_32px_rgba(0,0,0,0.5)] overflow-hidden"
            >
              {/* Top accent line */}
              <div className="h-[2px]" style={{ background: `linear-gradient(90deg, ${popup.color}, transparent)` }} />

              <div className="p-3.5 flex items-start gap-3">
                <div
                  className="w-7 h-7 rounded-lg flex items-center justify-center flex-shrink-0 mt-0.5"
                  style={{ backgroundColor: `${popup.color}12` }}
                >
                  <Icon className="w-3.5 h-3.5" style={{ color: popup.color }} />
                </div>

                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-0.5">
                    <span className="text-[11px] text-white/70">{popup.title}</span>
                  </div>
                  <p className="text-[10px] text-white/35 leading-relaxed">{popup.message}</p>
                </div>

                <button
                  onClick={() => dismiss(popup.id)}
                  className="p-1 rounded-md text-white/15 hover:text-white/40 hover:bg-white/[0.04] transition-all flex-shrink-0"
                >
                  <X className="w-3 h-3" />
                </button>
              </div>

              {/* Auto-dismiss progress */}
              <motion.div
                className="h-[1px]"
                style={{ backgroundColor: popup.color }}
                initial={{ width: "100%" }}
                animate={{ width: "0%" }}
                transition={{ duration: 8, ease: "linear" }}
              />
            </motion.div>
          );
        })}
      </AnimatePresence>
    </div>
  );
}
