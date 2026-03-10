const MISSION_FEED_KEY = "jarvis.mission.feed";
const MAX_EVENTS = 120;
const FEED_EVENT = "jarvis:mission-feed";

export type MissionEventCategory =
  | "chat"
  | "voice"
  | "desktop"
  | "browser"
  | "workflow"
  | "reminder"
  | "system";

export type MissionEventStatus = "info" | "success" | "warning" | "error" | "active";

export interface MissionEvent {
  id: string;
  category: MissionEventCategory;
  status: MissionEventStatus;
  title: string;
  description: string;
  timestamp: string;
  source?: string;
  meta?: Record<string, unknown>;
}

function readFeed(): MissionEvent[] {
  if (typeof window === "undefined") {
    return [];
  }
  try {
    const raw = window.localStorage.getItem(MISSION_FEED_KEY);
    if (!raw) {
      return [];
    }
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function writeFeed(events: MissionEvent[]) {
  if (typeof window === "undefined") {
    return;
  }
  window.localStorage.setItem(MISSION_FEED_KEY, JSON.stringify(events.slice(0, MAX_EVENTS)));
}

function emit(events: MissionEvent[]) {
  if (typeof window === "undefined") {
    return;
  }
  window.dispatchEvent(new CustomEvent(FEED_EVENT, { detail: events }));
}

export function getMissionFeed() {
  return readFeed();
}

export function recordMissionEvent(input: Omit<MissionEvent, "id" | "timestamp"> & { timestamp?: string; id?: string }) {
  const next: MissionEvent = {
    id: input.id || `mission-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    timestamp: input.timestamp || new Date().toISOString(),
    ...input,
  };
  const current = readFeed();
  const updated = [next, ...current].slice(0, MAX_EVENTS);
  writeFeed(updated);
  emit(updated);
  return next;
}

export function subscribeMissionFeed(callback: (events: MissionEvent[]) => void) {
  if (typeof window === "undefined") {
    return () => undefined;
  }
  const handler = (event: Event) => {
    const customEvent = event as CustomEvent<MissionEvent[]>;
    callback(Array.isArray(customEvent.detail) ? customEvent.detail : readFeed());
  };
  window.addEventListener(FEED_EVENT, handler as EventListener);
  return () => window.removeEventListener(FEED_EVENT, handler as EventListener);
}

export function clearMissionFeed() {
  writeFeed([]);
  emit([]);
}
