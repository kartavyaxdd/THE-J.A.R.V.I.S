import { Outlet, NavLink, useLocation } from "react-router";
import {
  LayoutDashboard, MessageSquare, Mic, Activity, Monitor,
  Globe, Workflow, Code2, Puzzle, Brain, DollarSign, Settings, PhoneIncoming,
  MoreHorizontal, X
} from "lucide-react";
import { useState } from "react";

const mainTabs = [
  { to: "/", icon: LayoutDashboard, label: "Home" },
  { to: "/chat", icon: MessageSquare, label: "Chat" },
  { to: "/voice", icon: Mic, label: "Voice" },
  { to: "/activity", icon: Activity, label: "Activity" },
  { to: "/more", icon: MoreHorizontal, label: "More" },
];

const moreItems = [
  { to: "/companion", icon: PhoneIncoming, label: "Companion" },
  { to: "/desktop", icon: Monitor, label: "Desktop" },
  { to: "/browser", icon: Globe, label: "Browser" },
  { to: "/workflows", icon: Workflow, label: "Workflows" },
  { to: "/developer", icon: Code2, label: "Developer" },
  { to: "/integrations", icon: Puzzle, label: "Integrations" },
  { to: "/memory", icon: Brain, label: "Memory" },
  { to: "/finance", icon: DollarSign, label: "Finance" },
  { to: "/settings", icon: Settings, label: "Settings" },
];

export function AppShell() {
  const [showMore, setShowMore] = useState(false);
  const location = useLocation();
  const isMoreActive = moreItems.some((item) => location.pathname === item.to);

  return (
    <div className="h-screen w-screen flex flex-col bg-[#0a0a0f] overflow-hidden relative">
      {/* Main content */}
      <main className="flex-1 overflow-y-auto overflow-x-hidden pb-[72px]">
        <Outlet />
      </main>

      {/* More menu overlay */}
      {showMore && (
        <>
          <div className="absolute inset-0 bg-black/60 z-40" onClick={() => setShowMore(false)} />
          <div className="absolute bottom-[72px] left-0 right-0 z-50 bg-[#12121a] border-t border-[rgba(255,255,255,0.06)] rounded-t-2xl p-4 pb-2">
            <div className="flex items-center justify-between mb-3 px-1">
              <span className="text-sm text-white" style={{ fontWeight: 500 }}>More</span>
              <button onClick={() => setShowMore(false)} className="p-1 text-[#6b6b80]">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="grid grid-cols-4 gap-1">
              {moreItems.map(({ to, icon: Icon, label }) => (
                <NavLink
                  key={to}
                  to={to}
                  onClick={() => setShowMore(false)}
                  className={({ isActive }) =>
                    `flex flex-col items-center gap-1.5 py-3 px-1 rounded-xl transition-colors ${
                      isActive
                        ? "bg-[rgba(0,212,255,0.08)] text-[#00d4ff]"
                        : "text-[#6b6b80] active:bg-[rgba(255,255,255,0.04)]"
                    }`
                  }
                >
                  <Icon className="w-5 h-5" />
                  <span className="text-[10px]">{label}</span>
                </NavLink>
              ))}
            </div>
          </div>
        </>
      )}

      {/* Bottom tab bar */}
      <nav className="fixed bottom-0 left-0 right-0 z-50 h-[72px] bg-[#0a0a0f]/95 backdrop-blur-xl border-t border-[rgba(255,255,255,0.06)] flex items-start pt-2 px-2 safe-area-bottom">
        {mainTabs.map(({ to, icon: Icon, label }) => {
          if (to === "/more") {
            return (
              <button
                key="more"
                onClick={() => setShowMore(!showMore)}
                className={`flex-1 flex flex-col items-center gap-1 py-1.5 transition-colors ${
                  isMoreActive || showMore ? "text-[#00d4ff]" : "text-[#4a4a5e]"
                }`}
              >
                <Icon className="w-5 h-5" />
                <span className="text-[10px]">{label}</span>
              </button>
            );
          }
          return (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                `flex-1 flex flex-col items-center gap-1 py-1.5 transition-colors ${
                  isActive ? "text-[#00d4ff]" : "text-[#4a4a5e]"
                }`
              }
            >
              <Icon className="w-5 h-5" />
              <span className="text-[10px]">{label}</span>
            </NavLink>
          );
        })}
      </nav>
    </div>
  );
}
