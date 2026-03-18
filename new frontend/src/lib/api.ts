function getBaseUrl(): string {
  return "";
}

function authHeaders(): Record<string, string> {
  const deviceId = localStorage.getItem("jarvis_device_id") ?? crypto.randomUUID();
  if (!localStorage.getItem("jarvis_device_id")) {
    localStorage.setItem("jarvis_device_id", deviceId);
  }
  const h: Record<string, string> = {
    "Content-Type": "application/json",
    "X-Device-Id": deviceId,
  };
  return h;
}

function notifyAuthRequired() {
  window.dispatchEvent(new CustomEvent("jarvis-auth-required"));
}

async function get<T = any>(path: string): Promise<T> {
  const res = await fetch(`${getBaseUrl()}${path}`, { headers: authHeaders(), credentials: "include" });
  if (res.status === 401) notifyAuthRequired();
  if (!res.ok) throw new Error(`GET ${path} → ${res.status}`);
  return res.json();
}

async function post<T = any>(path: string, body?: any): Promise<T> {
  const res = await fetch(`${getBaseUrl()}${path}`, {
    method: "POST",
    headers: authHeaders(),
    credentials: "include",
    body: body != null ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401) notifyAuthRequired();
  if (!res.ok) throw new Error(`POST ${path} → ${res.status}`);
  return res.json();
}

async function put<T = any>(path: string, body?: any): Promise<T> {
  const res = await fetch(`${getBaseUrl()}${path}`, {
    method: "PUT",
    headers: authHeaders(),
    credentials: "include",
    body: body != null ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401) notifyAuthRequired();
  if (!res.ok) throw new Error(`PUT ${path} ? ${res.status}`);
  return res.json();
}
async function del(path: string): Promise<void> {
  const res = await fetch(`${getBaseUrl()}${path}`, {
    method: "DELETE",
    headers: authHeaders(),
    credentials: "include",
  });
  if (res.status === 401) notifyAuthRequired();
  if (!res.ok) throw new Error(`DELETE ${path} → ${res.status}`);
}

async function patch<T = any>(path: string, body?: any): Promise<T> {
  const res = await fetch(`${getBaseUrl()}${path}`, {
    method: "PATCH",
    headers: authHeaders(),
    credentials: "include",
    body: body != null ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401) notifyAuthRequired();
  if (!res.ok) throw new Error(`PATCH ${path} → ${res.status}`);
  return res.json();
}

/* ─── Auth ─── */
export const auth = {
  status: () => get<{ required: boolean }>("/auth/status"),
  verify: () => get<{ valid: boolean }>("/auth/verify"),
  login: (pin: string) => post<{ ok: boolean; token: string }>("/auth/login", { pin }),
};

/* ─── Settings ─── */
export const settings = {
  get: () => get<{ settings: Record<string, any> }>("/settings"),
  update: (s: Record<string, any>) => post("/settings", s),
};

/* ─── Reminders ─── */
export const reminders = {
  list: () => get<{ reminders: any[] }>("/reminders"),
  create: (message: string, reminder_time: string) =>
    post("/reminders", { message, reminder_time }),
  remove: (id: string) => del(`/reminders/${id}`),
};

/* ─── Goals ─── */
export const goals = {
  list: () => get<{ goals: any[] }>("/goals"),
  create: (body: any) => post("/goals", body),
  update: (id: string, body: any) => patch(`/goals/${id}`, body),
  remove: (id: string) => del(`/goals/${id}`),
  completeMilestone: (goalId: string, milestoneId: string) =>
    post(`/goals/${goalId}/milestones/${milestoneId}/complete`),
};

/* ─── Soul ─── */
export const soul = {
  state: () => get("/soul/state"),
  learnings: () => get("/soul/learnings"),
  introspection: () => get("/soul/introspection"),
  proactivePending: () => get<{ messages: any[] }>("/soul/proactive/pending"),
  proactiveStatus: () => get("/soul/proactive/status"),
  proactiveHistory: () => get<{ history: any[] }>("/soul/proactive/history"),
  proactiveInsights: () => get("/soul/proactive/insights"),
  proactiveTrigger: () => post("/soul/proactive/trigger"),
};

/* ─── Email Drafts ─── */
export interface EmailDraft {
  id: string;
  to: string;
  subject: string;
  body: string;
  original_email?: string;
  created_at: string;
  session_id: string;
}

export const emailDrafts = {
  list: () => get<{ drafts: EmailDraft[] }>("/email/drafts"),
  send: (draftId: string) => post(`/email/drafts/${draftId}/send`),
  delete: (draftId: string) => del(`/email/drafts/${draftId}`),
};

/* ─── Stats ─── */
export const stats = {
  usage: () => get("/stats/usage"),
  costControls: () => get("/stats/cost-controls"),
  updateCostControls: (body: any) => post("/stats/cost-controls", body),
};

/* ─── Skills ─── */
export const skills = {
  list: () => get<{ skills: any[] }>("/agent/skills"),
  run: (name: string) => post(`/agent/skills/${encodeURIComponent(name)}/run`),
};

/* ─── Screen Awareness ─── */
export const screen = {
  status: () => get<{ available: boolean; screenshot_path: string | null }>("/screen/status"),
  analyze: (body?: {
    prompt?: string;
    detail_level?: "brief" | "detailed";
    include_window_context?: boolean;
    send_to_telegram?: boolean;
    telegram_caption?: string;
  }) => post<{
    screenshot_path: string;
    screenshot_meta?: {
      captured_at?: string;
      width?: number;
      height?: number;
      left?: number;
      top?: number;
      display_count?: number;
    };
    active_window: { process: string; title: string };
    description: string;
    detail_level?: "brief" | "detailed";
    telegram_sent?: boolean;
  }>("/screen/analyze", body ?? {}),
};

/* ─── Chat sessions ─── */
export const chatSessions = {
  list: () => get("/chat/sessions"),
  history: (sessionId: string) => get(`/chat/history/${sessionId}`),
};

export interface PersonSummary {
  person_id: string;
  canonical_name: string;
  relationship_to_user: string;
  interaction_count: number;
  last_interaction_at: string;
  recent_interaction_summary: string;
  suppressed: boolean;
  emails: string[];
  phones: string[];
  handles: string[];
  consent_state: string;
  review_required: boolean;
  identifier_verified: boolean;
}

export interface PersonRecord extends PersonSummary {
  owner_id: string;
  aliases: string[];
  confidence: number;
  observed_facts: Array<{ kind: string; value: string; confidence: number; source: string }>;
  inferred_traits: Array<{ kind: string; value: string; confidence: number; source: string }>;
  preferences: string[];
  emotional_tone: string;
  source_refs: string[];
  created_at: string;
  updated_at: string;
}

export interface SocialBrief {
  person: PersonSummary | null;
  brief: string;
  open_loops: Array<{ task_id: string; title: string; source: string; created_at: string; updated_at: string; resolved: boolean }>;
}

export interface PeopleReview {
  review_id: string;
  status: string;
  match_reason: string;
  candidate_person_id: string;
  existing_person_id: string;
  display_name: string;
  source: string;
  session_id: string;
  artifacts: Record<string, any>;
  created_at: string;
  updated_at: string;
  resolution?: string;
  resolution_reason?: string;
}

export interface PersonExport {
  generated_at: string;
  person: PersonRecord;
  interactions: any[];
  tasks: any[];
  reviews: PeopleReview[];
  audit: any[];
}

export interface SocialHealth {
  schema_version: number;
  updated_at: string;
  review_backlog_count: number;
  blocked_people_count: number;
  person_count: number;
  interaction_count: number;
  integrity_ok: boolean;
  warnings: string[];
}

export const people = {
  list: (query = "", includeSuppressed = false) =>
    get<{ people: PersonSummary[] }>(`/people?query=${encodeURIComponent(query)}&include_suppressed=${includeSuppressed ? "true" : "false"}`),
  lookup: (query: string) => get<{ people: PersonSummary[] }>(`/people/lookup?query=${encodeURIComponent(query)}`),
  get: (personId: string) => get<PersonRecord>(`/people/${personId}`),
  interactions: (personId: string) => get<{ interactions: any[] }>(`/people/${personId}/interactions`),
  audit: (personId: string) => get<{ audit: any[] }>(`/people/${personId}/audit`),
  exportRecord: (personId: string) => get<PersonExport>(`/people/${personId}/export`),
  reviewQueue: (status = "pending") => get<{ reviews: PeopleReview[] }>(`/people/review-queue?status=${encodeURIComponent(status)}`),
  merge: (primaryPersonId: string, duplicatePersonId: string, reason = "") =>
    post<{ person: PersonRecord }>("/people/merge", { primary_person_id: primaryPersonId, duplicate_person_id: duplicatePersonId, reason }),
  resolveReview: (reviewId: string, action: string, targetPersonId = "", reason = "") =>
    post<{ review: PeopleReview; person?: PersonRecord | PersonSummary }>(`/people/review-queue/${reviewId}/resolve`, { action, target_person_id: targetPersonId, reason }),
  suppress: (personId: string, suppressed: boolean, reason = "") =>
    post<{ person: PersonSummary }>(`/people/${personId}/suppress`, { suppressed, reason }),
  remove: (personId: string, reason = "") => del(`/people/${personId}${reason ? `?reason=${encodeURIComponent(reason)}` : ""}`),
  socialBrief: (opts: { personId?: string; query?: string }) => {
    const params = new URLSearchParams();
    if (opts.personId) params.set("person_id", opts.personId);
    if (opts.query) params.set("query", opts.query);
    return get<SocialBrief>(`/social/brief?${params.toString()}`);
  },
  health: () => get<SocialHealth>("/social/health"),
  rebuild: () => post<SocialHealth>("/social/admin/rebuild", {}),
  graphSnapshot: () => get<{ updated_at: string; nodes: any[]; edges: any[] }>("/social/graph/snapshot"),
};

/* ─── Agent SSE streaming ─── */
export interface AgentStreamCallbacks {
  onActivity?: (step: string, message: string) => void;
  onThinking?: (title: string, content: string, confidence: string) => void;
  onChunk?: (text: string) => void;
  onAudio?: (base64: string) => void;
  onClientAction?: (action: string, data: any) => void;
  onMetadata?: (mode: string, sessionId: string) => void;
  onDone?: (sessionId: string) => void;
  onError?: (msg: string) => void;
}

export function agentStream(
  message: string,
  sessionId: string | null,
  callbacks: AgentStreamCallbacks,
  opts?: { tts?: boolean; mode?: string }
): AbortController {
  const ctrl = new AbortController();
  const headers = authHeaders();
  const endpoint = opts?.mode === "realtime" ? "/chat/realtime/stream" : "/agent/stream";

  const body: any = { message, tts: opts?.tts ?? false };
  if (sessionId) body.session_id = sessionId;

  fetch(`${getBaseUrl()}${endpoint}`, {
    method: "POST",
    headers,
    credentials: "include",
    body: JSON.stringify(body),
    signal: ctrl.signal,
  })
    .then(async (res) => {
      if (!res.ok) {
        if (res.status === 401) notifyAuthRequired();
        callbacks.onError?.(`HTTP ${res.status}`);
        return;
      }
      const reader = res.body!.getReader();
      const decoder = new TextDecoder();
      let buf = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const lines = buf.split("\n");
        buf = lines.pop()!;
        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          const raw = line.slice(6).trim();
          if (!raw || raw === "[DONE]") continue;
          try {
            const ev = JSON.parse(raw);
            if (ev.type) {
              switch (ev.type) {
                case "activity":
                  callbacks.onActivity?.(ev.step, ev.message);
                  break;
                case "thinking":
                  callbacks.onThinking?.(ev.title, ev.content, ev.confidence);
                  break;
                case "chunk":
                  callbacks.onChunk?.(ev.chunk);
                  break;
                case "audio":
                  callbacks.onAudio?.(ev.audio);
                  break;
                case "client_action":
                  callbacks.onClientAction?.(ev.action, ev);
                  break;
                case "metadata":
                  callbacks.onMetadata?.(ev.mode, ev.session_id);
                  break;
                case "done":
                  callbacks.onDone?.(ev.session_id);
                  break;
                case "error":
                  callbacks.onError?.(ev.error);
                  break;
              }
            } else {
              if (ev.chunk) callbacks.onChunk?.(ev.chunk);
              if (ev.audio) callbacks.onAudio?.(ev.audio);
              if (ev.search_results) callbacks.onActivity?.("searching", "Search complete");
              if (ev.session_id && !ev.chunk && !ev.audio) callbacks.onMetadata?.("realtime", ev.session_id);
              if (ev.done === true) callbacks.onDone?.(ev.session_id || "");
              if (ev.error) callbacks.onError?.(ev.error);
            }
          } catch {}
        }
      }
    })
    .catch((err) => {
      if (err.name !== "AbortError") callbacks.onError?.(err.message);
    });

  return ctrl;
}

/* ─── Voice call WebSocket ─── */
export function openCallSocket(): WebSocket {
  const base = getBaseUrl();
  if (base) {
    const socketUrl = base.replace(/^http:/i, "ws:").replace(/^https:/i, "wss:");
    return new WebSocket(`${socketUrl}/voice/call`);
  }
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  const url = `${proto}//${location.host}/voice/call`;
  return new WebSocket(url);
}

/* ─── Finance Tracker ─── */
export interface Expense {
  id: string;
  amount: number;
  category: string;
  description: string;
  date: string;
  source: string;
}

export interface Budget {
  id: string;
  category: string;
  amount: number;
  month: string;
  alert_threshold: number;
}

export interface MonthlyBreakdown {
  month: string;
  total: number;
  by_category: Record<string, number>;
  budget_status: Record<string, { budget: number; spent: number; remaining: number; percent_used: number; alert: boolean }>;
}

export interface SpendingAlert {
  type: string;
  category: string;
  message: string;
  spent: number;
  budget: number;
  remaining: number;
}

export interface TrendMonth {
  month: string;
  total: number;
  by_category: Record<string, number>;
}

export const finance = {
  addExpense: (text: string) => post<Expense>("/finance/expenses", { text }),
  addExpenseManual: (amount: number, category: string, description: string, date?: string) =>
    post<Expense>("/finance/expenses", { amount, category, description, date }),
  listExpenses: (month?: string, category?: string) =>
    get<Expense[]>(`/finance/expenses${month || category ? "?" + new URLSearchParams({ month: month || "", category: category || "" }).toString() : ""}`),
  deleteExpense: (id: string) => del(`/finance/expenses/${id}`),
  setBudget: (category: string, amount: number, month: string, alertThreshold?: number) =>
    post<Budget>("/finance/budgets", { category, amount, month, alert_threshold: alertThreshold ?? 0.8 }),
  listBudgets: (month?: string) => get<Budget[]>(`/finance/budgets${month ? `?month=${month}` : ""}`),
  getBreakdown: (month: string) => get<MonthlyBreakdown>(`/finance/breakdown?month=${month}`),
  getAlerts: (month?: string) => get<SpendingAlert[]>(`/finance/alerts${month ? `?month=${month}` : ""}`),
  getTrends: (months?: number) => get<TrendMonth[]>(`/finance/trends${months ? `?months=${months}` : ""}`),
  getCategories: () => get<string[]>("/finance/categories"),
};

/* ─── Triggers / Automation ─── */
export interface Trigger {
  id: string;
  name: string;
  description: string;
  enabled: boolean;
  sources: TriggerSource[];
  conditions: TriggerCondition[];
  actions: TriggerAction[];
  cooldown_seconds: number;
  max_executions_per_hour: number;
  quiet_hours?: { start: number; end: number };
  created_at: string;
  updated_at: string;
  last_triggered?: string;
  execution_count: number;
  error_count: number;
  status: string;
}

export interface TriggerSource {
  type: "schedule" | "webhook" | "event" | "manual";
  cron?: string;
  natural_time?: string;
  webhook_path?: string;
  event?: string;
  condition?: string;
}

export interface TriggerCondition {
  type: "simple" | "time" | "regex" | "json";
  expr: string;
}

export interface TriggerAction {
  type: "notification" | "run_skill" | "webhook" | "reminder" | "email" | "llm" | "delay" | "log" | "browser_scrape" | "browser_navigate" | "screenshot" | "http_request" | "shell_command" | "python_code" | "file_operation" | "condition" | "switch";
  params: Record<string, any>;
  retry_on_fail?: boolean;
  max_retries?: number;
}

export interface ExecutionRecord {
  trigger_id: string;
  trigger_name: string;
  timestamp: string;
  source: string;
  conditions_met: boolean;
  actions_executed: string[];
  success: boolean;
  error?: string;
  duration_ms: number;
}

export const triggers = {
  list: () => get<{ triggers: Trigger[] }>("/triggers"),
  get: (id: string) => get<{ trigger: Trigger }>(`/triggers/${id}`),
  create: (trigger: Partial<Trigger>) => post<{ trigger: Trigger }>("/triggers", trigger),
  update: (id: string, trigger: Partial<Trigger>) => put<{ trigger: Trigger }>(`/triggers/${id}`, trigger),
  delete: (id: string) => del(`/triggers/${id}`),
  enable: (id: string) => post(`/triggers/${id}/enable`),
  disable: (id: string) => post(`/triggers/${id}/disable`),
  trigger: (id: string, context?: Record<string, any>) => post(`/triggers/${id}/trigger`, context || {}),
  webhook: (path: string, payload: any) => post(`/triggers/webhook/${path}`, payload),
  history: (limit?: number) => get<{ history: ExecutionRecord[] }>(`/triggers/history${limit ? `?limit=${limit}` : ""}`),
  events: () => get<{ events: string[] }>("/triggers/events"),
  createFromNLP: (text: string) => post<{ trigger: Trigger }>("/triggers/from-natural-language", { text }),
};

// Workflow API (Tier 4.3)
export interface Workflow {
  id: string;
  name: string;
  description?: string;
  enabled: boolean;
  created_at: string;
  updated_at: string;
  steps: WorkflowStep[];
  variables?: WorkflowVariableDef[];
  tags: string[];
  last_executed?: string;
  execution_count: number;
  error_count: number;
}

export interface WorkflowStep {
  id: string;
  name?: string;
  description?: string;
  action: TriggerAction;
  next_steps: string[];
  conditions?: TriggerCondition;
  output_mapping?: Record<string, string>;
  retry_on_error?: RetryPolicy;
  timeout_seconds?: number;
  on_error?: "continue" | "stop" | "retry";
}

export interface WorkflowVariableDef {
  name: string;
  type: "string" | "number" | "boolean" | "object" | "array";
  description?: string;
  default?: any;
  required?: boolean;
}

export interface WorkflowExecution {
  id: string;
  workflow_id: string;
  status: "pending" | "running" | "completed" | "failed" | "cancelled";
  started_at?: string;
  finished_at?: string;
  inputs: Record<string, any>;
  step_results: Record<string, any>;
  duration_seconds?: number;
  steps_executed: number;
  steps_total: number;
  error_message?: string;
  error_step_id?: string;
}

export interface WorkflowExecuteRequest {
  variables?: Record<string, any>;
  test_mode?: boolean;
}

export interface WorkflowExecuteResponse {
  execution_id: string;
  status: string;
  result?: Record<string, any>;
  error?: string;
  duration_seconds?: number;
}

export interface WorkflowListResponse {
  workflows: Workflow[];
  total?: number;
}

export const workflows = {
  list: (limit: number = 100, offset: number = 0) => 
    get<WorkflowListResponse>(`/workflows?limit=${limit}&offset=${offset}`),
  
  get: (id: string) => get<{ workflow: Workflow }>(`/workflows/${id}`),
  
  create: (workflow: Partial<Workflow>) => 
    post<{ workflow: Workflow }>("/workflows", workflow),
  
  createFromNL: (description: string) =>
    post<{ workflow_id: string; workflow: any; message: string }>("/workflows/from-natural-language", { description }),
  
  update: (id: string, workflow: Partial<Workflow>) => 
    put<{ workflow: Workflow }>(`/workflows/${id}`, workflow),
  
  delete: (id: string) => del(`/workflows/${id}`),
  
  execute: (id: string, request?: WorkflowExecuteRequest) => 
    post<WorkflowExecuteResponse>(`/workflows/${id}/execute`, request || {}),
  
  getExecutions: (id: string, limit: number = 50) => 
    get<{ executions: WorkflowExecution[] }>(`/workflows/${id}/executions?limit=${limit}`),
  
  getExecution: (executionId: string) =>
    get<{ execution: WorkflowExecution }>(`/workflows/executions/${executionId}`),

  getExecutionStatus: (executionId: string) =>
    get<{ status: string; execution: WorkflowExecution }>(`/workflows/executions/${executionId}/status`),

  cancelExecution: (executionId: string) =>
    post<{ ok: boolean; execution_id: string; status: string }>(`/workflows/executions/${executionId}/cancel`),
};

