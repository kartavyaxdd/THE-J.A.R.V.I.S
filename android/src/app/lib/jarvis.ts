import { Capacitor, CapacitorHttp } from "@capacitor/core";

const API_BASE_URL_KEY = "jarvis.api.baseUrl";
const DEVICE_ID_KEY = "jarvis.deviceId";
const REMOTE_CONTROL_TOKEN_KEY = "jarvis.remoteControlToken";
const DEFAULT_API_BASE_URL = ((import.meta.env.VITE_JARVIS_API_BASE_URL as string | undefined) || "")
  .trim()
  .replace(/\/+$/, "");
export const GOOGLE_MOBILE_REDIRECT_URI = "jarvisnewfrontend://oauth/google";

type Primitive = string | number | boolean | null | undefined;

function ensureDeviceId() {
  if (typeof window === "undefined") {
    return "jarvis-web";
  }

  const existing = window.localStorage.getItem(DEVICE_ID_KEY);
  if (existing) {
    return existing;
  }

  const next =
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? crypto.randomUUID()
      : `jarvis-${Date.now()}`;
  window.localStorage.setItem(DEVICE_ID_KEY, next);
  return next;
}

export function getJarvisDeviceId() {
  return ensureDeviceId();
}

function normalizeBaseUrl(url: string) {
  const trimmed = (url || "").trim().replace(/\/+$/, "");
  if (!trimmed) {
    return "";
  }

  try {
    const parsed = new URL(trimmed);
    if (!parsed.port && parsed.protocol === "http:") {
      parsed.port = "8000";
    }
    return parsed.toString().replace(/\/+$/, "");
  } catch {
    return trimmed;
  }
}

export function getApiBaseUrl() {
  if (typeof window === "undefined") {
    return normalizeBaseUrl(DEFAULT_API_BASE_URL);
  }
  return normalizeBaseUrl(window.localStorage.getItem(API_BASE_URL_KEY) || DEFAULT_API_BASE_URL);
}

export function setApiBaseUrl(url: string) {
  if (typeof window === "undefined") {
    return;
  }
  const normalized = normalizeBaseUrl(url);
  const current = normalizeBaseUrl(window.localStorage.getItem(API_BASE_URL_KEY) || "");
  if (current === normalized) {
    return;
  }
  if (normalized) {
    window.localStorage.setItem(API_BASE_URL_KEY, normalized);
  } else {
    window.localStorage.removeItem(API_BASE_URL_KEY);
  }
  window.dispatchEvent(new CustomEvent("jarvis:config-changed", { detail: { apiBaseUrl: normalized } }));
}

export function getRemoteControlToken() {
  if (typeof window === "undefined") {
    return "";
  }
  return window.localStorage.getItem(REMOTE_CONTROL_TOKEN_KEY) || "";
}

export function getAuthToken() {
  return "";
}

export function setAuthToken(token: string) {
  return;
}

export function clearAuthToken() {
  return;
}

export function setRemoteControlToken(token: string) {
  if (typeof window === "undefined") {
    return;
  }
  const current = window.localStorage.getItem(REMOTE_CONTROL_TOKEN_KEY) || "";
  if (current === token) {
    return;
  }
  if (token) {
    window.localStorage.setItem(REMOTE_CONTROL_TOKEN_KEY, token);
  } else {
    window.localStorage.removeItem(REMOTE_CONTROL_TOKEN_KEY);
  }
  window.dispatchEvent(new CustomEvent("jarvis:config-changed", { detail: { remoteControlToken: token } }));
}

export function clearRemoteControlToken() {
  setRemoteControlToken("");
}

function buildHeaders(headers?: HeadersInit, includeJson = true) {
  const next = new Headers(headers);
  next.set("Accept", "application/json");
  next.set("X-Device-Id", ensureDeviceId());
  next.set("X-Device-Name", "Jarvis Android Frontend");

  const remoteToken = getRemoteControlToken();
  if (remoteToken) {
    next.set("X-Remote-Control-Token", remoteToken);
  }

  if (includeJson && !next.has("Content-Type")) {
    next.set("Content-Type", "application/json");
  }
  return next;
}

async function parseResponse<T>(response: Response): Promise<T> {
  const contentType = response.headers.get("content-type") || "";
  if (!contentType.includes("application/json")) {
    return (await response.text()) as T;
  }
  return (await response.json()) as T;
}

async function request<T>(
  path: string,
  init: RequestInit = {},
  options?: { connectTimeout?: number; readTimeout?: number },
): Promise<T> {
  const baseUrl = getApiBaseUrl();
  if (!baseUrl) {
    throw new Error(
      "Jarvis backend URL is not configured for this device. Open the unlock screen or Settings and save the backend URL before using the app.",
    );
  }
  const url = `${baseUrl}${path}`;
  const headers = buildHeaders(init.headers, !(init.body instanceof FormData));
  let response: Response;

  try {
    if (Capacitor.isNativePlatform()) {
      const body =
        typeof init.body === "string"
          ? init.body
          : init.body instanceof FormData
            ? undefined
            : init.body
              ? String(init.body)
              : undefined;

      const nativeResponse = await CapacitorHttp.request({
        url,
        method: init.method || "GET",
        headers: Object.fromEntries(headers.entries()),
        data: body,
        connectTimeout: options?.connectTimeout ?? 15000,
        readTimeout: options?.readTimeout ?? 30000,
      });

      const nativeHeaders = new Headers();
      Object.entries(nativeResponse.headers || {}).forEach(([key, value]) => {
        if (Array.isArray(value)) {
          nativeHeaders.set(key, value.join(", "));
        } else if (value != null) {
          nativeHeaders.set(key, String(value));
        }
      });

      const payload =
        typeof nativeResponse.data === "string" ? nativeResponse.data : JSON.stringify(nativeResponse.data ?? {});

      response = new Response(payload, {
        status: nativeResponse.status,
        statusText: nativeResponse.status >= 200 && nativeResponse.status < 300 ? "OK" : "Request failed",
        headers: nativeHeaders,
      });
    } else {
      response = await fetch(url, {
        ...init,
        headers,
      });
    }
  } catch (error) {
    throw new Error(
      `Could not reach Jarvis backend at ${baseUrl}. Check the backend URL, confirm the server is running, and make sure this phone is on the same network.`,
    );
  }

  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const payload = await parseResponse<any>(response);
      detail = payload?.detail || payload?.message || JSON.stringify(payload);
    } catch {
      detail = await response.text();
    }
    throw new Error(detail || `${response.status} ${response.statusText}`);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return parseResponse<T>(response);
}

export interface HealthResponse {
  status: string;
  [key: string]: Primitive | Record<string, unknown> | Array<unknown>;
}

export interface AuthStatusResponse {
  required: boolean;
}

export interface AuthVerifyResponse {
  valid: boolean;
}

export interface AuthLoginResponse {
  ok: boolean;
  token?: string;
  error?: string;
}

export interface DeepHealthResponse {
  status: string;
  services?: Record<string, boolean>;
  soul?: Record<string, boolean>;
  [key: string]: unknown;
}

export interface SettingsResponse {
  settings: Record<string, unknown>;
  schema?: Record<string, unknown>;
}

export interface GoalRecord {
  id: string;
  title: string;
  description?: string;
  deadline?: string | null;
  status?: string;
  progress?: number;
  urgency_label?: string;
  urgency_score?: number;
  days_remaining?: number | null;
  milestones?: Array<{ id: string; title: string; done: boolean }>;
}

export interface ReminderRecord {
  id?: string;
  message?: string;
  title?: string;
  when?: string;
  scheduled_at?: string;
  due_at?: string;
  status?: string;
  [key: string]: unknown;
}

export interface FinanceExpenseRecord {
  id: string;
  amount: number;
  category: string;
  description?: string;
  date?: string;
  source?: string;
}

export interface FinanceBudgetRecord {
  id: string;
  category: string;
  amount: number;
  month: string;
  alert_threshold?: number;
}

export interface ChatResponse {
  response: string;
  session_id: string;
}

export interface ChatSessionRecord {
  session_id: string;
  device_id?: string;
  device_name?: string;
  preview?: string;
  message_count?: number;
  modified?: number;
  created_at?: number;
}

export interface VoiceStatusResponse {
  active: boolean;
  state: string;
  [key: string]: unknown;
}

export interface AndroidCallSessionResponse {
  session_id: string;
  direction: "inbound" | "outbound";
  device_id: string;
  device_name: string;
  state: string;
  status: string;
  created_at: string;
  updated_at: string;
  connected: boolean;
  accepted: boolean;
  caller_label: string;
  question: string;
  last_error: string;
  websocket_attached: boolean;
}

export interface AndroidCompanionSessionResponse {
  session_id: string;
  call_id: string;
  device_id: string;
  device_name: string;
  provider: string;
  direction: string;
  native_state: string;
  status: string;
  caller_number: string;
  caller_label: string;
  caller_context: string;
  capabilities: Record<string, boolean>;
  transcription_mode: "full" | "partial" | "unavailable" | string;
  live_transcript: string;
  transcript_entries: Array<Record<string, unknown>>;
  live_suggestions: string[];
  suggestions_status: string;
  notes_draft: string;
  summary_text: string;
  action_items: string[];
  summary_status: string;
  connected: boolean;
  websocket_attached: boolean;
  created_at: string;
  updated_at: string;
  ended_at?: string;
}

export interface SoulStateResponse {
  current_mood: string;
  mood_intensity: number;
  personality_traits: Record<string, number>;
  relationship_level: string;
  relationship_depth: number;
  total_interactions: number;
  messages_today: number;
}

export interface SoulLearningsResponse {
  total_facts: number;
  categories: Record<string, number>;
  recent_learnings: Array<Record<string, unknown>>;
}

export interface DesktopTrustStatusResponse {
  active: boolean;
  trusted: boolean;
  session_id: string;
  trusted_until?: number | null;
  seconds_remaining: number;
  device_name: string;
}

export interface DesktopUnlockResponse {
  session_id: string;
  remote_control_token: string;
  trusted_until: number;
  seconds_remaining: number;
  device_name: string;
  mode: string;
}

export interface DesktopWatchSessionResponse {
  session_id: string;
  remote_control_token: string;
  trusted_until: number;
  seconds_remaining: number;
  mode: string;
  signaling_url: string;
  control_url: string;
  snapshot_url: string;
  fallback_mode: string;
  ice_servers: Array<Record<string, unknown>>;
  reason?: string;
}

export interface DesktopSnapshotResponse {
  captured_at?: string;
  screenshot_path?: string;
  image_base64?: string;
  summary?: string;
  active_window?: Record<string, string>;
  meta?: Record<string, unknown>;
}

export interface DesktopLiveSessionResponse {
  active: boolean;
  trusted: boolean;
  live_session_id: string;
  session_id: string;
  state: string;
  connection_state: string;
  device_name: string;
  trusted_until?: number | null;
  seconds_remaining: number;
  fallback_mode: string;
  live_supported: boolean;
  last_error: string;
  ice_servers?: Array<Record<string, unknown>>;
  width: number;
  height: number;
  fps: number;
}

export interface DesktopLiveStatusResponse {
  active: boolean;
  trusted: boolean;
  live_session_id: string;
  session_id: string;
  state: string;
  connection_state: string;
  device_name: string;
  trusted_until?: number | null;
  seconds_remaining: number;
  fallback_mode: string;
  live_supported: boolean;
  last_error: string;
}

export interface DesktopLiveOfferResponse {
  live_session_id: string;
  session_id: string;
  sdp: string;
  type: string;
  state: string;
  connection_state: string;
}

export interface DesktopControlActionRequest {
  action: string;
  x?: number;
  y?: number;
  delta?: number;
  text?: string;
  key?: string;
  keys?: string[];
}

export interface DesktopControlActionResponse {
  status: string;
  action: string;
  error?: string;
  raw?: string;
}

export interface DesktopAgentResponse {
  status: string;
  response: string;
  session_id: string;
  execution?: Record<string, unknown>;
  before_snapshot?: DesktopSnapshotResponse | null;
  after_snapshot?: DesktopSnapshotResponse | null;
  live_session_hint?: string | null;
}

export interface DesktopAuditRecord {
  timestamp: number;
  event: string;
  session_id: string;
  payload?: Record<string, unknown>;
}

export interface WorkflowRecord {
  id: string;
  name: string;
  description?: string;
  enabled?: boolean;
  steps?: Array<{ id: string; name?: string; action?: { type?: string } }>;
  last_executed?: string | null;
  execution_count?: number;
  error_count?: number;
  updated_at?: string;
  tags?: string[];
}

export interface WorkflowExecutionRecord {
  id: string;
  workflow_id: string;
  status: string;
  started_at?: string;
  finished_at?: string;
  duration_seconds?: number;
  steps_executed?: number;
  steps_total?: number;
  error_message?: string | null;
  step_results?: Record<string, unknown>;
}

export interface BrowserRunRecord {
  run_id: string;
  goal: string;
  status: string;
  created_at: string;
  started_at?: string | null;
  finished_at?: string | null;
  error_code?: string | null;
  error_message?: string | null;
  steps_executed?: number;
  final_data?: Record<string, unknown>;
  artifacts?: Record<string, string[]>;
  metrics?: Record<string, unknown>;
  step_logs?: Array<Record<string, unknown>>;
}

export interface IntegrationStatusRecord {
  name: string;
  label: string;
  group: string;
  status: string;
  available: boolean;
  authenticated: boolean;
  requires_reauth: boolean;
  details: string;
  metrics?: Record<string, unknown>;
}

export interface IntegrationStatusResponse {
  google: {
    configured: boolean;
    authenticated: boolean;
    expired?: boolean;
    has_refresh_token?: boolean;
    message?: string | null;
    warning?: string | null;
    expires_at?: number | null;
    auth_url?: string | null;
  };
  connectors: IntegrationStatusRecord[];
  totals?: Record<string, unknown>;
}

export interface GoogleCallbackResponse {
  success?: boolean;
  authenticated?: boolean;
  message?: string;
  error?: string;
  has_refresh_token?: boolean;
}

export interface GoogleAuthUrlResponse {
  url: string;
  redirect_uri: string;
  instructions?: string;
}

export const jarvisApi = {
  authStatus: () => request<AuthStatusResponse>("/auth/status"),
  authVerify: () => request<AuthVerifyResponse>("/auth/verify"),
  authLogin: (pin: string) =>
    request<AuthLoginResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ pin }),
    }),
  health: () => request<HealthResponse>("/health"),
  healthDeep: () => request<DeepHealthResponse>("/health/deep"),
  settings: () => request<SettingsResponse>("/settings"),
  updateSettings: (patch: Record<string, unknown>) =>
    request<SettingsResponse>("/settings", {
      method: "POST",
      body: JSON.stringify(patch),
    }),
  reminders: () => request<ReminderRecord[]>("/reminders"),
  goals: () => request<{ goals: GoalRecord[] }>("/goals"),
  financeExpenses: (month?: string) =>
    request<FinanceExpenseRecord[]>(month ? `/finance/expenses?month=${encodeURIComponent(month)}` : "/finance/expenses"),
  financeBudgets: (month?: string) =>
    request<FinanceBudgetRecord[]>(month ? `/finance/budgets?month=${encodeURIComponent(month)}` : "/finance/budgets"),
  financeAlerts: (month?: string) =>
    request<any[]>(month ? `/finance/alerts?month=${encodeURIComponent(month)}` : "/finance/alerts"),
  financeTrends: (months = 6) => request<any[]>(`/finance/trends?months=${months}`),
  chat: (message: string, sessionId?: string) =>
    request<ChatResponse>("/chat", {
      method: "POST",
      body: JSON.stringify({ message, session_id: sessionId || null }),
    }),
  chatSessions: () => request<ChatSessionRecord[]>("/chat/sessions"),
  voiceStatus: () => request<VoiceStatusResponse>("/voice/status"),
  createAndroidCallSession: (payload: { device_id: string; device_name?: string; question?: string }) =>
    request<AndroidCallSessionResponse>("/android/calls/session", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  createAndroidIncomingCall: (payload: {
    device_id: string;
    device_name?: string;
    question?: string;
    caller_label?: string;
  }) =>
    request<AndroidCallSessionResponse>("/android/calls/incoming", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listAndroidIncomingCalls: (deviceId: string) =>
    request<AndroidCallSessionResponse[]>(`/android/calls/incoming?device_id=${encodeURIComponent(deviceId)}`),
  androidCallStatus: (sessionId: string) =>
    request<AndroidCallSessionResponse>(`/android/calls/${encodeURIComponent(sessionId)}`),
  acceptAndroidCall: (sessionId: string) =>
    request<AndroidCallSessionResponse>(`/android/calls/${encodeURIComponent(sessionId)}/accept`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
  rejectAndroidCall: (sessionId: string) =>
    request<AndroidCallSessionResponse>(`/android/calls/${encodeURIComponent(sessionId)}/reject`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
  hangupAndroidCall: (sessionId: string) =>
    request<AndroidCallSessionResponse>(`/android/calls/${encodeURIComponent(sessionId)}/hangup`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
  interruptAndroidCall: (sessionId: string) =>
    request<AndroidCallSessionResponse>(`/android/calls/${encodeURIComponent(sessionId)}/interrupt`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
  createAndroidCompanionSession: (payload: {
    device_id: string;
    call_id: string;
    device_name?: string;
    provider?: string;
    direction?: string;
    native_state?: string;
    caller_number?: string;
    caller_label?: string;
    capabilities?: Record<string, boolean>;
  }) =>
    request<AndroidCompanionSessionResponse>("/android/companion/session", {
      method: "POST",
      body: JSON.stringify(payload),
    }, { connectTimeout: 2000, readTimeout: 5000 }),
  activeAndroidCompanionSession: (deviceId: string, callId?: string) =>
    request<AndroidCompanionSessionResponse>(
      `/android/companion/session/active?device_id=${encodeURIComponent(deviceId)}${
        callId ? `&call_id=${encodeURIComponent(callId)}` : ""
      }`,
      {},
      { connectTimeout: 2000, readTimeout: 5000 },
    ),
  androidCompanionStatus: (sessionId: string) =>
    request<AndroidCompanionSessionResponse>(
      `/android/companion/session/${encodeURIComponent(sessionId)}`,
      {},
      { connectTimeout: 2000, readTimeout: 5000 },
    ),
  endAndroidCompanionSession: (sessionId: string, notes = "", nativeState = "ended") =>
    request<AndroidCompanionSessionResponse>(`/android/companion/session/${encodeURIComponent(sessionId)}/end`, {
      method: "POST",
      body: JSON.stringify({ notes, native_state: nativeState }),
    }, { connectTimeout: 2000, readTimeout: 5000 }),
  soulState: () => request<SoulStateResponse>("/soul/state"),
  soulLearnings: () => request<SoulLearningsResponse>("/soul/learnings"),
  workflows: () => request<{ total: number; workflows: WorkflowRecord[] }>("/workflows"),
  workflowExecute: (workflowId: string) =>
    request<{ execution_id?: string; status: string; steps_executed?: number; total_steps?: number; error?: string }>(
      `/workflows/${workflowId}/execute`,
      {
        method: "POST",
        body: JSON.stringify({}),
      },
    ),
  workflowExecutions: (workflowId: string, limit = 20) =>
    request<{ total: number; executions: WorkflowExecutionRecord[] }>(
      `/workflows/${workflowId}/executions?limit=${limit}`,
    ),
  browserRuns: (limit = 20) => request<{ total: number; runs: BrowserRunRecord[] }>(`/browser/agent/runs?limit=${limit}`),
  browserRun: (runId: string, includeSteps = false) =>
    request<BrowserRunRecord>(
      `/browser/agent/runs/${encodeURIComponent(runId)}${includeSteps ? "?include_steps=true" : ""}`,
    ),
  desktopTrustStatus: () => request<DesktopTrustStatusResponse>("/desktop/trust/status"),
  desktopUnlock: () =>
    request<DesktopUnlockResponse>("/desktop/trust/unlock", {
      method: "POST",
      body: JSON.stringify({}),
    }),
  desktopLock: () =>
    request<{ ok: boolean }>("/desktop/trust/lock", {
      method: "POST",
      body: JSON.stringify({}),
    }),
  desktopWatchSession: (mode = "webrtc") =>
    request<DesktopWatchSessionResponse>("/desktop/watch/session", {
      method: "POST",
      body: JSON.stringify({ mode }),
    }),
  desktopLiveSession: () =>
    request<DesktopLiveSessionResponse>("/desktop/live/session", {
      method: "POST",
      body: JSON.stringify({}),
    }),
  desktopLiveStatus: () => request<DesktopLiveStatusResponse>("/desktop/live/status"),
  desktopLiveOffer: (liveSessionId: string, sdp: string, type: string) =>
    request<DesktopLiveOfferResponse>(
      "/desktop/live/offer",
      {
        method: "POST",
        body: JSON.stringify({ live_session_id: liveSessionId, sdp, type }),
      },
      { connectTimeout: 4000, readTimeout: 15000 },
    ),
  desktopLiveStop: (liveSessionId = "") =>
    request<DesktopLiveStatusResponse>("/desktop/live/stop", {
      method: "POST",
      body: JSON.stringify({ live_session_id: liveSessionId }),
    }),
  desktopControlAction: (payload: DesktopControlActionRequest) =>
    request<DesktopControlActionResponse>("/desktop/control/action", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  desktopSnapshot: () => request<DesktopSnapshotResponse>("/desktop/watch/snapshot?detail_level=brief&include_image=true"),
  desktopCommand: (command: string, sessionId?: string) =>
    request<DesktopAgentResponse>("/desktop/agent/execute", {
      method: "POST",
      body: JSON.stringify({ command, session_id: sessionId || null, include_snapshot: true }),
    }),
  integrationsStatus: () => request<IntegrationStatusResponse>("/integrations/status"),
  googleMobileAuthStartUrl: () => `${getApiBaseUrl()}/auth/google/mobile/start`,
  googleAuthUrl: (redirectUri?: string) =>
    request<GoogleAuthUrlResponse>(
      `/auth/google/url${redirectUri ? `?redirect_uri=${encodeURIComponent(redirectUri)}` : ""}`,
    ),
  googleAuthCallback: (code: string, redirectUri?: string) =>
    request<GoogleCallbackResponse>("/auth/google/callback", {
      method: "POST",
      body: JSON.stringify({ code, redirect_uri: redirectUri || null }),
    }),
};

export function formatRelativeTime(value?: string | number | null) {
  if (!value) {
    return "just now";
  }

  let timestamp = 0;
  if (typeof value === "number") {
    timestamp = value < 10_000_000_000 ? value * 1000 : value;
  } else {
    const parsed = Date.parse(value);
    if (Number.isNaN(parsed)) {
      return value;
    }
    timestamp = parsed;
  }

  const deltaSeconds = Math.max(0, Math.round((Date.now() - timestamp) / 1000));
  if (deltaSeconds < 60) {
    return `${deltaSeconds}s`;
  }
  const deltaMinutes = Math.floor(deltaSeconds / 60);
  if (deltaMinutes < 60) {
    return `${deltaMinutes}m`;
  }
  const deltaHours = Math.floor(deltaMinutes / 60);
  if (deltaHours < 24) {
    return `${deltaHours}h`;
  }
  const deltaDays = Math.floor(deltaHours / 24);
  if (deltaDays < 7) {
    return `${deltaDays}d`;
  }
  return new Date(timestamp).toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

export function formatCurrency(amount: number) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 2,
  }).format(amount || 0);
}

export function titleCase(value: string) {
  return value
    .replace(/[_-]+/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

export function toStatus(value: boolean | string | undefined): "active" | "idle" | "warning" | "error" | "success" {
  if (typeof value === "boolean") {
    return value ? "success" : "error";
  }
  const normalized = String(value || "").toLowerCase();
  if (normalized.includes("healthy") || normalized.includes("completed") || normalized.includes("connected")) {
    return "success";
  }
  if (normalized.includes("running") || normalized.includes("active")) {
    return "active";
  }
  if (normalized.includes("warn") || normalized.includes("pending")) {
    return "warning";
  }
  if (normalized.includes("fail") || normalized.includes("error") || normalized.includes("offline")) {
    return "error";
  }
  return "idle";
}

export function readBooleanEntries(record: Record<string, unknown>) {
  return Object.entries(record).filter(([, value]) => typeof value === "boolean") as Array<[string, boolean]>;
}

export function normalizeError(error: unknown) {
  if (error instanceof Error) {
    return error.message;
  }
  return String(error || "Unknown error");
}

export function isUnavailableError(error: unknown) {
  const message = normalizeError(error).toLowerCase();
  return message.includes("503") || message.includes("not initialized") || message.includes("service unavailable");
}

export function buildWebSocketUrl(url: string, params?: Record<string, string>) {
  const socketUrl = url.replace(/^http/i, "ws");
  if (!params || Object.keys(params).length === 0) {
    return socketUrl;
  }
  const urlObject = new URL(socketUrl);
  Object.entries(params).forEach(([key, value]) => {
    if (value) {
      urlObject.searchParams.set(key, value);
    }
  });
  return urlObject.toString();
}
