import { Outlet, useLocation, useNavigate } from "react-router";
import {
  Activity,
  Network,
  Bell,
  Search,
  Settings,
  ChevronLeft,
  ChevronRight,
  Sparkles,
  Command,
  Gauge,
  MessageCircle,
  Wallet,
  Zap,
  Rocket,
  Clipboard,
  FolderOpen,
  ExternalLink,
  MonitorSmartphone,
} from "lucide-react";
import React, { useState, useEffect } from "react";
import { motion, AnimatePresence } from "motion/react";
import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";
import { getDesktopBridge, isDesktopShell } from "@/lib/desktop";

function cn(...inputs: (string | undefined | null | false)[]) {
  return twMerge(clsx(inputs));
}

export function Layout() {
  const location = useLocation();
  const navigate = useNavigate();
  const [collapsed, setCollapsed] = useState(false);
  const [currentTime, setCurrentTime] = useState(new Date());
  const [searchFocused, setSearchFocused] = useState(false);
  const [commandOpen, setCommandOpen] = useState(false);
  const [commandQuery, setCommandQuery] = useState("");

  useEffect(() => {
    const timer = setInterval(() => setCurrentTime(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  const navItems = [
    { path: "/chat", icon: MessageCircle, label: "Chat", badge: null },
    { path: "/activity", icon: Activity, label: "Activity", badge: null },
    { path: "/monitoring", icon: Gauge, label: "Monitoring", badge: null },
    { path: "/command-center", icon: Rocket, label: "Command Center", badge: isDesktopShell() ? "OS" : null },
    { path: "/finance", icon: Wallet, label: "Finance", badge: null },
    { path: "/workflows", icon: Zap, label: "Workflows", badge: null },
  ];

  const secondaryNav = [
    { path: "/settings", icon: Settings, label: "Settings" },
  ];

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setCommandOpen((prev) => !prev);
      }
      if (event.key === "Escape") {
        setCommandOpen(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    const bridge = getDesktopBridge();
    const dispose = bridge?.onHotkey(() => {
      setCommandOpen(true);
    });
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      dispose?.();
    };
  }, []);

  const commandItems = [
    { id: "nav-chat", label: "Go to Chat", hint: "Conversation hub", run: () => navigate("/chat"), icon: MessageCircle },
    { id: "nav-monitoring", label: "Go to Monitoring", hint: "System stats and soul data", run: () => navigate("/monitoring"), icon: Gauge },
    { id: "nav-command-center", label: "Open Command Center", hint: "Native OS power tools", run: () => navigate("/command-center"), icon: Rocket },
    { id: "nav-workflows", label: "Open Workflows", hint: "Automations and builders", run: () => navigate("/workflows"), icon: Zap },
    { id: "nav-settings", label: "Open Settings", hint: "Configuration surface", run: () => navigate("/settings"), icon: Settings },
    {
      id: "desktop-downloads",
      label: "Open Downloads folder",
      hint: "Native desktop action",
      run: () => void getDesktopBridge()?.getKnownPaths().then((paths) => getDesktopBridge()?.openPath(paths.downloads)),
      icon: FolderOpen,
    },
    {
      id: "desktop-copy-backend",
      label: "Copy backend URL",
      hint: "Native clipboard action",
      run: () => void getDesktopBridge()?.getShellStatus().then((status) => getDesktopBridge()?.copyText(status.backendUrl)),
      icon: Clipboard,
    },
    {
      id: "desktop-browser",
      label: "Open browser",
      hint: "Launch external URL",
      run: () => void getDesktopBridge()?.openExternal("https://www.google.com"),
      icon: ExternalLink,
    },
    {
      id: "desktop-powershell",
      label: "Launch PowerShell",
      hint: "Open a terminal in the repo",
      run: () => void getDesktopBridge()?.launchPreset("powershell"),
      icon: MonitorSmartphone,
    },
  ].filter((item) => isDesktopShell() || !item.id.startsWith("desktop-"));

  const filteredCommands = commandItems.filter((item) => {
    const q = commandQuery.trim().toLowerCase();
    if (!q) {
      return true;
    }
    return item.label.toLowerCase().includes(q) || item.hint.toLowerCase().includes(q);
  });

  return (
    <div className="flex h-screen w-full bg-[#0A0A0F] text-white font-sans overflow-hidden selection:bg-[#00D4FF]/30">
      <AnimatePresence>
        {commandOpen && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="absolute inset-0 z-50 flex items-start justify-center bg-black/45 px-4 pt-24 backdrop-blur-md"
            onClick={() => setCommandOpen(false)}
          >
            <motion.div
              initial={{ y: -18, opacity: 0 }}
              animate={{ y: 0, opacity: 1 }}
              exit={{ y: -18, opacity: 0 }}
              className="w-full max-w-2xl rounded-3xl border border-white/[0.08] bg-[#0A0A0F]/95 p-4 shadow-[0_20px_90px_rgba(0,0,0,0.55)]"
              onClick={(event) => event.stopPropagation()}
            >
              <div className="flex items-center gap-3 rounded-2xl border border-white/[0.06] bg-white/[0.03] px-4 py-3">
                <Search className="h-4 w-4 text-[#00D4FF]/70" />
                <input
                  autoFocus
                  value={commandQuery}
                  onChange={(event) => setCommandQuery(event.target.value)}
                  placeholder="Command Center: navigate, launch, open folders, trigger native actions..."
                  className="w-full bg-transparent text-sm text-white/80 placeholder:text-white/25 focus:outline-none"
                />
                <span className="text-[10px] text-white/20">ESC</span>
              </div>
              <div className="mt-3 max-h-[420px] space-y-2 overflow-auto pr-1">
                {filteredCommands.map((item) => (
                  <button
                    key={item.id}
                    onClick={() => {
                      item.run();
                      setCommandOpen(false);
                      setCommandQuery("");
                    }}
                    className="flex w-full items-center gap-3 rounded-2xl border border-white/[0.05] bg-white/[0.02] px-4 py-3 text-left hover:bg-white/[0.05]"
                  >
                    <item.icon className="h-4 w-4 text-[#4ECDC4]" />
                    <div className="min-w-0 flex-1">
                      <p className="text-sm text-white/72">{item.label}</p>
                      <p className="text-[11px] text-white/28">{item.hint}</p>
                    </div>
                  </button>
                ))}
                {filteredCommands.length === 0 && (
                  <div className="rounded-2xl border border-white/[0.05] bg-white/[0.02] px-4 py-6 text-center text-sm text-white/30">
                    Nothing matched that command.
                  </div>
                )}
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Sidebar */}
      <motion.aside
        animate={{ width: collapsed ? 72 : 240 }}
        transition={{ duration: 0.3, ease: "easeInOut" }}
        className="border-r border-white/[0.04] bg-[#0A0A0F]/80 backdrop-blur-xl flex flex-col relative z-20 flex-shrink-0"
      >
        {/* Subtle gradient line on right edge */}
        <div className="absolute right-0 top-0 w-px h-full bg-gradient-to-b from-[#00D4FF]/20 via-[#7C6AEF]/10 to-transparent" />

        {/* Logo */}
        <div className="h-16 flex items-center px-5 gap-3 flex-shrink-0">
          <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-[#0066FF] to-[#00D4FF] flex items-center justify-center shadow-[0_0_20px_rgba(0,212,255,0.25)] flex-shrink-0">
            <Network className="w-4 h-4 text-white" />
          </div>
          <AnimatePresence>
            {!collapsed && (
              <motion.div
                initial={{ opacity: 0, width: 0 }}
                animate={{ opacity: 1, width: "auto" }}
                exit={{ opacity: 0, width: 0 }}
                transition={{ duration: 0.2 }}
                className="overflow-hidden"
              >
                <span className="text-sm tracking-[0.2em] bg-clip-text text-transparent bg-gradient-to-r from-white to-white/60 whitespace-nowrap">
                  J.A.R.V.I.S
                </span>
              </motion.div>
            )}
          </AnimatePresence>
        </div>

        {/* Primary nav */}
        <nav className="flex-1 px-3 py-3 space-y-1">
          {navItems.map((item) => {
            const isActive = location.pathname.includes(item.path);
            return (
              <button
                key={item.path}
                onClick={() => navigate(item.path)}
                className={cn(
                  "w-full flex items-center gap-3 rounded-xl text-sm transition-all duration-200 group relative text-left",
                  collapsed ? "justify-center px-0 py-2.5" : "px-3 py-2.5",
                  isActive
                    ? "bg-[#0066FF]/8 text-[#00D4FF]"
                    : "text-white/40 hover:text-white/70 hover:bg-white/[0.03]"
                )}
              >
                <item.icon
                  className={cn(
                    "w-[18px] h-[18px] transition-colors flex-shrink-0",
                    isActive ? "text-[#00D4FF]" : "text-white/30 group-hover:text-white/60"
                  )}
                />
                <AnimatePresence>
                  {!collapsed && (
                    <motion.span
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      exit={{ opacity: 0 }}
                      transition={{ duration: 0.15 }}
                      className="whitespace-nowrap"
                    >
                      {item.label}
                    </motion.span>
                  )}
                </AnimatePresence>
                {isActive && (
                  <motion.div
                    layoutId="nav-indicator"
                    className="absolute right-0 top-1/2 -translate-y-1/2 w-[3px] h-5 rounded-l-full bg-[#00D4FF] shadow-[0_0_8px_#00D4FF]"
                  />
                )}
                {item.badge && !collapsed && (
                  <span className="ml-auto text-[10px] bg-red-500/20 text-red-400 px-1.5 py-0.5 rounded-full">
                    {item.badge}
                  </span>
                )}
              </button>
            );
          })}

          {/* Divider */}
          <div className="pt-3 pb-1">
            <div className="h-px bg-white/[0.04]" />
          </div>

          {secondaryNav.map((item) => {
            const isActive = location.pathname.includes(item.path);
            return (
              <button
                key={item.path}
                onClick={() => navigate(item.path)}
                className={cn(
                  "w-full flex items-center gap-3 rounded-xl text-sm transition-all duration-200 group text-left",
                  collapsed ? "justify-center px-0 py-2.5" : "px-3 py-2.5",
                  isActive
                    ? "bg-white/5 text-white/80"
                    : "text-white/30 hover:text-white/50 hover:bg-white/[0.02]"
                )}
              >
                <item.icon className="w-[18px] h-[18px] flex-shrink-0" />
                <AnimatePresence>
                  {!collapsed && (
                    <motion.span
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      exit={{ opacity: 0 }}
                      transition={{ duration: 0.15 }}
                      className="whitespace-nowrap"
                    >
                      {item.label}
                    </motion.span>
                  )}
                </AnimatePresence>
              </button>
            );
          })}
        </nav>

        {/* System Status */}
        <AnimatePresence>
          {!collapsed && (
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="px-4 pb-3"
            >
              <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.04] space-y-2">
                <div className="flex items-center gap-2">
                  <Sparkles className="w-3 h-3 text-[#4ECDC4]" />
                  <span className="text-[10px] text-white/40 uppercase tracking-widest">System</span>
                </div>
                <div className="flex items-center gap-2">
                  <div className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                  <span className="text-[11px] text-white/50">All systems nominal</span>
                </div>
                <div className="text-[10px] text-white/20 font-mono">
                  {currentTime.toLocaleTimeString("en-US", { hour12: false })}
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Collapse toggle */}
        <div className="px-3 pb-3">
          <button
            onClick={() => setCollapsed(!collapsed)}
            className="w-full flex items-center justify-center py-2 rounded-xl text-white/20 hover:text-white/40 hover:bg-white/[0.02] transition-all"
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
        </div>

        {/* User */}
        <div className="p-3 border-t border-white/[0.04] flex-shrink-0">
          <div className={cn(
            "flex items-center gap-3 p-2 rounded-xl hover:bg-white/[0.03] cursor-pointer transition-colors",
            collapsed && "justify-center"
          )}>
            <div className="w-8 h-8 rounded-full bg-gradient-to-br from-[#7C6AEF] to-[#0066FF] flex items-center justify-center flex-shrink-0 shadow-[0_0_10px_rgba(124,106,239,0.2)]">
              <span className="text-[10px] text-white">U</span>
            </div>
            <AnimatePresence>
              {!collapsed && (
                <motion.div
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0 }}
                  className="flex-1 min-w-0"
                >
                  <p className="text-xs text-white/70 truncate">User</p>
                  <p className="text-[10px] text-white/25 truncate">Online</p>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </div>
      </motion.aside>

      {/* Main Content */}
      <main className="flex-1 flex flex-col min-w-0 bg-[#0A0A0F] relative">
        {/* Subtle dot grid */}
        <div
          className="absolute inset-0 pointer-events-none opacity-[0.02]"
          style={{
            backgroundImage: `radial-gradient(circle at 1px 1px, white 0.5px, transparent 0)`,
            backgroundSize: "24px 24px",
          }}
        />

        {/* Header */}
        <header className="h-14 border-b border-white/[0.04] flex items-center justify-between px-6 bg-[#0A0A0F]/90 backdrop-blur-xl z-10 sticky top-0 flex-shrink-0">
          <div className="flex items-center gap-3">
            <h1 className="text-sm text-white/70 tracking-wide">
              {navItems.find((i) => location.pathname.includes(i.path))?.label || "Dashboard"}
            </h1>
          </div>

          <div className="flex items-center gap-3">

            {/* Search */}
            <div className="relative group">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-white/20 z-10" />
              <input
                type="text"
                placeholder="Search..."
                onFocus={() => setSearchFocused(true)}
                onBlur={() => setSearchFocused(false)}
                onClick={() => setCommandOpen(true)}
                className="bg-white/[0.03] border border-white/[0.06] rounded-xl pl-9 pr-8 py-1.5 text-xs text-white placeholder-white/20 focus:outline-none focus:border-[#0066FF]/30 focus:bg-white/[0.05] transition-all w-52"
              />
              <div className="absolute right-2.5 top-1/2 -translate-y-1/2 flex items-center gap-0.5 text-white/15">
                <Command className="w-3 h-3" />
                <span className="text-[10px]">K</span>
              </div>
            </div>

            {/* Notifications */}
            <button className="relative p-2 text-white/30 hover:text-white/60 transition-colors rounded-xl hover:bg-white/[0.03]">
              <Bell className="w-4 h-4" />
              <span className="absolute top-1.5 right-1.5 w-2 h-2 bg-[#00D4FF] rounded-full shadow-[0_0_6px_#00D4FF]" />
            </button>
          </div>
        </header>

        {/* Page Content */}
        <div className="flex-1 overflow-hidden relative z-0">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
