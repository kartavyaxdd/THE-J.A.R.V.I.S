import type { ComponentType } from "react";
import { createBrowserRouter } from "react-router";
import { AppShell } from "./components/jarvis/AppShell";

function lazyPage(importPage: () => Promise<Record<string, unknown>>, exportName: string) {
  return async () => {
    const page = await importPage();
    return { Component: page[exportName] as ComponentType };
  };
}

export const router = createBrowserRouter([
  {
    path: "/",
    Component: AppShell,
    children: [
      { index: true, lazy: lazyPage(() => import("./pages/Dashboard"), "Dashboard") },
      { path: "chat", lazy: lazyPage(() => import("./pages/Chat"), "Chat") },
      { path: "voice", lazy: lazyPage(() => import("./pages/Voice"), "Voice") },
      { path: "companion", lazy: lazyPage(() => import("./pages/PhoneCompanion"), "PhoneCompanion") },
      { path: "activity", lazy: lazyPage(() => import("./pages/ActivityFeed"), "ActivityFeed") },
      { path: "desktop", lazy: lazyPage(() => import("./pages/DesktopRemote"), "DesktopRemote") },
      { path: "browser", lazy: lazyPage(() => import("./pages/BrowserAutomation"), "BrowserAutomation") },
      { path: "workflows", lazy: lazyPage(() => import("./pages/Workflows"), "WorkflowsPage") },
      { path: "developer", lazy: lazyPage(() => import("./pages/Developer"), "Developer") },
      { path: "integrations", lazy: lazyPage(() => import("./pages/Integrations"), "Integrations") },
      { path: "memory", lazy: lazyPage(() => import("./pages/Memory"), "Memory") },
      { path: "finance", lazy: lazyPage(() => import("./pages/Finance"), "Finance") },
      { path: "settings", lazy: lazyPage(() => import("./pages/SettingsPage"), "SettingsPage") },
    ],
  },
]);
