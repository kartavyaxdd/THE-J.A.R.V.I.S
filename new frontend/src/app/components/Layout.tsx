import React, { useEffect, useMemo, useState } from "react";
import { Outlet, useLocation, useNavigate } from "react-router";
import { AnimatePresence, motion } from "motion/react";
import { useTheme } from "next-themes";
import {
  Activity,
  Bell,
  Clipboard,
  Command,
  Gauge,
  MessageCircle,
  MoonStar,
  Network,
  Search,
  Settings,
  Sparkles,
  SunMedium,
  Wallet,
  Workflow,
  Users,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";

function cn(...inputs: (string | undefined | null | false)[]) {
  return twMerge(clsx(inputs));
}

export function Layout() {
  const location = useLocation();
  const navigate = useNavigate();
  const { resolvedTheme, setTheme } = useTheme();
  const [mounted, setMounted] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [currentTime, setCurrentTime] = useState(new Date());
  const [commandOpen, setCommandOpen] = useState(false);
  const [commandQuery, setCommandQuery] = useState("");

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    const timer = setInterval(() => setCurrentTime(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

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
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const navItems = useMemo(
    () => [
      { path: "/chat", icon: MessageCircle, label: "Chat", hint: "Conversation hub" },
      { path: "/activity", icon: Activity, label: "Activity", hint: "Live status and memory" },
      { path: "/people", icon: Users, label: "People", hint: "Relationship memory and briefs" },
      { path: "/monitoring", icon: Gauge, label: "Monitoring", hint: "Soul, usage, systems" },
      { path: "/finance", icon: Wallet, label: "Finance", hint: "Budgets and expenses" },
      { path: "/workflows", icon: Workflow, label: "Workflows", hint: "Automations and builders" },
    ],
    [],
  );

  const secondaryNav = useMemo(
    () => [{ path: "/settings", icon: Settings, label: "Settings", hint: "Preferences and devices" }],
    [],
  );

  const commandItems = useMemo(
    () => [
      { id: "nav-chat", label: "Go to Chat", hint: "Conversation hub", run: () => navigate("/chat"), icon: MessageCircle },
      { id: "nav-activity", label: "Go to Activity", hint: "Logs and quick commands", run: () => navigate("/activity"), icon: Activity },
      { id: "nav-people", label: "Open People", hint: "Contact memory and social briefs", run: () => navigate("/people"), icon: Users },
      { id: "nav-monitoring", label: "Go to Monitoring", hint: "System and soul state", run: () => navigate("/monitoring"), icon: Gauge },
      { id: "nav-workflows", label: "Open Workflows", hint: "Automation surface", run: () => navigate("/workflows"), icon: Workflow },
      { id: "nav-finance", label: "Open Finance", hint: "Budget tracking", run: () => navigate("/finance"), icon: Wallet },
      { id: "nav-settings", label: "Open Settings", hint: "Configuration", run: () => navigate("/settings"), icon: Settings },
      {
        id: "copy-page-url",
        label: "Copy current page URL",
        hint: "Quick share action",
        run: () => void navigator.clipboard.writeText(window.location.href),
        icon: Clipboard,
      },
    ],
    [navigate],
  );

  const filteredCommands = commandItems.filter((item) => {
    const query = commandQuery.trim().toLowerCase();
    if (!query) {
      return true;
    }
    return item.label.toLowerCase().includes(query) || item.hint.toLowerCase().includes(query);
  });

  const currentPageLabel =
    [...navItems, ...secondaryNav].find((item) => location.pathname.startsWith(item.path))?.label ?? "Dashboard";

  const currentPageHint =
    [...navItems, ...secondaryNav].find((item) => location.pathname.startsWith(item.path))?.hint ??
    "Personal operating system";

  const isDark = mounted ? resolvedTheme === "dark" : false;

  return (
    <div className="jarvis-shell flex h-screen w-full overflow-hidden">
      <AnimatePresence>
        {commandOpen && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="jarvis-modal-backdrop absolute inset-0 z-50 flex items-start justify-center px-4 pt-24"
            onClick={() => setCommandOpen(false)}
          >
            <motion.div
              initial={{ y: -18, opacity: 0 }}
              animate={{ y: 0, opacity: 1 }}
              exit={{ y: -18, opacity: 0 }}
              className="jarvis-command-surface p-4"
              onClick={(event) => event.stopPropagation()}
            >
              <div className="jarvis-search px-4 py-3">
                <Search className="h-4 w-4" />
                <input
                  autoFocus
                  value={commandQuery}
                  onChange={(event) => setCommandQuery(event.target.value)}
                  placeholder="Search routes, launch areas, copy context..."
                  className="w-full bg-transparent text-sm text-[color:var(--app-text)] placeholder:text-[color:var(--app-text-faint)] focus:outline-none"
                />
                <span className="text-[10px] jarvis-faint">ESC</span>
              </div>
              <div className="jarvis-scroll mt-3 max-h-[420px] space-y-2 overflow-auto pr-1">
                {filteredCommands.map((item) => (
                  <button
                    key={item.id}
                    onClick={() => {
                      item.run();
                      setCommandOpen(false);
                      setCommandQuery("");
                    }}
                    className="jarvis-command-item flex w-full items-center gap-3 px-4 py-3 text-left"
                  >
                    <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-[color:var(--app-accent-soft)] text-[color:var(--app-accent)]">
                      <item.icon className="h-4 w-4" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm text-[color:var(--app-text)]">{item.label}</p>
                      <p className="text-[11px] jarvis-faint">{item.hint}</p>
                    </div>
                  </button>
                ))}
                {filteredCommands.length === 0 && (
                  <div className="jarvis-surface-quiet rounded-[1.1rem] px-4 py-6 text-center text-sm jarvis-muted">
                    Nothing matched that command.
                  </div>
                )}
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      <motion.aside
        animate={{ width: collapsed ? 84 : 272 }}
        transition={{ duration: 0.28, ease: "easeInOut" }}
        className="jarvis-sidebar relative z-20 flex h-full flex-shrink-0 flex-col"
      >
        <div className="flex h-18 items-center gap-3 px-5 pt-5">
          <div className="flex h-11 w-11 items-center justify-center rounded-[1.1rem] border border-[color:var(--app-border)] bg-[color:var(--app-surface-strong)] shadow-[var(--app-shadow-sm)]">
            <Network className="h-5 w-5 text-[color:var(--app-accent)]" />
          </div>
          <AnimatePresence>
            {!collapsed && (
              <motion.div
                initial={{ opacity: 0, width: 0 }}
                animate={{ opacity: 1, width: "auto" }}
                exit={{ opacity: 0, width: 0 }}
                className="overflow-hidden"
              >
                <p className="jarvis-page-kicker">Personal OS</p>
                <p className="text-sm font-semibold tracking-[0.22em] text-[color:var(--app-text)]">J.A.R.V.I.S</p>
              </motion.div>
            )}
          </AnimatePresence>
        </div>

        <div className="px-4 pt-5">
          {!collapsed && (
            <div className="jarvis-surface-quiet rounded-[1.2rem] px-4 py-3">
              <p className="jarvis-page-kicker">System</p>
              <div className="mt-2 flex items-center gap-2">
                <span className="h-2 w-2 rounded-full bg-[color:var(--app-success)]" />
                <span className="text-sm text-[color:var(--app-text)]">All systems nominal</span>
              </div>
              <p className="mt-1 text-[11px] jarvis-faint jarvis-mono">
                {currentTime.toLocaleTimeString("en-US", { hour12: false })}
              </p>
            </div>
          )}
        </div>

        <nav className="flex-1 px-4 py-5">
          <div className="space-y-1.5">
            {navItems.map((item) => {
              const isActive = location.pathname.startsWith(item.path);
              return (
                <button
                  key={item.path}
                  onClick={() => navigate(item.path)}
                  className={cn(
                    "jarvis-sidebar-item",
                    isActive && "active",
                    collapsed ? "justify-center px-0 py-3" : "px-4 py-3",
                  )}
                  title={collapsed ? item.label : undefined}
                >
                  <item.icon className="h-[18px] w-[18px] flex-shrink-0" />
                  <AnimatePresence>
                    {!collapsed && (
                      <motion.div
                        initial={{ opacity: 0, width: 0 }}
                        animate={{ opacity: 1, width: "auto" }}
                        exit={{ opacity: 0, width: 0 }}
                        className="min-w-0 overflow-hidden text-left"
                      >
                        <p className="truncate text-sm">{item.label}</p>
                        <p className="truncate text-[11px] jarvis-faint">{item.hint}</p>
                      </motion.div>
                    )}
                  </AnimatePresence>
                </button>
              );
            })}
          </div>

          <div className="my-5 border-t border-[color:var(--app-border)]" />

          <div className="space-y-1.5">
            {secondaryNav.map((item) => {
              const isActive = location.pathname.startsWith(item.path);
              return (
                <button
                  key={item.path}
                  onClick={() => navigate(item.path)}
                  className={cn(
                    "jarvis-sidebar-item",
                    isActive && "active",
                    collapsed ? "justify-center px-0 py-3" : "px-4 py-3",
                  )}
                  title={collapsed ? item.label : undefined}
                >
                  <item.icon className="h-[18px] w-[18px] flex-shrink-0" />
                  <AnimatePresence>
                    {!collapsed && (
                      <motion.div
                        initial={{ opacity: 0, width: 0 }}
                        animate={{ opacity: 1, width: "auto" }}
                        exit={{ opacity: 0, width: 0 }}
                        className="min-w-0 overflow-hidden text-left"
                      >
                        <p className="truncate text-sm">{item.label}</p>
                        <p className="truncate text-[11px] jarvis-faint">{item.hint}</p>
                      </motion.div>
                    )}
                  </AnimatePresence>
                </button>
              );
            })}
          </div>
        </nav>

        <div className="mt-auto px-4 pb-4">
          <div className={cn("jarvis-surface-quiet rounded-[1.2rem] p-3", collapsed && "p-2")}>
            <div className={cn("flex items-center gap-3", collapsed && "justify-center")}>
              <div className="flex h-10 w-10 items-center justify-center rounded-full bg-[color:var(--app-accent-soft)] text-sm font-semibold text-[color:var(--app-accent)]">
                U
              </div>
              {!collapsed && (
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm text-[color:var(--app-text)]">User</p>
                  <p className="truncate text-[11px] jarvis-faint">Online</p>
                </div>
              )}
            </div>
            <button
              onClick={() => setCollapsed((prev) => !prev)}
              className="jarvis-button-ghost mt-3 flex w-full items-center justify-center gap-2 rounded-full py-2 text-xs"
            >
              {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
              {!collapsed && "Collapse"}
            </button>
          </div>
        </div>
      </motion.aside>

      <main className="relative z-10 flex min-w-0 flex-1 flex-col">
        <header className="jarvis-topbar sticky top-0 z-10 flex h-18 items-center justify-between gap-4 px-6">
          <div>
            <p className="jarvis-page-kicker">Workspace</p>
            <div className="flex items-center gap-3">
              <h1 className="text-lg text-[color:var(--app-text)]">{currentPageLabel}</h1>
              <span className="hidden text-sm jarvis-muted sm:inline">{currentPageHint}</span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => setCommandOpen(true)}
              className="jarvis-search hidden px-4 py-2 text-sm md:flex md:min-w-[18rem]"
            >
              <Search className="h-4 w-4" />
              <span className="flex-1 text-left jarvis-muted">Search or jump anywhere...</span>
              <span className="jarvis-pill accent text-[10px]">
                <Command className="h-3 w-3" />
                K
              </span>
            </button>

            <button
              onClick={() => setTheme(isDark ? "light" : "dark")}
              className="jarvis-icon-button h-11 w-11 rounded-full border border-[color:var(--app-border)] bg-[color:var(--app-field)]"
              title={isDark ? "Switch to light mode" : "Switch to dark mode"}
            >
              {isDark ? <SunMedium className="h-4 w-4" /> : <MoonStar className="h-4 w-4" />}
            </button>

            <button className="jarvis-icon-button h-11 w-11 rounded-full border border-[color:var(--app-border)] bg-[color:var(--app-field)]">
              <Bell className="h-4 w-4" />
            </button>
          </div>
        </header>

        <div className="relative flex-1 overflow-hidden">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
