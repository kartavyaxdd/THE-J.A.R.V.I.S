import React, { useState, useRef, useEffect, useCallback } from "react";
import { motion, AnimatePresence } from "motion/react";
import {
  Send,
  Paperclip,
  Mic,
  MicOff,
  Volume2,
  VolumeX,
  Copy,
  Check,
  Globe,
  MessageCircle,
  Sparkles,
  Search as SearchIcon,
  Code,
  Clock,
  ChevronDown,
  ChevronRight,
  Loader2,
  X,
  Image as ImageIcon,
  History,
  Monitor,
} from "lucide-react";
import { agentStream, chatSessions, type AgentStreamCallbacks, emailDrafts, type EmailDraft, settings as settingsApi } from "@/lib/api";
import { copyText as copyToDesktopClipboard } from "@/lib/desktop";
import { useAuth } from "@/lib/auth";
import { EmailDraftModal } from "../components/EmailDraftModal";
import { JarvisOrb, type JarvisOrbState } from "../components/JarvisOrb";
import { VoiceCallManager, type VoiceRuntimeState } from "@/lib/voiceCallManager";

interface ThinkingStep {
  id: string;
  title: string;
  content: string;
  confidence: number;
}

interface ActivityIndicator {
  type: string;
  text: string;
}

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: Date;
  thinkingSteps?: ThinkingStep[];
  activity?: ActivityIndicator;
}

type ChatMode = "general" | "realtime";

interface SessionInfo {
  session_id: string;
  preview?: string;
  message_count?: number;
  updated_at?: number;
  device_name?: string;
}

const greetingByTime = () => {
  const h = new Date().getHours();
  if (h < 12) return "Good morning.";
  if (h < 17) return "Good afternoon.";
  return "Good evening.";
};

const quickChips = [
  { label: "What can you do?", icon: Sparkles },
  { label: "Summarize my day", icon: Clock },
  { label: "Write some code", icon: Code },
  { label: "Search the web", icon: Globe },
  { label: "What's on my screen?", icon: Monitor },
];

const activityIcons: Record<string, React.ElementType> = {
  searching: SearchIcon,
  coding: Code,
  remembering: Clock,
  thinking: Sparkles,
  executing: Loader2,
  analyzing_screen: Monitor,
};

function confidenceToNum(c: string): number {
  if (c === "high") return 95;
  if (c === "medium") return 75;
  return 50;
}

const orbThinkingSteps = new Set([
  "routing",
  "routed",
  "thinking",
  "searching",
  "remembering",
  "generating",
  "synthesizing",
]);

const orbActionSteps = new Set([
  "tool_chain",
  "tool_chain_done",
  "tool_start",
  "tool_done",
  "automation",
  "automation_done",
  "code",
  "code_done",
  "executing",
  "analyzing_screen",
]);

function resolveOrbState(
  voiceState: VoiceRuntimeState,
  isTyping: boolean,
  currentActivityType: string | null,
  orbError: string | null,
): JarvisOrbState {
  if (orbError) return "error";
  if (voiceState === "speaking") return "speaking";
  if (voiceState === "listening" || voiceState === "wake" || voiceState === "idle") return "listening";
  if (voiceState === "processing" || voiceState === "reconnecting") return "thinking";
  if (currentActivityType && orbActionSteps.has(currentActivityType)) return "acting";
  if (currentActivityType && orbThinkingSteps.has(currentActivityType)) return "thinking";
  if (isTyping) return "thinking";
  return "idle";
}

/* ═══════════════════════════════════════════
   Sub-components
   ═══════════════════════════════════════════ */

function MessageBubble({ message }: { message: ChatMessage }) {
  const [copied, setCopied] = useState(false);
  const [stepsOpen, setStepsOpen] = useState(false);
  const isUser = message.role === "user";

  const copyText = () => {
    void copyToDesktopClipboard(message.content)
      .then(() => {
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
      })
      .catch(() => undefined);
  };

  const renderContent = (text: string) => {
    const lines = text.split("\n");
    const elements: React.ReactNode[] = [];
    let inCodeBlock = false;
    let codeLines: string[] = [];
    let codeLang = "";

    lines.forEach((line, li) => {
      if (line.startsWith("```")) {
        if (!inCodeBlock) {
          inCodeBlock = true;
          codeLang = line.slice(3).trim();
          codeLines = [];
        } else {
          inCodeBlock = false;
          elements.push(
            <div
              key={`code-${li}`}
              className="my-3 overflow-hidden rounded-[1.05rem] border shadow-[var(--app-shadow-sm)]"
              style={{
                borderColor: "var(--app-border)",
                background: "color-mix(in srgb, var(--app-surface-inverse) 5%, var(--app-surface-strong))",
              }}
            >
              {codeLang && (
                <div
                  className="border-b px-3 py-1.5 text-[9px] font-mono uppercase tracking-[0.24em]"
                  style={{
                    borderColor: "var(--app-border)",
                    color: "var(--app-text-faint)",
                    background: "color-mix(in srgb, var(--app-surface) 72%, transparent)",
                  }}
                >
                  {codeLang}
                </div>
              )}
              <pre className="overflow-x-auto p-3">
                <code className="text-[11px] font-mono leading-relaxed" style={{ color: "var(--app-accent-strong)" }}>
                  {codeLines.join("\n")}
                </code>
              </pre>
            </div>
          );
        }
        return;
      }
      if (inCodeBlock) { codeLines.push(line); return; }
      if (line.trim() === "") { elements.push(<div key={`br-${li}`} className="h-2" />); return; }

      let formatted: React.ReactNode = line;
      const boldParts = line.split(/\*\*(.*?)\*\*/g);
      if (boldParts.length > 1) {
        formatted = boldParts.map((part, pi) =>
          pi % 2 === 1 ? (
            <span key={pi} className="font-semibold text-[color:var(--app-text)]">{part}</span>
          ) : (
            <span key={pi}>{formatInlineCode(part)}</span>
          )
        );
      } else {
        formatted = formatInlineCode(line);
      }

      if (line.match(/^[-*]\s/)) {
        const listText = line.replace(/^[-*]\s/, "");
        const listParts = listText.split(/\*\*(.*?)\*\*/g);
        const listFormatted =
          listParts.length > 1
            ? listParts.map((part, pi) =>
                pi % 2 === 1 ? (
                  <span key={pi} className="font-semibold text-[color:var(--app-text)]">{part}</span>
                ) : (
                  <span key={pi}>{formatInlineCode(part)}</span>
                ),
              )
            : formatInlineCode(listText);
        elements.push(
          <div key={`li-${li}`} className="flex items-start gap-2 pl-1">
            <span className="mt-0.5 text-[color:var(--app-accent)]">•</span>
            <span>{listFormatted}</span>
          </div>
        );
        return;
      }

      if (line.match(/^[-*]\s/)) {
        elements.push(
          <div key={`li-${li}`} className="flex items-start gap-2 pl-1">
            <span className="text-[#7C6AEF]/50 mt-0.5">·</span>
            <span>{formatted}</span>
          </div>
        );
        return;
      }
      if (line.match(/^\d+\.\s/)) {
        const num = line.match(/^(\d+)\./)?.[1];
        const rest = line.replace(/^\d+\.\s/, "");
        const rp = rest.split(/\*\*(.*?)\*\*/g);
        const rf = rp.length > 1
          ? rp.map((part, pi) =>
            pi % 2 === 1 ? <span key={pi} className="font-semibold text-[color:var(--app-text)]">{part}</span> : <span key={pi}>{formatInlineCode(part)}</span>
          )
          : rest;
        elements.push(
          <div key={`ol-${li}`} className="flex items-start gap-2 pl-1">
            <span className="text-[#00D4FF]/40 text-[10px] mt-0.5 w-3">{num}.</span>
            <span>{rf}</span>
          </div>
        );
        return;
      }
      if (typeof formatted === "string" && formatted.startsWith("*") && formatted.endsWith("*")) {
        elements.push(<p key={`p-${li}`} className="italic text-[color:var(--app-text-faint)]">{formatted.slice(1, -1)}</p>);
        return;
      }
      elements.push(<p key={`p-${li}`}>{formatted}</p>);
    });
    return elements;
  };

  function formatInlineCode(text: string): React.ReactNode {
    const parts = text.split(/`([^`]+)`/g);
    if (parts.length <= 1) return text;
    return parts.map((part, i) =>
      i % 2 === 1 ? (
        <code
          key={i}
          className="rounded-md px-1.5 py-0.5 font-mono text-[10px]"
          style={{
            color: "var(--app-accent-strong)",
            background: "color-mix(in srgb, var(--app-accent) 12%, transparent)",
          }}
        >
          {part}
        </code>
      ) : (
        <span key={i}>{part}</span>
      )
    );
  }

  const bubbleStyle = isUser
    ? {
        background: "color-mix(in srgb, var(--app-accent) 14%, var(--app-surface-strong))",
        borderColor: "color-mix(in srgb, var(--app-accent) 24%, var(--app-border))",
      }
    : {
        background: "var(--app-surface-strong)",
        borderColor: "var(--app-border)",
      };

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className={`group flex ${isUser ? "justify-end" : "justify-start"}`}
    >
      <div className={`flex max-w-[75%] flex-col gap-1 ${isUser ? "items-end" : "items-start"}`}>
        {message.activity && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            className="mb-1 flex items-center gap-2 rounded-full px-3 py-1.5"
            style={{
              background: "color-mix(in srgb, var(--app-warning) 12%, transparent)",
              border: "1px solid color-mix(in srgb, var(--app-warning) 24%, transparent)",
            }}
          >
            {React.createElement(activityIcons[message.activity.type] || Loader2, {
              className: "h-3 w-3 text-[color:var(--app-warning)]",
            })}
            <span className="text-[10px]" style={{ color: "var(--app-warning)" }}>
              {message.activity.text}
            </span>
          </motion.div>
        )}
        {message.thinkingSteps && message.thinkingSteps.length > 0 && (
          <div className="mb-1 w-full">
            <button
              onClick={() => setStepsOpen((v) => !v)}
              className="flex items-center gap-1.5 text-[10px] transition-colors hover:text-[color:var(--app-text)]"
              style={{ color: "var(--app-text-faint)" }}
            >
              {stepsOpen ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
              <Sparkles className="h-3 w-3 text-[color:var(--app-accent)]" />
              <span>{message.thinkingSteps.length} thinking step{message.thinkingSteps.length > 1 ? "s" : ""}</span>
            </button>
            <AnimatePresence>
              {stepsOpen && (
                <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} className="overflow-hidden">
                  <div className="mt-1.5 space-y-1.5 border-l pl-4" style={{ borderColor: "var(--app-border)" }}>
                    {message.thinkingSteps.map((step) => (
                      <div
                        key={step.id}
                        className="rounded-[1rem] border p-2.5"
                        style={{
                          borderColor: "var(--app-border)",
                          background: "var(--app-surface-quiet)",
                        }}
                      >
                        <div className="mb-0.5 flex items-center gap-2">
                          <span className="text-[10px] text-[color:var(--app-text)]">{step.title}</span>
                          <div
                            className="h-1.5 w-1.5 rounded-full"
                            style={{
                              backgroundColor:
                                step.confidence >= 90 ? "var(--app-success)" : step.confidence >= 70 ? "var(--app-warning)" : "var(--app-danger)",
                            }}
                          />
                        </div>
                        <p className="text-[10px] text-[color:var(--app-text-soft)]">{step.content}</p>
                      </div>
                    ))}
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        )}
        <div
          className={`relative rounded-[1.5rem] border px-4 py-3 shadow-[var(--app-shadow-sm)] ${
            isUser ? "rounded-br-[0.55rem]" : "rounded-bl-[0.55rem]"
          }`}
          style={bubbleStyle}
        >
          <div className="space-y-1 text-[13px] leading-7 text-[color:var(--app-text-soft)]">{renderContent(message.content)}</div>
          <button
            onClick={copyText}
            className="jarvis-icon-button absolute -bottom-3 right-2 rounded-lg border px-2 py-1 text-[color:var(--app-text-faint)] opacity-0 transition-all group-hover:opacity-100"
            style={{ background: "var(--app-surface-strong)", borderColor: "var(--app-border)" }}
          >
            {copied ? <Check className="h-3 w-3 text-[color:var(--app-success)]" /> : <Copy className="h-3 w-3" />}
          </button>
        </div>
        <span className={`px-2 text-[9px] text-[color:var(--app-text-faint)] ${isUser ? "text-right" : "text-left"}`}>
          {message.timestamp.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" })}
        </span>
      </div>
    </motion.div>
  );
}

function TypingIndicator() {
  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} className="flex justify-start">
      <div
        className="flex items-center gap-2 rounded-[1.5rem] rounded-bl-[0.55rem] border px-4 py-3 shadow-[var(--app-shadow-sm)]"
        style={{ background: "var(--app-surface-strong)", borderColor: "var(--app-border)" }}
      >
        <div className="flex items-center gap-1">
          {[0, 1, 2].map((i) => (
            <motion.div
              key={i}
              className="h-1.5 w-1.5 rounded-full bg-[color:var(--app-accent)]"
              animate={{ opacity: [0.3, 1, 0.3], scale: [0.85, 1, 0.85] }}
              transition={{ duration: 1, repeat: Infinity, delay: i * 0.2 }}
            />
          ))}
        </div>
        <span className="text-[10px] text-[color:var(--app-text-soft)]">Jarvis is thinking fast...</span>
      </div>
    </motion.div>
  );
}

function ActivityBanner({ text }: { text: string }) {
  return (
    <motion.div initial={{ opacity: 0, y: 5 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="flex justify-start">
      <div
        className="flex items-center gap-2 rounded-full px-3 py-1.5"
        style={{
          background: "color-mix(in srgb, var(--app-warning) 12%, transparent)",
          border: "1px solid color-mix(in srgb, var(--app-warning) 22%, transparent)",
        }}
      >
        <Loader2 className="h-3 w-3 animate-spin text-[color:var(--app-warning)]" />
        <span className="text-[10px]" style={{ color: "var(--app-warning)" }}>
          {text}
        </span>
      </div>
    </motion.div>
  );
}

/* ═══════════════════════════════════════════
   Main Chat Component
   ═══════════════════════════════════════════ */

export function Chat() {
  const { checked, required, authenticated } = useAuth();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [mode, setMode] = useState<ChatMode>("general");
  const [isTyping, setIsTyping] = useState(false);
  const [ttsEnabled, setTtsEnabled] = useState(false);
  const [micActive, setMicActive] = useState(false);
  const [voiceState, setVoiceState] = useState<VoiceRuntimeState>("off");
  const [attachedImage, setAttachedImage] = useState<string | null>(null);
  const [currentActivity, setCurrentActivity] = useState<string | null>(null);
  const [currentActivityType, setCurrentActivityType] = useState<string | null>(null);
  const [orbError, setOrbError] = useState<string | null>(null);
  const [orbPulseKey, setOrbPulseKey] = useState(0);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const [sessions, setSessions] = useState<SessionInfo[]>([]);
  const [loadingSessions, setLoadingSessions] = useState(false);
  
  // Email Draft State
  const [currentDraft, setCurrentDraft] = useState<EmailDraft | null>(null);
  const [showDraftModal, setShowDraftModal] = useState(false);

  const chatEndRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const pendingThinkingRef = useRef<ThinkingStep[]>([]);
  const pendingActivityRef = useRef<ActivityIndicator | null>(null);
  const pendingTextRef = useRef("");
  const audioQueueRef = useRef<HTMLAudioElement[]>([]);
  const playingRef = useRef(false);
  const currentAudioRef = useRef<HTMLAudioElement | null>(null);
  const voiceManagerRef = useRef<VoiceCallManager | null>(null);

  const playNextAudio = useCallback(() => {
    const q = audioQueueRef.current;
    if (q.length === 0) {
      playingRef.current = false;
      currentAudioRef.current = null;
      return;
    }
    playingRef.current = true;
    const a = q.shift()!;
    currentAudioRef.current = a;
    a.onended = () => {
      currentAudioRef.current = null;
      playNextAudio();
    };
    a.play().catch(() => playNextAudio());
  }, []);

  const stopAudioPlayback = useCallback(() => {
    try {
      if (currentAudioRef.current) {
        currentAudioRef.current.pause();
        currentAudioRef.current.currentTime = 0;
        currentAudioRef.current.src = "";
      }
    } catch {}
    currentAudioRef.current = null;
    audioQueueRef.current = [];
    playingRef.current = false;
  }, []);

  const triggerOrbPulse = useCallback(() => {
    setOrbPulseKey((prev) => prev + 1);
  }, []);

  const scrollToBottom = useCallback(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, []);

  useEffect(() => { scrollToBottom(); }, [messages, isTyping, currentActivity, scrollToBottom]);

  useEffect(() => {
    return () => {
      voiceManagerRef.current?.stop();
      voiceManagerRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
      textareaRef.current.style.height = Math.min(textareaRef.current.scrollHeight, 160) + "px";
    }
  }, [input]);

  // Poll for email drafts - just check if any exist, don't auto-show
  const [hasDrafts, setHasDrafts] = useState(false);
  useEffect(() => {
    let mounted = true;
    const checkDrafts = async () => {
      try {
        const data = await emailDrafts.list();
        if (!mounted) return;

        const hasPending = (data.drafts?.length ?? 0) > 0;
        setHasDrafts(hasPending);

        // If modal is open for a draft that no longer exists, close it.
        if (showDraftModal && currentDraft) {
          const exists = (data.drafts || []).some((d) => d.id === currentDraft.id);
          if (!exists) {
            setShowDraftModal(false);
            setCurrentDraft(null);
          }
        }
      } catch (e) {
        console.error("Draft check failed:", e);
      }
    };
    checkDrafts();
    const interval = setInterval(checkDrafts, 5000); // Check every 5 seconds
    return () => { mounted = false; clearInterval(interval); };
  }, [showDraftModal, currentDraft]);

  const handleViewDraft = async () => {
    try {
      const data = await emailDrafts.list();
      if (data.drafts?.length > 0) {
        setCurrentDraft(data.drafts[0]);
        setShowDraftModal(true);
      } else {
        setHasDrafts(false);
        setCurrentDraft(null);
        setShowDraftModal(false);
      }
    } catch {}
  };

  const handleSendDraft = async () => {
    if (!currentDraft) return;
    try {
      await emailDrafts.send(currentDraft.id);
      setShowDraftModal(false);
      setCurrentDraft(null);
      setHasDrafts(false);
    } catch (e) { console.error(e); }
  };

  const handleDiscardDraft = async () => {
    if (!currentDraft) return;
    try {
      await emailDrafts.delete(currentDraft.id);
      setShowDraftModal(false);
      setCurrentDraft(null);
      setHasDrafts(false);
    } catch (e) { console.error(e); }
  };

  const loadHistory = useCallback(async () => {
    setLoadingSessions(true);
    try {
      const data = await chatSessions.list();
      const arr = Array.isArray(data) ? data : data?.sessions || [];
      setSessions(arr.map((s: any) => ({
        session_id: s.session_id,
        preview: s.preview || s.last_message || s.session_id,
        message_count: s.message_count ?? s.messages?.length ?? 0,
        updated_at: s.updated_at,
        device_name: s.device_name,
      })));
    } catch { setSessions([]); }
    setLoadingSessions(false);
  }, []);

  const loadSession = useCallback(async (sid: string) => {
    try {
      const data = await chatSessions.history(sid);
      const msgs = data?.messages || [];
      setMessages(msgs.map((m: any, i: number) => ({
        id: `loaded-${i}-${Date.now()}`,
        role: m.role,
        content: m.content,
        timestamp: new Date(),
      })));
      setSessionId(sid);
      setShowHistory(false);
    } catch { }
  }, []);

  const startNewChat = useCallback(() => {
    setMessages([]);
    setSessionId(null);
    setShowHistory(false);
    pendingTextRef.current = "";
    pendingThinkingRef.current = [];
    pendingActivityRef.current = null;
    setCurrentActivity(null);
    setCurrentActivityType(null);
    setOrbError(null);
  }, []);

  const sendMessage = (text?: string) => {
    if (required && checked && !authenticated) {
      window.dispatchEvent(new CustomEvent("jarvis-auth-required"));
      return;
    }

    const content = text || input.trim();
    if (!content && !attachedImage) return;

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      content: attachedImage ? `${content}\n\n[Image attached]` : content,
      timestamp: new Date(),
    };

    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setAttachedImage(null);
    setIsTyping(true);
    setCurrentActivity(null);
    setCurrentActivityType("thinking");
    setOrbError(null);
    triggerOrbPulse();

    if (textareaRef.current) textareaRef.current.style.height = "auto";

    pendingThinkingRef.current = [];
    pendingActivityRef.current = null;
    pendingTextRef.current = "";

    const callbacks: AgentStreamCallbacks = {
      onActivity(step, message) {
        setCurrentActivity(message);
        setCurrentActivityType(step);
        pendingActivityRef.current = { type: step, text: message };
        triggerOrbPulse();
      },
      onThinking(title, content, confidence) {
        pendingThinkingRef.current = [
          ...pendingThinkingRef.current,
          { id: `t-${Date.now()}-${Math.random()}`, title, content, confidence: confidenceToNum(confidence) },
        ];
        setCurrentActivityType("thinking");
        triggerOrbPulse();
      },
      onChunk(chunk) {
        setIsTyping(false);
        setCurrentActivity(null);
        setCurrentActivityType(null);
        pendingTextRef.current += chunk;
        const txt = pendingTextRef.current;
        const steps = [...pendingThinkingRef.current];
        const act = pendingActivityRef.current;
        setMessages((prev) => {
          const last = prev[prev.length - 1];
          if (last && last.id === "streaming") {
            return [...prev.slice(0, -1), { ...last, content: txt, thinkingSteps: steps, activity: act ?? undefined }];
          }
          return [
            ...prev,
            { id: "streaming", role: "assistant", content: txt, timestamp: new Date(), thinkingSteps: steps, activity: act ?? undefined },
          ];
        });
      },
      onAudio(base64) {
        const audio = new Audio(`data:audio/mp3;base64,${base64}`);
        audioQueueRef.current.push(audio);
        if (!playingRef.current) playNextAudio();
        triggerOrbPulse();
      },
      onMetadata(_mode, sid) {
        if (sid) setSessionId(sid);
      },
      onDone(sid) {
        if (sid) setSessionId(sid);
        setIsTyping(false);
        setCurrentActivity(null);
        setCurrentActivityType(null);
        setOrbError(null);
        setMessages((prev) =>
          prev.map((m) => (m.id === "streaming" ? { ...m, id: `a-${Date.now()}` } : m))
        );
      },
      onError(msg) {
        setIsTyping(false);
        setCurrentActivity(null);
        setCurrentActivityType(null);
        setOrbError(msg);
        triggerOrbPulse();
        setMessages((prev) => [
          ...prev.filter((m) => m.id !== "streaming"),
          { id: `err-${Date.now()}`, role: "assistant", content: `⚠ Error: ${msg}`, timestamp: new Date() },
        ]);
      },
    };

    abortRef.current = agentStream(content, sessionId, callbacks, {
      tts: ttsEnabled,
      mode: mode === "realtime" ? "realtime" : undefined,
    });
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (required && checked && !authenticated) {
      return;
    }
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  // Hotkey release trigger for external Whispr (Ctrl + Windows Key)
  useEffect(() => {
    const pressedKeys = new Set<string>();
    let sendTimeout: any = null;

    const onGlobalKeyDown = (e: KeyboardEvent) => {
      pressedKeys.add(e.key);
    };

    const onGlobalKeyUp = (e: KeyboardEvent) => {
      const isCtrl = pressedKeys.has("Control");
      const isWin = pressedKeys.has("Meta") || pressedKeys.has("OS");

      if (isCtrl && isWin && (e.key === "Control" || e.key === "Meta" || e.key === "OS")) {
        // Combo released
        if (sendTimeout) clearTimeout(sendTimeout);
        sendTimeout = setTimeout(() => {
          const sendBtn = document.getElementById("send-button") as HTMLButtonElement;
          if (sendBtn && !sendBtn.disabled) {
            sendBtn.click();
          }
        }, 1000);
      }
      pressedKeys.delete(e.key);
    };

    window.addEventListener("keydown", onGlobalKeyDown);
    window.addEventListener("keyup", onGlobalKeyUp);
    return () => {
      window.removeEventListener("keydown", onGlobalKeyDown);
      window.removeEventListener("keyup", onGlobalKeyUp);
      if (sendTimeout) clearTimeout(sendTimeout);
    };
  }, []);

  const handleImageAttach = () => fileInputRef.current?.click();
  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) setAttachedImage(file.name);
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const hasMessages = messages.length > 0;
  const orbState = resolveOrbState(voiceState, isTyping, currentActivityType, orbError);

  const toggleVoiceCall = async () => {
    if (micActive) {
      stopAudioPlayback();
      voiceManagerRef.current?.stop();
      voiceManagerRef.current = null;
      setMicActive(false);
      setVoiceState("off");
      setCurrentActivity(null);
      setOrbError(null);
      return;
    }

    const mgr = new VoiceCallManager({
      onState: (s) => {
        setVoiceState(s);
        if (s !== "error") {
          setOrbError(null);
        }
        if (s === "idle") setCurrentActivity("Listening for wake word…");
        else if (s === "wake") setCurrentActivity("Wake word detected.");
        else if (s === "listening") setCurrentActivity("Listening…");
        else if (s === "processing") setCurrentActivity("Processing voice command…");
        else if (s === "speaking") setCurrentActivity("Speaking…");
        else if (s === "reconnecting") setCurrentActivity("Reconnecting voice…");
        else if (s === "off") {
          stopAudioPlayback();
          setCurrentActivity(null);
          setMicActive(false);
          voiceManagerRef.current?.stop();
          voiceManagerRef.current = null;
        }
        triggerOrbPulse();
      },
      onEvent: (ev) => {
        if (ev.type === "final_transcript" && ev.text && !ev.deduped) {
          setMessages((prev) => [
            ...prev,
            { id: `vu-${Date.now()}`, role: "user", content: ev.text, timestamp: new Date() },
          ]);
          triggerOrbPulse();
        } else if (ev.type === "response_text" && ev.text) {
          setMessages((prev) => [
            ...prev,
            { id: `va-${Date.now()}`, role: "assistant", content: ev.text, timestamp: new Date() },
          ]);
          triggerOrbPulse();
        } else if (ev.type === "audio_chunk" && ev.audio) {
          const audio = new Audio(`data:audio/mp3;base64,${ev.audio}`);
          audioQueueRef.current.push(audio);
          if (!playingRef.current) playNextAudio();
          triggerOrbPulse();
        } else if (ev.type === "interrupted") {
          stopAudioPlayback();
        }
      },
      onError: (message) => {
        setVoiceState("error");
        setCurrentActivity(`Voice error: ${message}`);
        setOrbError(message);
        triggerOrbPulse();
      },
    });

    try {
      await mgr.start();
      voiceManagerRef.current = mgr;
      setMicActive(true);
    } catch {
      mgr.stop();
      setMicActive(false);
    }
  };

  useEffect(() => {
    let cancelled = false;
    const maybeAutoStart = async () => {
      try {
        const payload = await settingsApi.get();
        const s = payload?.settings || payload || {};
        if (cancelled) return;
        if (s.voice_enabled && s.auto_listen && !micActive) {
          await toggleVoiceCall();
        }
      } catch {
        // ignore settings fetch failure for voice autostart
      }
    };
    maybeAutoStart();
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div className="h-full flex flex-col">
      {/* Sub-header: Mode switch + History */}
      <div className="flex flex-shrink-0 items-center justify-between border-b px-6 py-4" style={{ borderColor: "var(--app-border)" }}>
        <div className="flex items-center gap-1">
          <button
            onClick={() => { setShowHistory((v) => !v); if (!showHistory) loadHistory(); }}
            className={`jarvis-icon-button h-9 w-9 rounded-full border ${showHistory ? "text-[color:var(--app-accent)]" : "text-[color:var(--app-text-faint)]"}`}
            style={{
              borderColor: showHistory ? "color-mix(in srgb, var(--app-accent) 26%, var(--app-border))" : "var(--app-border)",
              background: showHistory ? "color-mix(in srgb, var(--app-accent) 12%, var(--app-surface-strong))" : "var(--app-surface)",
            }}
          >
            <History className="w-3.5 h-3.5" />
          </button>
          {/* Email Draft Indicator - always visible but highlights when drafts exist */}
          <button 
            onClick={handleViewDraft} 
            className={`jarvis-icon-button relative h-9 w-9 rounded-full border ${hasDrafts ? "text-[color:var(--app-accent)]" : "text-[color:var(--app-text-faint)]"}`}
            style={{
              borderColor: hasDrafts ? "color-mix(in srgb, var(--app-accent) 26%, var(--app-border))" : "var(--app-border)",
              background: hasDrafts ? "color-mix(in srgb, var(--app-accent) 12%, var(--app-surface-strong))" : "var(--app-surface)",
            }}
            title={hasDrafts ? "View email draft" : "No pending drafts"}
          >
            <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
            </svg>
            {hasDrafts && <span className="absolute -right-0.5 -top-0.5 h-2.5 w-2.5 rounded-full bg-[color:var(--app-accent)] shadow-[0_0_0_4px_color-mix(in_srgb,var(--app-surface-strong)_70%,transparent)]" />}
          </button>
          {sessionId && (
            <button onClick={startNewChat} className="jarvis-button-ghost ml-1 rounded-full px-3 py-2 text-[11px]">
              + New Chat
            </button>
          )}
        </div>
        <div className="jarvis-tab-switch relative">
          <motion.div
            className="absolute bottom-0.5 top-0.5 rounded-[0.95rem]"
            style={{ background: "color-mix(in srgb, var(--app-accent) 10%, var(--app-surface-strong))" }}
            animate={{ left: mode === "general" ? "2px" : "50%", width: "calc(50% - 2px)" }}
            transition={{ duration: 0.2, ease: "easeInOut" }}
          />
          <button onClick={() => setMode("general")} className={`jarvis-tab-button relative z-10 ${mode === "general" ? "is-active" : ""}`}>
            <MessageCircle className="w-3 h-3" />General
          </button>
          <button onClick={() => setMode("realtime")} className={`jarvis-tab-button relative z-10 ${mode === "realtime" ? "is-active" : ""}`}>
            <Globe className="w-3 h-3" />Realtime
          </button>
        </div>
        <div className="w-8" />
      </div>

      {/* Chat History Panel */}
      <AnimatePresence>
        {showHistory && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            className="overflow-hidden border-b"
            style={{ borderColor: "var(--app-border)" }}
          >
            <div className="jarvis-scroll max-h-64 space-y-2 p-3">
              {loadingSessions && <p className="py-4 text-center text-[11px] text-[color:var(--app-text-faint)]">Loading…</p>}
              {!loadingSessions && sessions.length === 0 && <p className="py-4 text-center text-[11px] text-[color:var(--app-text-faint)]">No previous chats</p>}
              {sessions.map((s) => (
                <button
                  key={s.session_id}
                  onClick={() => loadSession(s.session_id)}
                  className="jarvis-list-row w-full rounded-[1.15rem] border px-3 py-3 text-left transition-colors"
                  style={{
                    borderColor:
                      sessionId === s.session_id
                        ? "color-mix(in srgb, var(--app-accent) 24%, var(--app-border))"
                        : "var(--app-border)",
                    background:
                      sessionId === s.session_id
                        ? "color-mix(in srgb, var(--app-accent) 10%, var(--app-surface-strong))"
                        : "var(--app-surface-quiet)",
                  }}
                >
                  <p className="truncate text-[12px] text-[color:var(--app-text)]">{s.preview}</p>
                  <div className="mt-1 flex items-center gap-2">
                    <span className="text-[9px] font-mono text-[color:var(--app-text-faint)]">{s.message_count} msgs</span>
                    {s.device_name && <span className="text-[9px] text-[color:var(--app-text-faint)]">{s.device_name}</span>}
                    {s.updated_at && <span className="text-[9px] text-[color:var(--app-text-faint)]">{new Date(s.updated_at * 1000).toLocaleDateString()}</span>}
                  </div>
                </button>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Chat area */}
      <div className="relative flex-1 overflow-y-auto px-6 py-4">
        <div className="pointer-events-none absolute inset-0 overflow-hidden">
          <div className={hasMessages ? "jarvis-chat-orb jarvis-chat-orb--thread" : "jarvis-chat-orb jarvis-chat-orb--welcome"}>
            <JarvisOrb state={orbState} pulseKey={orbPulseKey} variant={hasMessages ? "ambient" : "hero"} />
          </div>
        </div>
        {!hasMessages ? (
          <div className="relative z-10 flex h-full flex-col items-center justify-center">
            <motion.div initial={{ opacity: 0, scale: 0.96 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.5 }} className="flex w-full max-w-4xl flex-col items-center gap-8 py-12">
              <div
                className="flex h-16 w-16 items-center justify-center rounded-[1.7rem] border shadow-[var(--app-shadow-sm)]"
                style={{
                  borderColor: "color-mix(in srgb, var(--app-accent) 20%, var(--app-border))",
                  background: "linear-gradient(135deg, color-mix(in srgb, var(--app-accent) 12%, var(--app-surface-strong)) 0%, var(--app-surface-strong) 100%)",
                }}
              >
                <Sparkles className="h-7 w-7 text-[color:var(--app-accent)]" />
              </div>
              <div className="max-w-2xl space-y-3 text-center">
                <p className="jarvis-page-kicker">Conversation</p>
                <h2 className="text-3xl tracking-[-0.04em] text-[color:var(--app-text)] sm:text-4xl">
                  {greetingByTime()} Let&apos;s make today feel lighter.
                </h2>
                <p className="mx-auto max-w-xl text-sm leading-7 text-[color:var(--app-text-soft)] sm:text-[15px]">
                  Ask for a quick answer, plan the day, search live information, or hand me a task that needs the full Jarvis stack.
                </p>
              </div>
              <div className="mt-2 flex max-w-2xl flex-wrap items-center justify-center gap-2.5">
                {quickChips.map((chip) => (
                  <motion.button key={chip.label} whileHover={{ scale: 1.02 }} whileTap={{ scale: 0.98 }} onClick={() => sendMessage(chip.label)} className="jarvis-chip">
                    <chip.icon className="h-3.5 w-3.5 text-[color:var(--app-accent)]" />
                    <span>{chip.label}</span>
                  </motion.button>
                ))}
              </div>
              <p className="text-[10px] text-white/10 mt-6">{mode === "general" ? "General Mode — LLM chat" : "Realtime Mode — Live web search + LLM"}</p>
            </motion.div>
          </div>
        ) : (
          <div className="relative z-10 max-w-4xl mx-auto">
            <div className="space-y-5 max-w-3xl mx-auto pt-6">
              {messages.map((msg) => (
                <MessageBubble key={msg.id} message={msg} />
              ))}
              <AnimatePresence>
                {currentActivity && <ActivityBanner text={currentActivity} />}
              </AnimatePresence>
              <AnimatePresence>{isTyping && !currentActivity && <TypingIndicator />}</AnimatePresence>
              <div ref={chatEndRef} />
            </div>
          </div>
        )}
      </div>

      {/* Input bar */}
      <div
        className="flex-shrink-0 border-t px-6 py-4"
        style={{
          borderColor: "var(--app-border)",
          background: "color-mix(in srgb, var(--app-surface) 82%, transparent)",
          backdropFilter: "blur(22px)",
        }}
      >
        <div className="max-w-3xl mx-auto">
          <AnimatePresence>
            {attachedImage && (
              <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} className="mb-2">
                <div
                  className="inline-flex items-center gap-2 rounded-full border px-3 py-1.5"
                  style={{ background: "var(--app-surface-strong)", borderColor: "var(--app-border)" }}
                >
                  <ImageIcon className="h-3 w-3 text-[color:var(--app-accent)]" />
                  <span className="text-[10px] text-[color:var(--app-text-soft)]">{attachedImage}</span>
                  <button onClick={() => setAttachedImage(null)} className="rounded-full p-0.5 text-[color:var(--app-text-faint)] transition-colors hover:text-[color:var(--app-text)]"><X className="w-3 h-3" /></button>
                </div>
              </motion.div>
            )}
          </AnimatePresence>
          <div className="flex items-end gap-2">
            <div className="flex-1 relative">
              <textarea
                ref={textareaRef}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Ask Jarvis anything..."
                maxLength={32000}
                rows={1}
                className="jarvis-textarea w-full resize-none rounded-[1.5rem] px-4 py-3 pr-32 text-[13px] leading-relaxed"
                style={{ minHeight: 42 }}
              />
              <div className="absolute bottom-2 right-2 flex items-center gap-1">
                <input ref={fileInputRef} type="file" accept="image/*" className="hidden" onChange={handleFileChange} />
                <button onClick={handleImageAttach} className="jarvis-icon-button h-9 w-9 rounded-full text-[color:var(--app-text-faint)]"><Paperclip className="w-3.5 h-3.5" /></button>
                <button
                  onClick={toggleVoiceCall}
                  className={`jarvis-icon-button h-9 w-9 rounded-full ${micActive ? "text-[color:var(--app-danger)]" : "text-[color:var(--app-text-faint)]"}`}
                  style={micActive ? { background: "color-mix(in srgb, var(--app-danger) 12%, var(--app-surface-strong))" } : undefined}
                >
                  {micActive ? <MicOff className="w-3.5 h-3.5" /> : <Mic className="w-3.5 h-3.5" />}
                </button>
                <button
                  onClick={() => setTtsEnabled((v) => !v)}
                  className={`jarvis-icon-button h-9 w-9 rounded-full ${ttsEnabled ? "text-[color:var(--app-success)]" : "text-[color:var(--app-text-faint)]"}`}
                  style={ttsEnabled ? { background: "color-mix(in srgb, var(--app-success) 12%, var(--app-surface-strong))" } : undefined}
                >
                  {ttsEnabled ? <Volume2 className="w-3.5 h-3.5" /> : <VolumeX className="w-3.5 h-3.5" />}
                </button>
                  <motion.button
                  id="send-button"
                  whileTap={{ scale: 0.9 }}
                  onClick={() => sendMessage()}
                  disabled={(required && checked && !authenticated) || (!input.trim() && !attachedImage)}
                  className={`flex h-9 w-9 items-center justify-center rounded-full transition-all ${
                    input.trim() || attachedImage ? "jarvis-button-primary" : "cursor-not-allowed border border-[color:var(--app-border)] bg-[color:var(--app-surface)] text-[color:var(--app-text-faint)] opacity-50"
                  }`}
                >
                  <Send className="w-3.5 h-3.5" />
                </motion.button>
              </div>
            </div>
          </div>
          <div className="mt-2 flex items-center justify-between px-1">
            <div className="flex items-center gap-2">
              <span className="text-[9px] text-[color:var(--app-text-faint)]">{mode === "general" ? "General mode" : "Realtime mode"}</span>
              {micActive && <span className="text-[9px] text-[color:var(--app-danger)]">Voice: {voiceState}</span>}
              {mode === "realtime" && (
                <span className="flex items-center gap-1 text-[9px] text-[color:var(--app-success)]"><Globe className="w-2.5 h-2.5" />Web search active</span>
              )}
            </div>
            <span className="jarvis-mono text-[9px] text-[color:var(--app-text-faint)]">{input.length.toLocaleString()} / 32,000</span>
          </div>
        </div>
      </div>

      {/* Email Draft Modal */}
      <EmailDraftModal
        isOpen={showDraftModal}
        onClose={() => setShowDraftModal(false)}
        onSend={handleSendDraft}
        onDiscard={handleDiscardDraft}
        draft={currentDraft ? { to: currentDraft.to, subject: currentDraft.subject, body: currentDraft.body } : { to: "", subject: "", body: "" }}
      />
    </div>
  );
}
