import React, { useEffect, useRef, useState } from "react";
import {
  TerminalSquare,
  ChevronDown,
  ChevronUp,
  Trash2,
} from "lucide-react";
import { motion, AnimatePresence } from "motion/react";

export const TerminalLog = ({
  logs,
  onClear,
}: {
  logs: {
    time: string;
    msg: string;
    type: "info" | "success" | "error" | "system";
  }[];
  onClear: () => void;
}) => {
  const scrollRef = useRef<HTMLDivElement>(null);
  const [collapsed, setCollapsed] = useState(false);

  useEffect(() => {
    if (scrollRef.current && !collapsed) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [logs, collapsed]);

  const typePrefix: Record<string, string> = {
    info: "INF",
    success: "OK ",
    error: "ERR",
    system: "SYS",
  };

  return (
    <footer
      className={`${
        collapsed ? "h-10" : "h-44"
      } flex flex-col shrink-0 z-20 transition-all duration-300 ease-in-out`}
      style={{
        background: "rgba(5,5,16,0.95)",
        borderTop: "1px solid rgba(0,212,255,0.06)",
      }}
    >
      <div
        className="flex items-center gap-2 px-4 h-10 cursor-pointer hover:bg-[rgba(0,212,255,0.03)] transition-colors"
        onClick={() => setCollapsed(!collapsed)}
      >
        <TerminalSquare
          size={13}
          className="text-[#00D4FF]"
          style={{ filter: "drop-shadow(0 0 4px rgba(0,212,255,0.4))" }}
        />
        <span
          className="text-[11px] text-[#00D4FF] uppercase tracking-widest font-mono"
          style={{ textShadow: "0 0 6px rgba(0,212,255,0.2)" }}
        >
          Console
        </span>
        <span className="text-[10px] text-[rgba(255,255,255,0.2)] font-mono ml-1">
          [{logs.length}]
        </span>

        <div className="ml-auto flex gap-3 items-center">
          {!collapsed && (
            <button
              onClick={(e) => {
                e.stopPropagation();
                onClear();
              }}
              className="text-[rgba(255,255,255,0.2)] hover:text-[#FF3B30] transition-colors p-1"
              title="Clear Console"
            >
              <Trash2 size={13} />
            </button>
          )}
          {collapsed ? (
            <ChevronUp size={14} className="text-[rgba(255,255,255,0.3)]" />
          ) : (
            <ChevronDown
              size={14}
              className="text-[rgba(255,255,255,0.3)]"
            />
          )}
        </div>
      </div>

      <AnimatePresence>
        {!collapsed && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            ref={scrollRef}
            className="flex-1 overflow-y-auto px-4 py-3 custom-scrollbar font-mono text-[11px] leading-relaxed space-y-0.5"
            style={{ background: "rgba(3,3,12,0.6)" }}
          >
            {logs.map((log, i) => {
              let color = "#00D4FF";
              if (log.type === "info") color = "rgba(255,255,255,0.6)";
              if (log.type === "success") color = "#4ECDC4";
              if (log.type === "error") color = "#FF3B30";

              return (
                <div
                  key={i}
                  className="flex gap-2 break-all animate-[fade-in_0.15s_ease-out_forwards]"
                >
                  <span className="text-[rgba(255,255,255,0.15)] shrink-0 select-none w-[60px]">
                    {log.time}
                  </span>
                  <span
                    className="shrink-0 w-7 text-center"
                    style={{
                      color,
                      opacity: 0.7,
                    }}
                  >
                    {typePrefix[log.type]}
                  </span>
                  <span style={{ color }}>{log.msg}</span>
                </div>
              );
            })}
            <div className="flex gap-2 mt-1 items-center">
              <span className="text-[rgba(255,255,255,0.15)] shrink-0 w-[60px]">
                {new Date().toISOString().split("T")[1].slice(0, 8)}
              </span>
              <span className="shrink-0 w-7 text-center text-[#00D4FF] opacity-70">
                &gt;
              </span>
              <span
                className="w-1.5 h-3 bg-[#00D4FF] inline-block animate-pulse"
                style={{
                  boxShadow: "0 0 6px rgba(0,212,255,0.5)",
                  opacity: 0.6,
                }}
              />
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </footer>
  );
};
