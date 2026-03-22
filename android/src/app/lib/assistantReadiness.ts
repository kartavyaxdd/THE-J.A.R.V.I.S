import type { AssistantSnapshot } from "./assistantNative";

export type AssistantReadinessAction =
  | "permissions"
  | "notifications"
  | "overlay"
  | "battery"
  | "default_assistant"
  | "refresh";

export interface AssistantReadinessStep {
  key: string;
  severity: "hard" | "soft";
  title: string;
  description: string;
  cta: string;
  action: AssistantReadinessAction;
}

export interface AssistantRuntimeAlert {
  tone: "warning" | "error" | "info";
  title: string;
  description: string;
}

export interface AssistantEntrySurface {
  key: string;
  title: string;
  status: string;
  detail: string;
  ok: boolean;
}

const BLOCKER_COPY: Record<string, Omit<AssistantReadinessStep, "severity">> = {
  backend: {
    key: "backend",
    title: "Backend is not configured",
    description: "Jarvis cannot launch real assistant sessions until this phone points at a reachable backend.",
    cta: "Review backend",
    action: "refresh",
  },
  microphone: {
    key: "microphone",
    title: "Microphone access is missing",
    description: "Native voice cannot start until microphone access is granted on this phone.",
    cta: "Grant microphone",
    action: "permissions",
  },
  notifications: {
    key: "notifications",
    title: "Foreground notifications are blocked",
    description: "Jarvis needs notifications for the always-available foreground runtime and quick summon controls.",
    cta: "Open notifications",
    action: "notifications",
  },
  overlay: {
    key: "overlay",
    title: "Overlay summon is blocked",
    description: "Without overlay permission, Jarvis can talk but cannot float above other apps for the fastest summon path.",
    cta: "Enable overlay",
    action: "overlay",
  },
  battery: {
    key: "battery",
    title: "Battery optimization can kill Jarvis",
    description: "This phone may suspend the assistant service in the background until battery optimization is relaxed.",
    cta: "Open battery",
    action: "battery",
  },
  default_assistant: {
    key: "default_assistant",
    title: "Default assistant entry is not configured",
    description: "Jarvis works, but Android still treats it as a manual app instead of your default assistant entry point.",
    cta: "Open default apps",
    action: "default_assistant",
  },
};

export function getAssistantReadinessSteps(snapshot: AssistantSnapshot | null): AssistantReadinessStep[] {
  if (!snapshot) {
    return [];
  }
  const launchReadiness = snapshot.launchReadiness;
  const hardBlockers = new Set(launchReadiness?.hardBlockers || []);
  const ordered = launchReadiness?.setupSteps || launchReadiness?.blockers || [];

  return ordered
    .map((key) => {
      const entry = BLOCKER_COPY[key];
      if (!entry) {
        return null;
      }
      return {
        ...entry,
        severity: hardBlockers.has(key) ? "hard" : "soft",
      };
    })
    .filter(Boolean) as AssistantReadinessStep[];
}

export function getAssistantRuntimeAlert(snapshot: AssistantSnapshot | null): AssistantRuntimeAlert | null {
  if (!snapshot) {
    return null;
  }
  if (snapshot.telemetry?.networkAvailable === false) {
    return {
      tone: "warning",
      title: "Jarvis is offline right now",
      description: "The runtime is armed, but this phone has no usable network route to the backend at the moment.",
    };
  }
  if (snapshot.state === "suspended") {
    return {
      tone: "warning",
      title: "Assistant is suspended",
      description: "Audio focus, connectivity, or system conditions interrupted the live runtime. Refresh or summon again if it does not recover.",
    };
  }
  if (snapshot.state === "error" || snapshot.lastError || snapshot.telemetry?.lastError) {
    return {
      tone: "error",
      title: "Assistant needs attention",
      description: snapshot.lastError || snapshot.telemetry?.lastError || "The native runtime reported an error.",
    };
  }
  if (!snapshot.serviceActive && snapshot.launchReadiness?.quickStartAvailable) {
    return {
      tone: "info",
      title: "Assistant is ready but not armed",
      description: "Launch setup looks healthy. Start the runtime once if you want foreground summon controls right now.",
    };
  }
  return null;
}

export function getAssistantExperienceLabel(snapshot: AssistantSnapshot | null) {
  if (!snapshot) {
    return "Assistant standby";
  }
  return snapshot.launchReadiness?.entrySurfaceLabel || snapshot.launchReadiness?.summary || "Assistant standby";
}

export function getAssistantEntrySurfaces(snapshot: AssistantSnapshot | null): AssistantEntrySurface[] {
  if (!snapshot) {
    return [];
  }
  return [
    {
      key: "foreground",
      title: "Foreground runtime",
      status: snapshot.connected ? "live" : snapshot.serviceActive ? "armed" : "inactive",
      detail: snapshot.connected
        ? "Jarvis owns the active voice session."
        : snapshot.serviceActive
          ? "The assistant service is armed and can be summoned quickly."
          : "Foreground runtime is stopped until you arm Jarvis again.",
      ok: snapshot.serviceActive,
    },
    {
      key: "overlay",
      title: "Overlay summon",
      status: snapshot.overlayVisible ? "visible" : snapshot.capabilities.canShowOverlay ? "ready" : "blocked",
      detail: snapshot.capabilities.canShowOverlay
        ? "Jarvis can float above other apps for the fastest summon path."
        : "Overlay permission is still missing on this phone.",
      ok: snapshot.capabilities.canShowOverlay,
    },
    {
      key: "quick_tile",
      title: "Quick settings tile",
      status: snapshot.capabilities.supportsQuickTile ? "available" : "unsupported",
      detail: snapshot.capabilities.supportsQuickTile
        ? "You can pin a quick tile for one-swipe summon from Android quick settings."
        : "This Android version does not support assistant quick tiles.",
      ok: snapshot.capabilities.supportsQuickTile,
    },
    {
      key: "share_target",
      title: "Share into Jarvis",
      status: snapshot.capabilities.supportsShareTarget ? "available" : "unsupported",
      detail: snapshot.capabilities.supportsShareTarget
        ? "Other apps can send text or selected content directly into Jarvis chat."
        : "Share target is not available on this build.",
      ok: snapshot.capabilities.supportsShareTarget,
    },
    {
      key: "default_assistant",
      title: "Default assistant entry",
      status: snapshot.capabilities.supportsDefaultAssistEntry ? "configured" : "manual",
      detail: snapshot.capabilities.supportsDefaultAssistEntry
        ? "Android can route assistant-style entry into Jarvis."
        : "Jarvis still works, but Android has not made it your assistant-first entry point yet.",
      ok: snapshot.capabilities.supportsDefaultAssistEntry,
    },
  ];
}
