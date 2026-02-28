import React, { useState, useEffect } from "react";
import { motion, AnimatePresence } from "motion/react";
import { Brain, RotateCcw, Clock, Tag, ArrowRight, Sparkles, CheckCircle2, Circle } from "lucide-react";

interface RecalledTask {
  id: string;
  title: string;
  context: string;
  origin: string;
  recalledAt: string;
  tags: string[];
  subtasks: { text: string; done: boolean }[];
  status: "recalling" | "loaded";
}

const tasksPool: Omit<RecalledTask, "id" | "recalledAt" | "status">[] = [
  {
    title: "Refactor auth middleware",
    context: "You mentioned this during last Tuesday's standup. The current JWT validation adds ~40ms latency per request.",
    origin: "Voice call — Feb 18",
    tags: ["backend", "performance"],
    subtasks: [
      { text: "Profile current middleware", done: true },
      { text: "Implement token caching layer", done: true },
      { text: "Write integration tests", done: false },
      { text: "Deploy to staging", done: false },
    ],
  },
  {
    title: "Design system audit",
    context: "From the design review meeting. Several components are inconsistent with the updated Figma library.",
    origin: "Meeting notes — Feb 20",
    tags: ["design", "frontend"],
    subtasks: [
      { text: "Audit button variants", done: true },
      { text: "Update color tokens", done: true },
      { text: "Fix spacing inconsistencies", done: false },
      { text: "Update Storybook docs", done: false },
    ],
  },
  {
    title: "Set up monitoring for ML pipeline",
    context: "The model serving latency spikes weren't caught for 3 hours last week. Need better observability.",
    origin: "Incident postmortem — Feb 22",
    tags: ["ml-ops", "monitoring"],
    subtasks: [
      { text: "Configure Prometheus metrics", done: true },
      { text: "Set up Grafana dashboards", done: false },
      { text: "Define alert thresholds", done: false },
      { text: "Test PagerDuty integration", done: false },
    ],
  },
];

export function TaskRecall() {
  const [task, setTask] = useState<RecalledTask | null>(null);
  const [taskIndex, setTaskIndex] = useState(0);

  const loadTask = (index: number) => {
    const t = tasksPool[index % tasksPool.length];
    const now = new Date();
    const timeStr = now.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });

    setTask({
      id: `task-${Date.now()}`,
      ...t,
      recalledAt: timeStr,
      status: "recalling",
    });

    // Simulate recall animation
    setTimeout(() => {
      setTask((prev) => (prev ? { ...prev, status: "loaded" } : null));
    }, 1500);
  };

  useEffect(() => {
    loadTask(0);
  }, []);

  const handleRecallNext = () => {
    const next = taskIndex + 1;
    setTaskIndex(next);
    loadTask(next);
  };

  if (!task) return null;

  const completedCount = task.subtasks.filter((s) => s.done).length;
  const totalCount = task.subtasks.length;

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5, delay: 0.3 }}
      className="bg-white/[0.03] border border-white/[0.06] rounded-2xl backdrop-blur-xl p-4"
    >
      <div className="flex items-center gap-2 mb-4">
        <Brain className="w-4 h-4 text-[#7C6AEF]" />
        <span className="text-[10px] text-white/30 uppercase tracking-widest">Task Recall</span>
        <button
          onClick={handleRecallNext}
          className="ml-auto flex items-center gap-1 text-[10px] text-white/20 hover:text-white/50 transition-colors"
        >
          <RotateCcw className="w-3 h-3" />
          <span>Next</span>
        </button>
      </div>

      <AnimatePresence mode="wait">
        <motion.div
          key={task.id}
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -6 }}
          transition={{ duration: 0.3 }}
        >
          {task.status === "recalling" ? (
            <div className="py-6 flex flex-col items-center gap-3">
              <motion.div
                animate={{ rotate: 360 }}
                transition={{ duration: 2, repeat: Infinity, ease: "linear" }}
              >
                <Sparkles className="w-5 h-5 text-[#7C6AEF]/50" />
              </motion.div>
              <div className="space-y-1 text-center">
                <p className="text-[11px] text-white/40">Searching memory...</p>
                <motion.div
                  className="flex gap-1 justify-center"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                >
                  {[0, 1, 2].map((i) => (
                    <motion.div
                      key={i}
                      className="w-1 h-1 rounded-full bg-[#7C6AEF]"
                      animate={{ opacity: [0.2, 1, 0.2] }}
                      transition={{ duration: 1, repeat: Infinity, delay: i * 0.2 }}
                    />
                  ))}
                </motion.div>
              </div>
            </div>
          ) : (
            <>
              {/* Task title */}
              <p className="text-[12px] text-white/80 mb-1.5">{task.title}</p>

              {/* Tags */}
              <div className="flex items-center gap-1.5 mb-2.5">
                {task.tags.map((tag) => (
                  <span
                    key={tag}
                    className="flex items-center gap-1 text-[9px] text-[#7C6AEF]/70 bg-[#7C6AEF]/8 px-1.5 py-0.5 rounded-md"
                  >
                    <Tag className="w-2 h-2" />
                    {tag}
                  </span>
                ))}
              </div>

              {/* Context */}
              <div className="p-2.5 rounded-lg bg-white/[0.02] border border-dashed border-white/[0.05] mb-3">
                <p className="text-[10px] text-white/35 leading-relaxed italic">{task.context}</p>
                <div className="flex items-center gap-1 mt-1.5">
                  <Clock className="w-2.5 h-2.5 text-white/15" />
                  <span className="text-[9px] text-white/15">{task.origin}</span>
                </div>
              </div>

              {/* Subtasks */}
              <div className="space-y-1.5 mb-3">
                <div className="flex items-center justify-between mb-1">
                  <span className="text-[10px] text-white/25">Progress</span>
                  <span className="text-[10px] text-white/30 font-mono">
                    {completedCount}/{totalCount}
                  </span>
                </div>
                {task.subtasks.map((sub, i) => (
                  <motion.div
                    key={i}
                    initial={{ opacity: 0, x: -6 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: i * 0.08 }}
                    className="flex items-center gap-2"
                  >
                    {sub.done ? (
                      <CheckCircle2 className="w-3 h-3 text-emerald-400/60 flex-shrink-0" />
                    ) : (
                      <Circle className="w-3 h-3 text-white/15 flex-shrink-0" />
                    )}
                    <span
                      className={`text-[10px] ${
                        sub.done ? "text-white/25 line-through" : "text-white/50"
                      }`}
                    >
                      {sub.text}
                    </span>
                  </motion.div>
                ))}
              </div>

              {/* Recalled timestamp */}
              <div className="flex items-center gap-1 pt-2 border-t border-white/[0.03]">
                <Sparkles className="w-2.5 h-2.5 text-[#7C6AEF]/30" />
                <span className="text-[9px] text-white/15">Recalled at {task.recalledAt}</span>
              </div>
            </>
          )}
        </motion.div>
      </AnimatePresence>
    </motion.div>
  );
}
