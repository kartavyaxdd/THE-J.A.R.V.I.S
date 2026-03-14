import { Capacitor, registerPlugin, type PluginListenerHandle } from "@capacitor/core";

export interface PhoneCompanionCapabilities {
  canDetectCalls: boolean;
  canDetectVoipCalls?: boolean;
  canShowOverlay: boolean;
  canCaptureMicDuringCall: boolean;
  canCaptureCallAudio: boolean;
  requiresDefaultDialer: boolean;
  supportsFullTranscription: boolean;
  hasPhoneStatePermission?: boolean;
  hasContactsPermission?: boolean;
  hasNotificationPermission?: boolean;
  hasNotificationListenerAccess?: boolean;
  monitoringEnabled?: boolean;
}

export interface NativeCallEvent {
  callId: string;
  provider?: string;
  state: string;
  direction: string;
  callerNumber: string;
  callerLabel: string;
  timestamp: number;
}

type PhoneCompanionPlugin = {
  startMonitoring(): Promise<{ capabilities?: PhoneCompanionCapabilities; event?: NativeCallEvent }>;
  stopMonitoring(): Promise<{ capabilities?: PhoneCompanionCapabilities }>;
  getCapabilities(): Promise<{ capabilities?: PhoneCompanionCapabilities }>;
  requestCompanionPermissions(): Promise<{ capabilities?: PhoneCompanionCapabilities }>;
  requestOverlayPermission(): Promise<{ capabilities?: PhoneCompanionCapabilities }>;
  requestNotificationAccess(): Promise<{ capabilities?: PhoneCompanionCapabilities }>;
  getPendingCallEvent(): Promise<{ hasEvent?: boolean; event?: NativeCallEvent }>;
  clearPendingCallEvent(): Promise<void>;
  startForegroundService(options: { title?: string; status?: string; actionLabel?: string }): Promise<void>;
  updateForegroundService(options: { title?: string; status?: string; actionLabel?: string }): Promise<void>;
  stopForegroundService(): Promise<void>;
  addListener(
    eventName: "call_ringing" | "call_started" | "call_ended" | "capabilities_changed" | "overlay_permission_changed",
    listenerFunc: (data: any) => void,
  ): Promise<PluginListenerHandle>;
};

const PhoneCompanion = registerPlugin<PhoneCompanionPlugin>("PhoneCompanion");

function emptyCapabilities(): PhoneCompanionCapabilities {
  return {
    canDetectCalls: false,
    canDetectVoipCalls: false,
    canShowOverlay: false,
    canCaptureMicDuringCall: false,
    canCaptureCallAudio: false,
    requiresDefaultDialer: true,
    supportsFullTranscription: false,
    hasPhoneStatePermission: false,
    hasContactsPermission: false,
    hasNotificationPermission: false,
    hasNotificationListenerAccess: false,
    monitoringEnabled: false,
  };
}

export function isPhoneCompanionNativeAvailable() {
  return Capacitor.isNativePlatform();
}

export async function startPhoneCompanionMonitoring() {
  if (!isPhoneCompanionNativeAvailable()) {
    return { capabilities: emptyCapabilities() };
  }
  const response = await PhoneCompanion.startMonitoring();
  return {
    capabilities: response?.capabilities || emptyCapabilities(),
    event: response?.event || null,
  };
}

export async function stopPhoneCompanionMonitoring() {
  if (!isPhoneCompanionNativeAvailable()) {
    return { capabilities: emptyCapabilities() };
  }
  const response = await PhoneCompanion.stopMonitoring();
  return { capabilities: response?.capabilities || emptyCapabilities() };
}

export async function getPhoneCompanionCapabilities() {
  if (!isPhoneCompanionNativeAvailable()) {
    return emptyCapabilities();
  }
  const response = await PhoneCompanion.getCapabilities();
  return response?.capabilities || emptyCapabilities();
}

export async function requestPhoneCompanionPermissions() {
  if (!isPhoneCompanionNativeAvailable()) {
    return emptyCapabilities();
  }
  const response = await PhoneCompanion.requestCompanionPermissions();
  return response?.capabilities || emptyCapabilities();
}

export async function requestPhoneCompanionOverlayPermission() {
  if (!isPhoneCompanionNativeAvailable()) {
    return emptyCapabilities();
  }
  const response = await PhoneCompanion.requestOverlayPermission();
  return response?.capabilities || emptyCapabilities();
}

export async function requestPhoneCompanionNotificationAccess() {
  if (!isPhoneCompanionNativeAvailable()) {
    return emptyCapabilities();
  }
  const response = await PhoneCompanion.requestNotificationAccess();
  return response?.capabilities || emptyCapabilities();
}

export async function getPendingPhoneCompanionEvent() {
  if (!isPhoneCompanionNativeAvailable()) {
    return null;
  }
  const response = await PhoneCompanion.getPendingCallEvent();
  return response?.hasEvent ? response.event || null : null;
}

export async function clearPendingPhoneCompanionEvent() {
  if (!isPhoneCompanionNativeAvailable()) {
    return;
  }
  await PhoneCompanion.clearPendingCallEvent();
}

export async function startPhoneCompanionForeground(status: string, title = "JARVIS Companion", actionLabel = "Dismiss") {
  if (!isPhoneCompanionNativeAvailable()) {
    return;
  }
  await PhoneCompanion.startForegroundService({ title, status, actionLabel });
}

export async function updatePhoneCompanionForeground(status: string, title = "JARVIS Companion", actionLabel = "Dismiss") {
  if (!isPhoneCompanionNativeAvailable()) {
    return;
  }
  await PhoneCompanion.updateForegroundService({ title, status, actionLabel });
}

export async function stopPhoneCompanionForeground() {
  if (!isPhoneCompanionNativeAvailable()) {
    return;
  }
  await PhoneCompanion.stopForegroundService();
}

export async function addPhoneCompanionListener(
  eventName: "call_ringing" | "call_started" | "call_ended" | "capabilities_changed" | "overlay_permission_changed",
  listener: (data: any) => void,
) {
  if (!isPhoneCompanionNativeAvailable()) {
    return null;
  }
  return PhoneCompanion.addListener(eventName, listener);
}
