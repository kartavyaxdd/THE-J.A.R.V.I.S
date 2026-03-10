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
  Layers,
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
            <div key={`code-${li}`} className="my-2 rounded-xl overflow-hidden border border-white/[0.06]">
              {codeLang && (
                <div className="px-3 py-1.5 bg-white/[0.03] border-b border-white/[0.04] text-[9px] text-white/20 font-mono uppercase tracking-wider">
                  {codeLang}
                </div>
              )}
              <pre className="p-3 bg-white/[0.015] overflow-x-auto">
                <code className="text-[11px] text-[#00D4FF]/70 font-mono leading-relaxed">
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
            <span key={pi} className="text-white/80" style={{ fontWeight: 600 }}>{part}</span>
          ) : (
            <span key={pi}>{formatInlineCode(part)}</span>
          )
        );
      } else {
        formatted = formatInlineCode(line);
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
            pi % 2 === 1 ? <span key={pi} className="text-white/80" style={{ fontWeight: 600 }}>{part}</span> : <span key={pi}>{part}</span>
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
        elements.push(<p key={`p-${li}`} className="text-white/25 italic">{formatted.slice(1, -1)}</p>);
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
        <code key={i} className="px-1.5 py-0.5 rounded bg-white/[0.05] text-[#00D4FF]/70 font-mono text-[10px]">{part}</code>
      ) : (
        <span key={i}>{part}</span>
      )
    );
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className={`flex ${isUser ? "justify-end" : "justify-start"} group`}
    >
      <div className={`max-w-[75%] ${isUser ? "items-end" : "items-start"} flex flex-col gap-1`}>
        {message.activity && (
          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-[#F59E0B]/5 border border-[#F59E0B]/10 mb-1">
            {React.createElement(activityIcons[message.activity.type] || Loader2, { className: "w-3 h-3 text-[#F59E0B]/60" })}
            <span className="text-[10px] text-[#F59E0B]/60">{message.activity.text}</span>
          </motion.div>
        )}
        {message.thinkingSteps && message.thinkingSteps.length > 0 && (
          <div className="mb-1 w-full">
            <button onClick={() => setStepsOpen((v) => !v)} className="flex items-center gap-1.5 text-[10px] text-white/20 hover:text-white/35 transition-colors">
              {stepsOpen ? <ChevronDown className="w-3 h-3" /> : <ChevronRight className="w-3 h-3" />}
              <Sparkles className="w-3 h-3 text-[#7C6AEF]/40" />
              <span>{message.thinkingSteps.length} thinking step{message.thinkingSteps.length > 1 ? "s" : ""}</span>
            </button>
            <AnimatePresence>
              {stepsOpen && (
                <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} className="overflow-hidden">
                  <div className="mt-1.5 space-y-1.5 pl-4 border-l border-[#7C6AEF]/10">
                    {message.thinkingSteps.map((step) => (
                      <div key={step.id} className="p-2 rounded-lg bg-[#7C6AEF]/[0.04] border border-[#7C6AEF]/[0.06]">
                        <div className="flex items-center gap-2 mb-0.5">
                          <span className="text-[10px] text-[#7C6AEF]/60">{step.title}</span>
                          <div className="w-1.5 h-1.5 rounded-full" style={{ backgroundColor: step.confidence >= 90 ? "#51CF66" : step.confidence >= 70 ? "#FCC419" : "#FF6B6B" }} />
                        </div>
                        <p className="text-[10px] text-white/25">{step.content}</p>
                      </div>
                    ))}
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        )}
        <div className={`relative rounded-2xl px-4 py-3 ${isUser ? "bg-[#7C6AEF]/10 border border-[#7C6AEF]/15 rounded-br-md" : "bg-white/[0.03] border border-white/[0.06] rounded-bl-md"}`}>
          <div className="text-[12px] text-white/55 leading-relaxed space-y-1">{renderContent(message.content)}</div>
          <button onClick={copyText} className="absolute -bottom-3 right-2 p-1 rounded-md bg-[#0A0A0F] border border-white/[0.06] text-white/15 hover:text-white/40 opacity-0 group-hover:opacity-100 transition-all">
            {copied ? <Check className="w-3 h-3 text-[#4ECDC4]" /> : <Copy className="w-3 h-3" />}
          </button>
        </div>
        <span className={`text-[9px] text-white/10 px-2 ${isUser ? "text-right" : "text-left"}`}>
          {message.timestamp.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" })}
        </span>
      </div>
    </motion.div>
  );
}

function TypingIndicator() {
  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} className="flex justify-start">
      <div className="flex items-center gap-2 px-4 py-3 rounded-2xl rounded-bl-md bg-white/[0.03] border border-white/[0.06]">
        <div className="flex items-center gap-1">
          {[0, 1, 2].map((i) => (
            <motion.div key={i} className="w-1.5 h-1.5 rounded-full bg-[#7C6AEF]" animate={{ opacity: [0.3, 1, 0.3], scale: [0.85, 1, 0.85] }} transition={{ duration: 1, repeat: Infinity, delay: i * 0.2 }} />
          ))}
        </div>
        <span className="text-[10px] text-white/20">JARVIS is thinking...</span>
      </div>
    </motion.div>
  );
}

function ActivityBanner({ text }: { text: string }) {
  return (
    <motion.div initial={{ opacity: 0, y: 5 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="flex justify-start">
      <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-[#F59E0B]/5 border border-[#F59E0B]/10">
        <Loader2 className="w-3 h-3 text-[#F59E0B]/60 animate-spin" />
        <span className="text-[10px] text-[#F59E0B]/60">{text}</span>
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
      <div className="flex items-center justify-between px-6 py-2.5 border-b border-white/[0.03] flex-shrink-0">
        <div className="flex items-center gap-1">
          <button onClick={() => { setShowHistory((v) => !v); if (!showHistory) loadHistory(); }} className={`p-1.5 rounded-lg transition-colors ${showHistory ? "text-[#00D4FF] bg-[#00D4FF]/10" : "text-white/15 hover:text-white/30"}`}>
            <History className="w-3.5 h-3.5" />
          </button>
          {/* Email Draft Indicator - always visible but highlights when drafts exist */}
          <button 
            onClick={handleViewDraft} 
            className={`p-1.5 rounded-lg transition-colors relative ${hasDrafts ? "text-[#00D4FF] bg-[#00D4FF]/10" : "text-white/15 hover:text-white/30"}`} 
            title={hasDrafts ? "View email draft" : "No pending drafts"}
          >
            <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
            </svg>
            {hasDrafts && <span className="absolute -top-0.5 -right-0.5 w-2 h-2 bg-[#00D4FF] rounded-full animate-pulse" />}
          </button>
          {sessionId && (
            <button onClick={startNewChat} className="ml-1 px-2 py-1 text-[10px] text-white/20 hover:text-white/40 hover:bg-white/[0.03] rounded-lg transition-colors">
              + New Chat
            </button>
          )}
        </div>
        <div className="flex items-center bg-white/[0.03] border border-white/[0.06] rounded-xl p-0.5 relative">
          <motion.div
            className="absolute top-0.5 bottom-0.5 rounded-lg bg-white/[0.06]"
            animate={{ left: mode === "general" ? "2px" : "50%", width: "calc(50% - 2px)" }}
            transition={{ duration: 0.2, ease: "easeInOut" }}
          />
          <button onClick={() => setMode("general")} className={`relative z-10 flex items-center gap-1.5 px-3 py-1.5 text-[11px] rounded-lg transition-colors ${mode === "general" ? "text-white/70" : "text-white/25 hover:text-white/40"}`}>
            <MessageCircle className="w-3 h-3" />General
          </button>
          <button onClick={() => setMode("realtime")} className={`relative z-10 flex items-center gap-1.5 px-3 py-1.5 text-[11px] rounded-lg transition-colors ${mode === "realtime" ? "text-white/70" : "text-white/25 hover:text-white/40"}`}>
            <Globe className="w-3 h-3" />Realtime
          </button>
        </div>
        <div className="w-8" />
      </div>

      {/* Chat History Panel */}
      <AnimatePresence>
        {showHistory && (
          <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} className="border-b border-white/[0.04] overflow-hidden">
            <div className="max-h-64 overflow-y-auto p-3 space-y-1">
              {loadingSessions && <p className="text-[11px] text-white/20 text-center py-4">Loading...</p>}
              {!loadingSessions && sessions.length === 0 && <p className="text-[11px] text-white/20 text-center py-4">No previous chats</p>}
              {sessions.map((s) => (
                <button
                  key={s.session_id}
                  onClick={() => loadSession(s.session_id)}
                  className={`w-full text-left px-3 py-2 rounded-lg hover:bg-white/[0.04] transition-colors ${sessionId === s.session_id ? "bg-white/[0.04] border border-[#7C6AEF]/15" : ""}`}
                >
                  <p className="text-[11px] text-white/50 truncate">{s.preview}</p>
                  <div className="flex items-center gap-2 mt-0.5">
                    <span className="text-[9px] text-white/15 font-mono">{s.message_count} msgs</span>
                    {s.device_name && <span className="text-[9px] text-white/10">{s.device_name}</span>}
                    {s.updated_at && <span className="text-[9px] text-white/10">{new Date(s.updated_at * 1000).toLocaleDateString()}</span>}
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
          <div className="relative z-10 h-full flex flex-col items-center justify-center">
            <motion.div initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.5 }} className="flex w-full max-w-4xl flex-col items-center gap-6 py-12">
              <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-[#7C6AEF]/15 to-[#00D4FF]/10 border border-[#7C6AEF]/15 flex items-center justify-center">
                <Layers className="w-7 h-7 text-[#7C6AEF]/50" />
              </div>
              <div className="text-center space-y-1.5 max-w-md">
                <h2 className="text-xl text-white/80 tracking-wide">{greetingByTime()}</h2>
                <p className="text-sm text-white/25">How may I assist you today?</p>
              </div>
              <div className="flex flex-wrap items-center justify-center gap-2 mt-2 max-w-2xl">
                {quickChips.map((chip) => (
                  <motion.button key={chip.label} whileHover={{ scale: 1.02 }} whileTap={{ scale: 0.97 }} onClick={() => sendMessage(chip.label)} className="flex items-center gap-2 px-4 py-2 rounded-xl bg-white/[0.03] border border-white/[0.06] hover:bg-white/[0.05] hover:border-white/[0.1] transition-all">
                    <chip.icon className="w-3.5 h-3.5 text-[#7C6AEF]/50" />
                    <span className="text-[11px] text-white/40">{chip.label}</span>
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
      <div className="flex-shrink-0 border-t border-white/[0.04] bg-[#0A0A0F]/90 backdrop-blur-xl px-6 py-3">
        <div className="max-w-3xl mx-auto">
          <AnimatePresence>
            {attachedImage && (
              <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} className="mb-2">
                <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-white/[0.03] border border-white/[0.06]">
                  <ImageIcon className="w-3 h-3 text-[#7C6AEF]/50" />
                  <span className="text-[10px] text-white/40">{attachedImage}</span>
                  <button onClick={() => setAttachedImage(null)} className="p-0.5 text-white/20 hover:text-white/50 transition-colors"><X className="w-3 h-3" /></button>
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
                className="w-full resize-none bg-white/[0.03] border border-white/[0.06] rounded-xl px-4 py-2.5 pr-32 text-[12px] text-white placeholder-white/15 focus:outline-none focus:border-[#7C6AEF]/20 focus:bg-white/[0.04] transition-all leading-relaxed"
                style={{ minHeight: 42 }}
              />
              <div className="absolute right-2 bottom-1.5 flex items-center gap-0.5">
                <input ref={fileInputRef} type="file" accept="image/*" className="hidden" onChange={handleFileChange} />
                <button onClick={handleImageAttach} className="p-1.5 text-white/15 hover:text-white/35 transition-colors rounded-lg hover:bg-white/[0.03]"><Paperclip className="w-3.5 h-3.5" /></button>
                <button onClick={toggleVoiceCall} className={`p-1.5 rounded-lg transition-colors ${micActive ? "text-[#FF6B6B] bg-[#FF6B6B]/10" : "text-white/15 hover:text-white/35 hover:bg-white/[0.03]"}`}>
                  {micActive ? <MicOff className="w-3.5 h-3.5" /> : <Mic className="w-3.5 h-3.5" />}
                </button>
                <button onClick={() => setTtsEnabled((v) => !v)} className={`p-1.5 rounded-lg transition-colors ${ttsEnabled ? "text-[#4ECDC4] bg-[#4ECDC4]/10" : "text-white/15 hover:text-white/35 hover:bg-white/[0.03]"}`}>
                  {ttsEnabled ? <Volume2 className="w-3.5 h-3.5" /> : <VolumeX className="w-3.5 h-3.5" />}
                </button>
                  <motion.button
                  id="send-button"
                  whileTap={{ scale: 0.9 }}
                  onClick={() => sendMessage()}
                  disabled={(required && checked && !authenticated) || (!input.trim() && !attachedImage)}
                  className={`p-1.5 rounded-lg transition-all ${input.trim() || attachedImage ? "text-white bg-[#7C6AEF]/20 hover:bg-[#7C6AEF]/30" : "text-white/10 cursor-not-allowed"}`}
                >
                  <Send className="w-3.5 h-3.5" />
                </motion.button>
              </div>
            </div>
          </div>
          <div className="flex items-center justify-between mt-1.5 px-1">
            <div className="flex items-center gap-2">
              <span className="text-[9px] text-white/10">{mode === "general" ? "General Mode" : "Realtime Mode"}</span>
              {micActive && <span className="text-[9px] text-[#FF6B6B]/55">Voice: {voiceState}</span>}
              {mode === "realtime" && (
                <span className="text-[9px] text-[#4ECDC4]/30 flex items-center gap-1"><Globe className="w-2.5 h-2.5" />Web search active</span>
              )}
            </div>
            <span className="text-[9px] text-white/10 font-mono">{input.length.toLocaleString()} / 32,000</span>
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
