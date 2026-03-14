import {
  buildWebSocketUrl,
  getApiBaseUrl,
  jarvisApi,
  type AndroidCompanionSessionResponse,
} from "./jarvis";
import {
  addPhoneCompanionListener,
  clearPendingPhoneCompanionEvent,
  getPendingPhoneCompanionEvent,
  getPhoneCompanionCapabilities,
  requestPhoneCompanionNotificationAccess,
  requestPhoneCompanionOverlayPermission,
  requestPhoneCompanionPermissions,
  startPhoneCompanionForeground,
  startPhoneCompanionMonitoring,
  stopPhoneCompanionForeground,
  type NativeCallEvent,
  type PhoneCompanionCapabilities,
} from "./phoneCompanionNative";

export interface AndroidCompanionSnapshot {
  sessionId: string;
  callId: string;
  connected: boolean;
  monitoring: boolean;
  provider: string;
  callState: string;
  callerLabel: string;
  callerNumber: string;
  callerContext: string;
  capabilities: PhoneCompanionCapabilities;
  transcriptionMode: string;
  liveTranscript: string;
  liveSuggestions: string[];
  suggestionsStatus: string;
  notesDraft: string;
  summaryText: string;
  actionItems: string[];
  summaryStatus: string;
  lastError: string;
}

export interface AndroidCompanionRuntimeCallbacks {
  onSnapshot: (snapshot: AndroidCompanionSnapshot) => void;
  onError?: (message: string) => void;
}

const MAX_NATIVE_EVENT_AGE_MS = 120000;
const NOTES_FLUSH_MS = 900;
const SUGGESTIONS_REFRESH_COOLDOWN_MS = 8000;
const SUGGESTIONS_TRANSCRIPT_DELTA_CHARS = 40;

function getDeviceId() {
  if (typeof window === "undefined") {
    return "jarvis-android";
  }
  return window.localStorage.getItem("jarvis.deviceId") || "jarvis-android";
}

function defaultCapabilities(): PhoneCompanionCapabilities {
  return {
    canDetectCalls: false,
    canShowOverlay: false,
    canCaptureMicDuringCall: false,
    canCaptureCallAudio: false,
    requiresDefaultDialer: true,
    supportsFullTranscription: false,
    hasPhoneStatePermission: false,
    hasContactsPermission: false,
    hasNotificationPermission: false,
    monitoringEnabled: false,
  };
}

function initialSnapshot(): AndroidCompanionSnapshot {
  return {
    sessionId: "",
    callId: "",
    connected: false,
    monitoring: false,
    provider: "cellular",
    callState: "idle",
    callerLabel: "Unknown caller",
    callerNumber: "",
    callerContext: "",
    capabilities: defaultCapabilities(),
    transcriptionMode: "unavailable",
    liveTranscript: "",
    liveSuggestions: [],
    suggestionsStatus: "idle",
    notesDraft: "",
    summaryText: "",
    actionItems: [],
    summaryStatus: "idle",
    lastError: "",
  };
}

function companionSocketUrl(sessionId: string) {
  return buildWebSocketUrl(`${getApiBaseUrl().replace(/\/+$/, "")}/android/companion/ws/${sessionId}`);
}

function isFreshNativeEvent(event: NativeCallEvent | null | undefined) {
  if (!event) {
    return false;
  }
  if (String(event.state || "") === "ended") {
    return true;
  }
  const timestamp = Number(event.timestamp || 0);
  if (!Number.isFinite(timestamp) || timestamp <= 0) {
    return false;
  }
  return (Date.now() - timestamp) <= MAX_NATIVE_EVENT_AGE_MS;
}

export function createAndroidCompanionRuntime(callbacks: AndroidCompanionRuntimeCallbacks) {
  let websocket: WebSocket | null = null;
  let websocketSessionId = "";
  let listeners: Array<{ remove: () => Promise<void> }> = [];
  let latestNativeEvent: NativeCallEvent | null = null;
  let lastHandledEventKey = "";
  let finalizeInFlight = false;
  let finalizeQueue: Array<{ sessionId: string; callId: string; notes: string; nativeState: string }> = [];
  let notesFlushHandle: ReturnType<typeof setTimeout> | null = null;
  let lastSentNotes = "";
  let lastSuggestionRequestAt = 0;
  let lastSuggestionTranscriptLength = 0;
  const snapshot = initialSnapshot();

  const emit = () => callbacks.onSnapshot({ ...snapshot, capabilities: { ...snapshot.capabilities }, liveSuggestions: [...snapshot.liveSuggestions], actionItems: [...snapshot.actionItems] });

  function reportError(message: string) {
    snapshot.lastError = message;
    emit();
    callbacks.onError?.(message);
  }

  function applySession(session: AndroidCompanionSessionResponse) {
    snapshot.sessionId = session.session_id;
    snapshot.callId = session.call_id;
    snapshot.provider = session.provider || snapshot.provider || "cellular";
    snapshot.callState = session.native_state;
    snapshot.callerLabel = session.caller_label || "Unknown caller";
    snapshot.callerNumber = session.caller_number || "";
    snapshot.callerContext = session.caller_context || "";
    snapshot.transcriptionMode = session.transcription_mode || "unavailable";
    snapshot.liveTranscript = session.live_transcript || "";
    snapshot.liveSuggestions = [...(session.live_suggestions || [])];
    snapshot.suggestionsStatus = session.suggestions_status || "idle";
    snapshot.notesDraft = session.notes_draft || snapshot.notesDraft;
    snapshot.summaryText = session.summary_text || "";
    snapshot.actionItems = [...(session.action_items || [])];
    snapshot.summaryStatus = session.summary_status || "idle";
    snapshot.connected = Boolean(session.connected || session.websocket_attached || snapshot.connected);
  }

  function eventKey(event: NativeCallEvent) {
    return `${String(event.provider || "cellular")}|${String(event.callId || "")}|${String(event.state || "")}`;
  }

  function maybeRequestSuggestions(force = false) {
    if (!snapshot.sessionId || websocket?.readyState !== WebSocket.OPEN) {
      return;
    }
    if (snapshot.callState === "idle" || snapshot.callState === "ended") {
      return;
    }
    const now = Date.now();
    const transcriptLength = snapshot.liveTranscript.trim().length;
    const transcriptDelta = transcriptLength - lastSuggestionTranscriptLength;
    if (!force && now - lastSuggestionRequestAt < SUGGESTIONS_REFRESH_COOLDOWN_MS && transcriptDelta < SUGGESTIONS_TRANSCRIPT_DELTA_CHARS) {
      return;
    }
    lastSuggestionRequestAt = now;
    lastSuggestionTranscriptLength = transcriptLength;
    snapshot.suggestionsStatus = "processing";
    emit();
    send({ type: "request_suggestions" });
  }

  function flushNotesSoon() {
    if (notesFlushHandle) {
      clearTimeout(notesFlushHandle);
    }
    notesFlushHandle = setTimeout(() => {
      notesFlushHandle = null;
      if (snapshot.notesDraft === lastSentNotes) {
        return;
      }
      lastSentNotes = snapshot.notesDraft;
      send({ type: "notes_update", notes: snapshot.notesDraft });
    }, NOTES_FLUSH_MS);
  }

  async function drainFinalizeQueue() {
    if (finalizeInFlight) {
      return;
    }
    const next = finalizeQueue.shift();
    if (!next) {
      return;
    }

    finalizeInFlight = true;
    try {
      let resolvedSessionId = next.sessionId;
      if (next.callId) {
        try {
          const activeSession = await jarvisApi.activeAndroidCompanionSession(getDeviceId(), next.callId);
          if (activeSession?.session_id) {
            resolvedSessionId = activeSession.session_id;
          }
        } catch {
          // Fall back to the snapshot-provided session id if the exact call lookup is gone already.
        }
      }
      if (!resolvedSessionId) {
        return;
      }
      const session = await jarvisApi.endAndroidCompanionSession(resolvedSessionId, next.notes, next.nativeState);
      if (!snapshot.sessionId || snapshot.sessionId === next.sessionId || snapshot.callState === "ended") {
        applySession(session);
      }
    } finally {
      finalizeInFlight = false;
      await stopPhoneCompanionForeground();
      emit();
      if (finalizeQueue.length > 0) {
        void drainFinalizeQueue();
      }
    }
  }

  function queueFinalize(sessionId: string, callId: string, notes: string, nativeState = "ended") {
    if (!sessionId && !callId) {
      return;
    }
    const existingIndex = finalizeQueue.findIndex(
      (item) => (callId && item.callId === callId) || (!callId && sessionId && item.sessionId === sessionId),
    );
    const nextRequest = { sessionId, callId, notes, nativeState };
    if (existingIndex >= 0) {
      finalizeQueue[existingIndex] = nextRequest;
    } else {
      finalizeQueue.push(nextRequest);
    }
    void drainFinalizeQueue();
  }

  async function ensureSession(event: NativeCallEvent) {
    if (!isFreshNativeEvent(event)) {
      await clearPendingPhoneCompanionEvent();
      snapshot.callState = "idle";
      snapshot.callId = "";
      emit();
      return;
    }

    const nextEventKey = eventKey(event);
    if (nextEventKey === lastHandledEventKey && snapshot.sessionId) {
      latestNativeEvent = event;
      snapshot.provider = String(event.provider || snapshot.provider || "cellular");
      snapshot.callState = event.state;
      snapshot.callerLabel = event.callerLabel || snapshot.callerLabel || "Unknown caller";
      snapshot.callerNumber = event.callerNumber || snapshot.callerNumber || "";
      emit();
      return;
    }

    lastHandledEventKey = nextEventKey;
    latestNativeEvent = event;
    snapshot.callId = event.callId;
    snapshot.provider = String(event.provider || "cellular");
    snapshot.callState = event.state;
    snapshot.callerLabel = event.callerLabel || "Unknown caller";
    snapshot.callerNumber = event.callerNumber || "";
    snapshot.summaryStatus = event.state === "ended" ? "processing" : snapshot.summaryStatus;
    emit();

    const session = await jarvisApi.createAndroidCompanionSession({
      device_id: getDeviceId(),
      device_name: "Jarvis Android",
      call_id: event.callId,
      provider: String(event.provider || "cellular"),
      direction: event.direction || "unknown",
      native_state: event.state || "ringing",
      caller_number: event.callerNumber || "",
      caller_label: event.callerLabel || "Unknown caller",
      capabilities: snapshot.capabilities,
    });
    applySession(session);
    const providerLabel = snapshot.provider === "whatsapp" ? "WhatsApp" : "phone";
    connectSocket(session.session_id);
    void startPhoneCompanionForeground(
      event.state === "ringing" ? `Incoming ${providerLabel} call detected` : `${providerLabel === "WhatsApp" ? "WhatsApp" : "Real phone"} call companion is active`,
      snapshot.provider === "whatsapp" ? "JARVIS WhatsApp Companion" : "JARVIS Companion",
    );
    emit();
  }

  function connectSocket(sessionId: string) {
    if (!sessionId) {
      return;
    }
    if (
      websocket &&
      websocketSessionId === sessionId &&
      (websocket.readyState === WebSocket.OPEN || websocket.readyState === WebSocket.CONNECTING)
    ) {
      return;
    }
    if (websocket) {
      websocketSessionId = "";
      websocket.close();
      websocket = null;
    }

    const nextSocket = new WebSocket(companionSocketUrl(sessionId));
    const targetSessionId = sessionId;
    websocket = nextSocket;
    websocketSessionId = targetSessionId;
    nextSocket.onopen = () => {
      if (websocketSessionId !== targetSessionId) {
        return;
      }
      snapshot.connected = true;
      emit();
    };
    nextSocket.onmessage = (message) => {
      if (websocketSessionId !== targetSessionId) {
        return;
      }
      try {
        const payload = JSON.parse(String(message.data || "{}"));
        const type = String(payload.type || "").toLowerCase();
        if (type === "ready" || type === "session_update") {
          if (payload.session) {
            const previousTranscriptLength = snapshot.liveTranscript.length;
            applySession(payload.session as AndroidCompanionSessionResponse);
            if (type === "ready") {
              maybeRequestSuggestions(true);
            } else if ((snapshot.liveTranscript.length - previousTranscriptLength) >= SUGGESTIONS_TRANSCRIPT_DELTA_CHARS) {
              maybeRequestSuggestions(false);
            }
          }
        } else if (type === "suggestions") {
          snapshot.liveSuggestions = Array.isArray(payload.suggestions) ? payload.suggestions : [];
          if (payload.session) {
            applySession(payload.session as AndroidCompanionSessionResponse);
          }
        } else if (type === "summary") {
          snapshot.summaryText = String(payload.summary_text || snapshot.summaryText || "");
          snapshot.actionItems = Array.isArray(payload.action_items) ? payload.action_items : snapshot.actionItems;
          if (payload.session) {
            applySession(payload.session as AndroidCompanionSessionResponse);
          }
        } else if (type === "error") {
          reportError(String(payload.message || "Android companion socket error"));
        }
        emit();
      } catch (error) {
        reportError(error instanceof Error ? error.message : "Companion socket message failed");
      }
    };
    nextSocket.onclose = () => {
      if (websocketSessionId === targetSessionId) {
        websocketSessionId = "";
        if (websocket === nextSocket) {
          websocket = null;
        }
        snapshot.connected = false;
        emit();
      }
    };
    nextSocket.onerror = () => {
      if (websocketSessionId !== targetSessionId) {
        return;
      }
      reportError("Android companion websocket failed.");
    };
  }

  function send(payload: Record<string, unknown>) {
    if (websocket?.readyState === WebSocket.OPEN) {
      websocket.send(JSON.stringify(payload));
    }
  }

  async function hydrateCapabilities() {
    snapshot.capabilities = await getPhoneCompanionCapabilities();
    snapshot.monitoring = Boolean(snapshot.capabilities.monitoringEnabled);
    snapshot.transcriptionMode = snapshot.capabilities.supportsFullTranscription
      ? "full"
      : snapshot.capabilities.canCaptureMicDuringCall
        ? "partial"
        : "unavailable";
    emit();
  }

  async function initialize() {
    const monitoring = await startPhoneCompanionMonitoring();
    snapshot.capabilities = monitoring.capabilities || defaultCapabilities();
    snapshot.monitoring = Boolean(snapshot.capabilities.monitoringEnabled);
    if (monitoring.event && isFreshNativeEvent(monitoring.event) && monitoring.event.state !== "ended") {
      await clearPendingPhoneCompanionEvent();
      await ensureSession(monitoring.event);
    } else {
      const pending = await getPendingPhoneCompanionEvent();
      if (pending && isFreshNativeEvent(pending) && pending.state !== "ended") {
        await clearPendingPhoneCompanionEvent();
        await ensureSession(pending);
      } else if (pending) {
        await clearPendingPhoneCompanionEvent();
      }
    }

    const ringingListener = await addPhoneCompanionListener("call_ringing", async (event) => {
      await ensureSession(event as NativeCallEvent);
    });
    const startedListener = await addPhoneCompanionListener("call_started", async (event) => {
      await ensureSession(event as NativeCallEvent);
    });
    const endedListener = await addPhoneCompanionListener("call_ended", async (event) => {
      const nativeEvent = event as NativeCallEvent;
      snapshot.callState = String((event as NativeCallEvent)?.state || "ended");
      snapshot.provider = String((event as NativeCallEvent)?.provider || snapshot.provider || "cellular");
      snapshot.summaryStatus = "processing";
      latestNativeEvent = nativeEvent;
      queueFinalize(snapshot.sessionId, nativeEvent.callId || snapshot.callId, snapshot.notesDraft, "ended");
      await stopPhoneCompanionForeground();
      emit();
    });
    const capabilitiesListener = await addPhoneCompanionListener("capabilities_changed", async () => {
      await hydrateCapabilities();
    });
    const overlayListener = await addPhoneCompanionListener("overlay_permission_changed", async () => {
      await hydrateCapabilities();
    });

    listeners = [ringingListener, startedListener, endedListener, capabilitiesListener, overlayListener].filter(
      Boolean,
    ) as Array<{ remove: () => Promise<void> }>;
    emit();
  }

  return {
    async initialize() {
      await initialize();
    },
    async refreshCapabilities() {
      await hydrateCapabilities();
    },
    async requestPermissions() {
      snapshot.capabilities = await requestPhoneCompanionPermissions();
      snapshot.monitoring = Boolean(snapshot.capabilities.monitoringEnabled);
      emit();
    },
    async requestOverlayPermission() {
      snapshot.capabilities = await requestPhoneCompanionOverlayPermission();
      emit();
    },
    async requestNotificationAccess() {
      snapshot.capabilities = await requestPhoneCompanionNotificationAccess();
      emit();
    },
    updateNotes(notes: string) {
      snapshot.notesDraft = notes;
      emit();
      flushNotesSoon();
    },
    addManualTranscript(text: string) {
      const cleaned = text.trim();
      if (!cleaned) {
        return;
      }
      send({ type: "transcript_update", text: cleaned, speaker: "caller", final: true, source: "manual" });
      maybeRequestSuggestions(false);
    },
    requestSuggestions() {
      maybeRequestSuggestions(true);
    },
    async finalizeSession() {
      if (!snapshot.sessionId) {
        return;
      }
      queueFinalize(snapshot.sessionId, snapshot.callId, snapshot.notesDraft, "ended");
    },
    getSnapshot() {
      return { ...snapshot, capabilities: { ...snapshot.capabilities }, liveSuggestions: [...snapshot.liveSuggestions], actionItems: [...snapshot.actionItems] };
    },
    async disconnect() {
      listeners.forEach((listener) => {
        void listener.remove();
      });
      listeners = [];
      if (notesFlushHandle) {
        clearTimeout(notesFlushHandle);
        notesFlushHandle = null;
      }
      finalizeQueue = [];
      if (websocket) {
        websocket.close();
        websocket = null;
        websocketSessionId = "";
      }
      if (latestNativeEvent?.state === "ended" || snapshot.callState === "ended") {
        await stopPhoneCompanionForeground();
      }
    },
  };
}
