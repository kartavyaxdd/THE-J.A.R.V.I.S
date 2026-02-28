import React, { useState, useEffect } from "react";
import { motion, AnimatePresence } from "motion/react";
import { Bell, Clock, MapPin, Users, CheckCircle2, X } from "lucide-react";

interface Reminder {
  id: string;
  title: string;
  time: string;
  minutesLeft: number;
  type: "meeting" | "task" | "alert";
  location?: string;
  people?: number;
  dismissed: boolean;
}

const initialReminders: Reminder[] = [
  {
    id: "1",
    title: "Team Sync — Q1 Review",
    time: "3:00 PM",
    minutesLeft: 42,
    type: "meeting",
    location: "Conference Room B",
    people: 6,
    dismissed: false,
  },
  {
    id: "2",
    title: "Review PR #847 — auth module",
    time: "3:30 PM",
    minutesLeft: 72,
    type: "task",
    dismissed: false,
  },
  {
    id: "3",
    title: "Deployment window opens",
    time: "5:00 PM",
    minutesLeft: 162,
    type: "alert",
    dismissed: false,
  },
  {
    id: "4",
    title: "1:1 with Sarah — performance review",
    time: "Tomorrow 10:00 AM",
    minutesLeft: 1200,
    type: "meeting",
    people: 2,
    dismissed: false,
  },
];

export function Reminders() {
  const [reminders, setReminders] = useState(initialReminders);

  // Countdown timer
  useEffect(() => {
    const interval = setInterval(() => {
      setReminders((prev) =>
        prev.map((r) => ({
          ...r,
          minutesLeft: Math.max(0, r.minutesLeft - 1),
        }))
      );
    }, 60000);
    return () => clearInterval(interval);
  }, []);

  const dismiss = (id: string) => {
    setReminders((prev) => prev.map((r) => (r.id === id ? { ...r, dismissed: true } : r)));
  };

  const activeReminders = reminders.filter((r) => !r.dismissed);

  const getUrgencyColor = (mins: number) => {
    if (mins <= 15) return "#EF4444";
    if (mins <= 60) return "#F59E0B";
    return "#7C6AEF";
  };

  const formatCountdown = (mins: number) => {
    if (mins <= 0) return "NOW";
    if (mins < 60) return `${mins}m`;
    const h = Math.floor(mins / 60);
    const m = mins % 60;
    if (h >= 24) return `${Math.floor(h / 24)}d ${h % 24}h`;
    return `${h}h ${m}m`;
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5, delay: 0.15 }}
      className="bg-white/[0.03] border border-white/[0.06] rounded-2xl backdrop-blur-xl p-4"
    >
      <div className="flex items-center gap-2 mb-4">
        <Bell className="w-4 h-4 text-amber-400" />
        <span className="text-[10px] text-white/30 uppercase tracking-widest">Reminders</span>
        <span className="ml-auto text-[10px] text-white/20 bg-white/[0.04] px-1.5 py-0.5 rounded-full font-mono">
          {activeReminders.length}
        </span>
      </div>

      <div className="space-y-2">
        <AnimatePresence>
          {activeReminders.map((reminder, i) => {
            const urgencyColor = getUrgencyColor(reminder.minutesLeft);
            return (
              <motion.div
                key={reminder.id}
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: "auto" }}
                exit={{ opacity: 0, height: 0, marginBottom: 0 }}
                transition={{ duration: 0.3 }}
                className="group"
              >
                <div className="flex items-start gap-3 p-2.5 rounded-xl hover:bg-white/[0.02] transition-colors relative">
                  {/* Urgency indicator */}
                  <div className="flex flex-col items-center gap-1 flex-shrink-0 pt-0.5">
                    <motion.div
                      className="w-2 h-2 rounded-full"
                      style={{ backgroundColor: urgencyColor }}
                      animate={
                        reminder.minutesLeft <= 15
                          ? { scale: [1, 1.4, 1], opacity: [1, 0.5, 1] }
                          : {}
                      }
                      transition={{ duration: 1, repeat: Infinity }}
                    />
                  </div>

                  <div className="flex-1 min-w-0">
                    <p className="text-[11px] text-white/70 leading-snug">{reminder.title}</p>
                    <div className="flex items-center gap-2 mt-1.5 flex-wrap">
                      <div className="flex items-center gap-1">
                        <Clock className="w-2.5 h-2.5 text-white/20" />
                        <span className="text-[10px] text-white/30">{reminder.time}</span>
                      </div>
                      {reminder.location && (
                        <div className="flex items-center gap-1">
                          <MapPin className="w-2.5 h-2.5 text-white/20" />
                          <span className="text-[10px] text-white/30">{reminder.location}</span>
                        </div>
                      )}
                      {reminder.people && (
                        <div className="flex items-center gap-1">
                          <Users className="w-2.5 h-2.5 text-white/20" />
                          <span className="text-[10px] text-white/30">{reminder.people}</span>
                        </div>
                      )}
                    </div>
                  </div>

                  {/* Countdown + dismiss */}
                  <div className="flex items-center gap-2 flex-shrink-0">
                    <span
                      className="text-[10px] font-mono"
                      style={{ color: urgencyColor }}
                    >
                      {formatCountdown(reminder.minutesLeft)}
                    </span>
                    <button
                      onClick={() => dismiss(reminder.id)}
                      className="p-1 rounded-md text-white/0 group-hover:text-white/30 hover:!text-white/60 hover:bg-white/[0.04] transition-all"
                    >
                      <X className="w-3 h-3" />
                    </button>
                  </div>
                </div>
              </motion.div>
            );
          })}
        </AnimatePresence>

        {activeReminders.length === 0 && (
          <div className="py-4 text-center">
            <CheckCircle2 className="w-5 h-5 text-emerald-400/40 mx-auto mb-1.5" />
            <p className="text-[11px] text-white/20">All clear</p>
          </div>
        )}
      </div>
    </motion.div>
  );
}
