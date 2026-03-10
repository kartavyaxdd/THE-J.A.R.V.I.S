import React, { useState } from "react";
import { motion } from "motion/react";
import { Search } from "lucide-react";
import {
  Terminal,
  Bell,
  Globe,
  Mail,
  Brain,
  Timer,
  Zap,
  Clock,
  Bug,
  Compass,
  Camera,
  ArrowRight,
  TerminalSquare,
  Code2,
  Folder,
  GitBranch,
  ToggleRight,
  Layers,
} from "lucide-react";

export const BLOCKS = [
  { type: "log", label: "Log Output", icon: Terminal, color: "#00D4FF", bg: "rgba(0,212,255,0.12)", iconColor: "#00D4FF", desc: "Print to system console", cat: "Output" },
  { type: "notification", label: "Notification", icon: Bell, color: "#FF3B30", bg: "rgba(255,59,48,0.12)", iconColor: "#FF3B30", desc: "Send push notification", cat: "Output" },
  { type: "webhook", label: "Webhook", icon: Globe, color: "#00D4FF", bg: "rgba(0,212,255,0.12)", iconColor: "#00D4FF", desc: "HTTP POST/GET trigger", cat: "Network" },
  { type: "email", label: "Send Mail", icon: Mail, color: "#4ECDC4", bg: "rgba(78,205,196,0.12)", iconColor: "#4ECDC4", desc: "Compose & send email", cat: "Output" },
  { type: "llm", label: "AI Process", icon: Brain, color: "#7C6AEF", bg: "rgba(124,106,239,0.12)", iconColor: "#7C6AEF", desc: "Run intelligence model", cat: "AI" },
  { type: "delay", label: "Wait", icon: Timer, color: "#FF9500", bg: "rgba(255,149,0,0.12)", iconColor: "#FF9500", desc: "Pause execution", cat: "Flow" },
  { type: "run_skill", label: "Run Skill", icon: Layers, color: "#7C6AEF", bg: "rgba(124,106,239,0.12)", iconColor: "#7C6AEF", desc: "Execute automation", cat: "AI" },
  { type: "reminder", label: "Reminder", icon: Clock, color: "#FF9500", bg: "rgba(255,149,0,0.12)", iconColor: "#FF9500", desc: "Time-based reminder", cat: "Output" },
  { type: "browser_scrape", label: "Scrape Data", icon: Bug, color: "#4ECDC4", bg: "rgba(78,205,196,0.12)", iconColor: "#4ECDC4", desc: "Parse website content", cat: "Network" },
  { type: "browser_navigate", label: "Navigate", icon: Compass, color: "#00D4FF", bg: "rgba(0,212,255,0.12)", iconColor: "#00D4FF", desc: "Open URL in browser", cat: "Network" },
  { type: "screenshot", label: "Screenshot", icon: Camera, color: "#00D4FF", bg: "rgba(0,212,255,0.12)", iconColor: "#00D4FF", desc: "Capture screenshot", cat: "Network" },
  { type: "http_request", label: "HTTP Request", icon: ArrowRight, color: "#00D4FF", bg: "rgba(0,212,255,0.12)", iconColor: "#00D4FF", desc: "Custom HTTP call", cat: "Network" },
  { type: "shell_command", label: "Shell Command", icon: TerminalSquare, color: "#4ECDC4", bg: "rgba(78,205,196,0.12)", iconColor: "#4ECDC4", desc: "Execute shell script", cat: "Code" },
  { type: "python_code", label: "Python Script", icon: Code2, color: "#FFCC00", bg: "rgba(255,204,0,0.12)", iconColor: "#FFCC00", desc: "Run Python code", cat: "Code" },
  { type: "file_operation", label: "File Op", icon: Folder, color: "#00D4FF", bg: "rgba(0,212,255,0.12)", iconColor: "#00D4FF", desc: "Read/write files", cat: "Code" },
  { type: "condition", label: "Condition", icon: GitBranch, color: "#4ECDC4", bg: "rgba(78,205,196,0.12)", iconColor: "#4ECDC4", desc: "If/else branching", cat: "Flow" },
  { type: "switch", label: "Switch", icon: ToggleRight, color: "#7C6AEF", bg: "rgba(124,106,239,0.12)", iconColor: "#7C6AEF", desc: "Multi-branch logic", cat: "Flow" },
];

const CATEGORIES = ["All", "Network", "AI", "Code", "Flow", "Output"];

export const Sidebar = () => {
  const [search, setSearch] = useState("");
  const [activeCategory, setActiveCategory] = useState("All");

  const filteredBlocks = BLOCKS.filter((b) => {
    const matchesSearch = !search || b.label.toLowerCase().includes(search.toLowerCase()) || b.desc.toLowerCase().includes(search.toLowerCase());
    const matchesCat = activeCategory === "All" || b.cat === activeCategory;
    return matchesSearch && matchesCat;
  });

  const onDragStart = (
    event: React.DragEvent,
    nodeType: string,
    nodeName: string,
    nodeIcon: string,
    color: string,
    bg: string,
    iconColor: string
  ) => {
    event.dataTransfer.setData("application/reactflow", nodeType);
    event.dataTransfer.setData("nodeName", nodeName);
    event.dataTransfer.setData("nodeIcon", nodeIcon);
    event.dataTransfer.setData("nodeColor", color);
    event.dataTransfer.setData("nodeBg", bg);
    event.dataTransfer.setData("nodeIconColor", iconColor);
    event.dataTransfer.effectAllowed = "move";
  };

  return (
    <aside className="w-[272px] jarvis-glass flex flex-col z-20 overflow-hidden shrink-0">
      {/* Header */}
      <div className="pt-6 pb-3 px-4 border-b border-[rgba(0,212,255,0.06)] sticky top-0 bg-[rgba(8,8,24,0.95)] backdrop-blur-xl z-10">
        <div className="flex items-center justify-between mb-3">
          <h2
            className="text-[#00D4FF] text-[16px] tracking-tight"
            style={{ textShadow: "0 0 10px rgba(0,212,255,0.25)" }}
          >
            Actions
          </h2>
          <span className="text-[11px] text-[rgba(255,255,255,0.25)] font-mono">
            {filteredBlocks.length} items
          </span>
        </div>

        {/* Search */}
        <div className="relative mb-3">
          <Search
            size={14}
            className="absolute left-2.5 top-1/2 -translate-y-1/2 text-[rgba(255,255,255,0.2)]"
          />
          <input
            type="text"
            placeholder="Search actions..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full bg-[rgba(255,255,255,0.04)] border border-[rgba(255,255,255,0.06)] rounded-lg pl-8 pr-3 py-1.5 text-[12px] text-[rgba(255,255,255,0.8)] placeholder:text-[rgba(255,255,255,0.2)] focus:border-[rgba(0,212,255,0.3)] focus:bg-[rgba(0,212,255,0.04)] transition-colors"
          />
        </div>

        {/* Category tabs */}
        <div className="flex gap-1 overflow-x-auto custom-scrollbar pb-1 -mx-1 px-1">
          {CATEGORIES.map((cat) => (
            <button
              key={cat}
              onClick={() => setActiveCategory(cat)}
              className={`text-[11px] px-2.5 py-1 rounded-md whitespace-nowrap transition-all ${
                activeCategory === cat
                  ? "bg-[rgba(0,212,255,0.12)] text-[#00D4FF] border border-[rgba(0,212,255,0.2)]"
                  : "text-[rgba(255,255,255,0.35)] hover:text-[rgba(255,255,255,0.6)] hover:bg-[rgba(255,255,255,0.03)] border border-transparent"
              }`}
            >
              {cat}
            </button>
          ))}
        </div>
      </div>

      {/* Block list */}
      <div className="flex-1 overflow-y-auto custom-scrollbar p-3 space-y-0.5">
        {filteredBlocks.map((block) => {
          const Icon = block.icon;
          return (
            <motion.div
              key={block.type}
              className="group flex items-center gap-3 p-2.5 rounded-xl bg-transparent hover:bg-[rgba(0,212,255,0.04)] cursor-grab active:cursor-grabbing transition-all relative"
              onDragStart={(event) =>
                onDragStart(
                  event,
                  block.type,
                  block.label,
                  block.type,
                  block.color,
                  block.bg,
                  block.iconColor
                )
              }
              draggable
              whileHover={{ x: 2 }}
              whileTap={{ scale: 0.97 }}
              title={block.desc}
            >
              <div
                className="w-[34px] h-[34px] rounded-[9px] flex items-center justify-center shrink-0 transition-all group-hover:scale-105"
                style={{
                  backgroundColor: block.bg,
                  boxShadow: `0 0 10px ${block.color}15`,
                }}
              >
                <Icon size={16} color={block.iconColor} strokeWidth={2.5} />
              </div>

              <div className="flex-1 overflow-hidden">
                <div className="text-[13px] text-[rgba(255,255,255,0.85)] truncate leading-tight group-hover:text-white transition-colors">
                  {block.label}
                </div>
                <div className="text-[11px] text-[rgba(255,255,255,0.3)] truncate leading-tight mt-0.5">
                  {block.desc}
                </div>
              </div>

              {/* Drag indicator */}
              <div className="opacity-0 group-hover:opacity-100 transition-opacity flex flex-col gap-0.5 shrink-0">
                <div className="flex gap-0.5">
                  <div className="w-1 h-1 rounded-full bg-[rgba(255,255,255,0.15)]" />
                  <div className="w-1 h-1 rounded-full bg-[rgba(255,255,255,0.15)]" />
                </div>
                <div className="flex gap-0.5">
                  <div className="w-1 h-1 rounded-full bg-[rgba(255,255,255,0.15)]" />
                  <div className="w-1 h-1 rounded-full bg-[rgba(255,255,255,0.15)]" />
                </div>
                <div className="flex gap-0.5">
                  <div className="w-1 h-1 rounded-full bg-[rgba(255,255,255,0.15)]" />
                  <div className="w-1 h-1 rounded-full bg-[rgba(255,255,255,0.15)]" />
                </div>
              </div>
            </motion.div>
          );
        })}
        {filteredBlocks.length === 0 && (
          <div className="text-center text-[rgba(255,255,255,0.25)] text-[12px] py-8">
            No matching actions
          </div>
        )}
      </div>
    </aside>
  );
};
