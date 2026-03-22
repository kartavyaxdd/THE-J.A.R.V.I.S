import { Capacitor, registerPlugin, type PluginListenerHandle } from "@capacitor/core";

export type AssistantClientState =
  | "idle"
  | "armed"
  | "connecting"
  | "wake"
  | "listening"
  | "processing"
  | "thinking_fast"
  | "speaking"
  | "acting"
  | "interrupted"
  | "suspended"
  | "error"
  | "ended";

export interface AssistantCapabilities {
  configured: boolean;
  serviceActive: boolean;
  hasMicrophonePermission: boolean;
  hasNotificationPermission: boolean;
  canShowOverlay: boolean;
  ignoresBatteryOptimizations: boolean;
  supportsQuickTile: boolean;
  supportsShareTarget: boolean;
  supportsDefaultAssistEntry: boolean;
}

export interface AssistantTelemetry {
  queueDepth: number;
  muted: boolean;
  lastPlaybackStartedAt: string;
  lastPlaybackEndedAt: string;
  lastError: string;
  audioRoute: string;
  networkAvailable?: boolean;
}

export interface AssistantPendingConfirmation {
  action: string;
  title: string;
  description: string;
  routeHint: string;
  createdAt: string;
}

export interface AssistantLaunchReadiness {
  summary: string;
  quickStartAvailable: boolean;
  everywhereReady: boolean;
  preferredEntryAction: string;
  experienceLevel?: "setup_required" | "voice_ready" | "everywhere_ready" | string;
  entrySurfaceLabel?: string;
  hardBlockers: string[];
  softBlockers: string[];
  blockers: string[];
  setupSteps?: string[];
}

export interface AssistantAuditItem {
  timestamp: string;
  category: string;
  status: string;
  title: string;
  detail: string;
}

export interface AssistantSnapshot {
  configured: boolean;
  serviceActive: boolean;
  connected: boolean;
  overlayVisible?: boolean;
  state: AssistantClientState;
  status: string;
  sessionId: string;
  wakeWord: string;
  partialTranscript: string;
  finalTranscript: string;
  responseText: string;
  lastError: string;
  updatedAt: string;
  telemetry: AssistantTelemetry;
  capabilities: AssistantCapabilities;
  pendingConfirmation?: AssistantPendingConfirmation | null;
  launchReadiness?: AssistantLaunchReadiness;
}

export interface AssistantLaunchContext {
  launchId?: string;
  route: string;
  targetRoute?: string;
  reason: string;
  source?: string;
  sharedText: string;
  assistantAction?: string;
  deliveryState?: string;
  createdAt?: string;
  expiresAt?: string;
  timestamp: number;
}

type AssistantPlugin = {
  configureAssistant(options: { apiBaseUrl: string; deviceId: string; deviceName?: string }): Promise<AssistantSnapshot>;
  requestAssistantPermissions(): Promise<AssistantSnapshot>;
  requestOverlayPermission(options?: { showAfterGrant?: boolean }): Promise<AssistantSnapshot>;
  requestBatteryOptimizationSettings(): Promise<AssistantSnapshot>;
  requestNotificationSettings(): Promise<AssistantSnapshot>;
  requestDefaultAssistantSettings(): Promise<AssistantSnapshot>;
  getAssistantState(): Promise<AssistantSnapshot>;
  getPendingLaunchContext(): Promise<{ hasLaunchContext?: boolean; launchContext?: AssistantLaunchContext }>;
  consumePendingLaunchContext(): Promise<{ hasLaunchContext?: boolean; launchContext?: AssistantLaunchContext }>;
  clearPendingLaunchContext(): Promise<void>;
  startAssistant(): Promise<AssistantSnapshot>;
  stopAssistant(): Promise<AssistantSnapshot>;
  summonAssistant(options?: { mode?: string }): Promise<AssistantSnapshot>;
  dismissAssistant(): Promise<AssistantSnapshot>;
  startVoiceSession(): Promise<AssistantSnapshot>;
  stopVoiceSession(): Promise<AssistantSnapshot>;
  interruptVoice(): Promise<AssistantSnapshot>;
  setMuted(options: { muted: boolean }): Promise<AssistantSnapshot>;
  getCapabilityMatrix(): Promise<Record<string, unknown>>;
  getAuditTrail(options?: { limit?: number }): Promise<{ items?: AssistantAuditItem[] }>;
  executeAction(options: { action: string; payload?: Record<string, unknown> }): Promise<Record<string, unknown>>;
  confirmPendingAction(): Promise<Record<string, unknown>>;
  rejectPendingAction(): Promise<Record<string, unknown>>;
  addListener(
    eventName: "assistant_state" | "launch_context",
    listenerFunc: (data: any) => void,
  ): Promise<PluginListenerHandle>;
};

const JarvisAssistant = registerPlugin<AssistantPlugin>("JarvisAssistant");

function emptySnapshot(): AssistantSnapshot {
  return {
    configured: false,
    serviceActive: false,
    connected: false,
    overlayVisible: false,
    state: "idle",
    status: "idle",
    sessionId: "",
    wakeWord: "jarvis",
    partialTranscript: "",
    finalTranscript: "",
    responseText: "",
    lastError: "",
    updatedAt: "",
    telemetry: {
      queueDepth: 0,
      muted: false,
      lastPlaybackStartedAt: "",
      lastPlaybackEndedAt: "",
      lastError: "",
      audioRoute: "",
      networkAvailable: true,
    },
    capabilities: {
      configured: false,
      serviceActive: false,
      hasMicrophonePermission: false,
      hasNotificationPermission: false,
      canShowOverlay: false,
      ignoresBatteryOptimizations: false,
      supportsQuickTile: false,
      supportsShareTarget: false,
      supportsDefaultAssistEntry: false,
    },
    pendingConfirmation: null,
    launchReadiness: {
      summary: "Assistant standby",
      quickStartAvailable: false,
      everywhereReady: false,
      preferredEntryAction: "open_settings",
      hardBlockers: ["backend", "microphone", "notifications"],
      softBlockers: ["overlay", "battery", "default_assistant"],
      blockers: ["backend", "microphone", "notifications", "overlay", "battery", "default_assistant"],
    },
  };
}

export function isAssistantNativeAvailable() {
  return Capacitor.isNativePlatform();
}

export async function configureAssistantNative(apiBaseUrl: string, deviceId: string, deviceName = "Jarvis Android Frontend") {
  if (!isAssistantNativeAvailable()) {
    return emptySnapshot();
  }
  return JarvisAssistant.configureAssistant({ apiBaseUrl, deviceId, deviceName });
}

export async function requestAssistantPermissions() {
  if (!isAssistantNativeAvailable()) {
    return emptySnapshot();
  }
  return JarvisAssistant.requestAssistantPermissions();
}

export async function requestAssistantOverlayPermission(showAfterGrant = false) {
  if (!isAssistantNativeAvailable()) {
    return emptySnapshot();
  }
  return JarvisAssistant.requestOverlayPermission({ showAfterGrant });
}

export async function requestAssistantBatterySettings() {
  if (!isAssistantNativeAvailable()) {
    return emptySnapshot();
  }
  return JarvisAssistant.requestBatteryOptimizationSettings();
}

export async function requestAssistantNotificationSettings() {
  if (!isAssistantNativeAvailable()) {
    return emptySnapshot();
  }
  return JarvisAssistant.requestNotificationSettings();
}

export async function requestDefaultAssistantSettings() {
  if (!isAssistantNativeAvailable()) {
    return emptySnapshot();
  }
  return JarvisAssistant.requestDefaultAssistantSettings();
}

export async function getAssistantState() {
  if (!isAssistantNativeAvailable()) {
    return emptySnapshot();
  }
  return JarvisAssistant.getAssistantState();
}

export async function getPendingAssistantLaunchContext() {
  if (!isAssistantNativeAvailable()) {
    return null;
  }
  const response = await JarvisAssistant.getPendingLaunchContext();
  return response?.hasLaunchContext ? response.launchContext || null : null;
}

export async function consumePendingAssistantLaunchContext() {
  if (!isAssistantNativeAvailable()) {
    return null;
  }
  const response = await JarvisAssistant.consumePendingLaunchContext();
  return response?.hasLaunchContext ? response.launchContext || null : null;
}

export async function clearPendingAssistantLaunchContext() {
  if (!isAssistantNativeAvailable()) {
    return;
  }
  await JarvisAssistant.clearPendingLaunchContext();
}

export async function startAssistant() {
  if (!isAssistantNativeAvailable()) {
    return emptySnapshot();
  }
  return JarvisAssistant.startAssistant();
}

export async function stopAssistant() {
  if (!isAssistantNativeAvailable()) {
    return emptySnapshot();
  }
  return JarvisAssistant.stopAssistant();
}

export async function dismissAssistant() {
  if (!isAssistantNativeAvailable()) {
    return emptySnapshot();
  }
  return JarvisAssistant.dismissAssistant();
}

export async function summonAssistant(mode = "voice") {
  if (!isAssistantNativeAvailable()) {
    return emptySnapshot();
  }
  return JarvisAssistant.summonAssistant({ mode });
}

export async function startAssistantVoiceSession() {
  if (!isAssistantNativeAvailable()) {
    return emptySnapshot();
  }
  return JarvisAssistant.startVoiceSession();
}

export async function stopAssistantVoiceSession() {
  if (!isAssistantNativeAvailable()) {
    return emptySnapshot();
  }
  return JarvisAssistant.stopVoiceSession();
}

export async function interruptAssistantVoice() {
  if (!isAssistantNativeAvailable()) {
    return emptySnapshot();
  }
  return JarvisAssistant.interruptVoice();
}

export async function setAssistantMuted(muted: boolean) {
  if (!isAssistantNativeAvailable()) {
    return emptySnapshot();
  }
  return JarvisAssistant.setMuted({ muted });
}

export async function getAssistantCapabilityMatrix() {
  if (!isAssistantNativeAvailable()) {
    return {};
  }
  return JarvisAssistant.getCapabilityMatrix();
}

export async function getAssistantAuditTrail(limit = 12) {
  if (!isAssistantNativeAvailable()) {
    return [];
  }
  const response = await JarvisAssistant.getAuditTrail({ limit });
  return response?.items || [];
}

export async function executeAssistantAction(action: string, payload?: Record<string, unknown>) {
  if (!isAssistantNativeAvailable()) {
    return { status: "unsupported", action };
  }
  return JarvisAssistant.executeAction({ action, payload });
}

export async function confirmAssistantPendingAction() {
  if (!isAssistantNativeAvailable()) {
    return { status: "unsupported" };
  }
  return JarvisAssistant.confirmPendingAction();
}

export async function rejectAssistantPendingAction() {
  if (!isAssistantNativeAvailable()) {
    return { status: "unsupported" };
  }
  return JarvisAssistant.rejectPendingAction();
}

export async function addAssistantListener(
  eventName: "assistant_state" | "launch_context",
  listener: (data: any) => void,
) {
  if (!isAssistantNativeAvailable()) {
    return null;
  }
  return JarvisAssistant.addListener(eventName, listener);
}
