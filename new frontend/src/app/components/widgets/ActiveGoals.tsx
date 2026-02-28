import React, { useState, useEffect } from "react";
import { motion } from "motion/react";
import { Target, Flame, TrendingUp, Zap } from "lucide-react";

interface Goal {
  id: string;
  title: string;
  progress: number;
  target: number;
  unit: string;
  color: string;
  icon: React.ElementType;
  status: "active" | "near" | "complete";
}

const initialGoals: Goal[] = [
  {
    id: "1",
    title: "Deploy v4.8 to production",
    progress: 73,
    target: 100,
    unit: "%",
    color: "#00D4FF",
    icon: Zap,
    status: "active",
  },
  {
    id: "2",
    title: "Process 10K queries",
    progress: 8420,
    target: 10000,
    unit: "queries",
    color: "#7C6AEF",
    icon: TrendingUp,
    status: "near",
  },
  {
    id: "3",
    title: "Maintain 99.9% uptime",
    progress: 99.97,
    target: 99.9,
    unit: "%",
    color: "#4ECDC4",
    icon: Flame,
    status: "complete",
  },
];

export function ActiveGoals() {
  const [goals, setGoals] = useState(initialGoals);

  // Animate progress incrementally
  useEffect(() => {
    const interval = setInterval(() => {
      setGoals((prev) =>
        prev.map((goal) => {
          if (goal.id === "2" && goal.progress < goal.target) {
            const newProgress = Math.min(goal.progress + Math.floor(Math.random() * 15 + 3), goal.target);
            return {
              ...goal,
              progress: newProgress,
              status: newProgress >= goal.target ? "complete" : newProgress > goal.target * 0.8 ? "near" : "active",
            };
          }
          if (goal.id === "1" && goal.progress < 100) {
            const newProgress = Math.min(goal.progress + Math.random() * 0.5, 100);
            return {
              ...goal,
              progress: Math.round(newProgress * 10) / 10,
              status: newProgress >= 100 ? "complete" : newProgress > 85 ? "near" : "active",
            };
          }
          return goal;
        })
      );
    }, 3000);
    return () => clearInterval(interval);
  }, []);

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5, delay: 0.2 }}
      className="bg-white/[0.03] border border-white/[0.06] rounded-2xl backdrop-blur-xl p-4"
    >
      <div className="flex items-center gap-2 mb-4">
        <Target className="w-4 h-4 text-[#00D4FF]" />
        <span className="text-[10px] text-white/30 uppercase tracking-widest">Active Goals</span>
        <div className="ml-auto flex items-center gap-1">
          <motion.div
            className="w-1.5 h-1.5 rounded-full bg-[#00D4FF]"
            animate={{ scale: [1, 1.4, 1] }}
            transition={{ duration: 2, repeat: Infinity }}
          />
          <span className="text-[10px] text-white/20 font-mono">LIVE</span>
        </div>
      </div>

      <div className="space-y-4">
        {goals.map((goal, i) => {
          const pct = goal.id === "2"
            ? (goal.progress / goal.target) * 100
            : goal.id === "1"
            ? goal.progress
            : 100;
          const Icon = goal.icon;

          return (
            <motion.div
              key={goal.id}
              initial={{ opacity: 0, x: -10 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: 0.3 + i * 0.1 }}
            >
              <div className="flex items-center gap-2 mb-1.5">
                <div
                  className="w-5 h-5 rounded-md flex items-center justify-center"
                  style={{ backgroundColor: `${goal.color}15` }}
                >
                  <Icon className="w-3 h-3" style={{ color: goal.color }} />
                </div>
                <span className="text-[11px] text-white/60 flex-1">{goal.title}</span>
                {goal.status === "complete" && (
                  <motion.span
                    initial={{ scale: 0 }}
                    animate={{ scale: 1 }}
                    className="text-[9px] text-emerald-400 bg-emerald-400/10 px-1.5 py-0.5 rounded-full"
                  >
                    DONE
                  </motion.span>
                )}
                {goal.status === "near" && (
                  <motion.span
                    animate={{ opacity: [1, 0.5, 1] }}
                    transition={{ duration: 1.5, repeat: Infinity }}
                    className="text-[9px] text-amber-400 bg-amber-400/10 px-1.5 py-0.5 rounded-full"
                  >
                    CLOSE
                  </motion.span>
                )}
              </div>

              {/* Progress bar */}
              <div className="relative h-1.5 bg-white/[0.04] rounded-full overflow-hidden">
                <motion.div
                  className="absolute inset-y-0 left-0 rounded-full"
                  style={{ backgroundColor: goal.color }}
                  initial={{ width: 0 }}
                  animate={{ width: `${Math.min(pct, 100)}%` }}
                  transition={{ duration: 1, ease: "easeOut" }}
                />
                {/* Shimmer effect on active goals */}
                {goal.status === "active" && (
                  <motion.div
                    className="absolute inset-y-0 w-8 bg-gradient-to-r from-transparent via-white/20 to-transparent"
                    animate={{ left: ["-32px", "100%"] }}
                    transition={{ duration: 2, repeat: Infinity, ease: "linear", repeatDelay: 3 }}
                  />
                )}
              </div>

              <div className="flex items-center justify-between mt-1">
                <span className="text-[10px] text-white/20 font-mono">
                  {goal.id === "2"
                    ? `${goal.progress.toLocaleString()} / ${goal.target.toLocaleString()}`
                    : `${goal.progress}${goal.unit}`}
                </span>
                <span className="text-[10px] font-mono" style={{ color: `${goal.color}80` }}>
                  {Math.min(pct, 100).toFixed(0)}%
                </span>
              </div>
            </motion.div>
          );
        })}
      </div>
    </motion.div>
  );
}
