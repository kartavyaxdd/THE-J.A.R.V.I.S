import { useEffect, useRef, useState } from "react";
import { Send, Paperclip, Mic, Bot, User } from "lucide-react";
import { StatusChip } from "../components/jarvis/StatusChip";
import { formatRelativeTime, jarvisApi, normalizeError, type ChatSessionRecord } from "../lib/jarvis";
import { recordMissionEvent } from "../lib/missionFeed";

interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: string;
}

export function Chat() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [sessionId, setSessionId] = useState<string>("");
  const [sessions, setSessions] = useState<ChatSessionRecord[]>([]);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  useEffect(() => {
    let cancelled = false;

    async function loadSessions() {
      try {
        const response = await jarvisApi.chatSessions();
        if (!cancelled) {
          setSessions(response || []);
        }
      } catch (loadError) {
        if (!cancelled) {
          setError(normalizeError(loadError));
        }
      }
    }

    loadSessions();
    return () => {
      cancelled = true;
    };
  }, []);

  async function handleSend() {
    if (!input.trim()) return;

    setError("");
    const outgoing = input;
    const userMessage: Message = {
      id: Date.now().toString(),
      role: "user",
      content: outgoing,
      timestamp: new Date().toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" }),
    };

    setMessages((prev) => [...prev, userMessage]);
    setInput("");
    setLoading(true);

    try {
      const response = await jarvisApi.chat(outgoing, sessionId || undefined);
      setSessionId(response.session_id);
      setMessages((prev) => [
        ...prev,
        {
          id: `${Date.now()}-assistant`,
          role: "assistant",
          content: response.response,
          timestamp: new Date().toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" }),
        },
      ]);
      recordMissionEvent({
        category: "chat",
        status: "success",
        title: "Chat response received",
        description: response.response,
        source: "chat",
      });
      const updatedSessions = await jarvisApi.chatSessions();
      setSessions(updatedSessions || []);
    } catch (sendError) {
      const message = normalizeError(sendError);
      setError(message);
      setMessages((prev) => [
        ...prev,
        {
          id: `${Date.now()}-assistant-error`,
          role: "assistant",
          content: "The backend could not complete that request.",
          timestamp: new Date().toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" }),
        },
      ]);
      recordMissionEvent({
        category: "chat",
        status: "error",
        title: "Chat request failed",
        description: message,
        source: "chat",
      });
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="h-full flex flex-col">
      <div className="flex items-center justify-between px-4 pt-12 pb-3 border-b border-[rgba(255,255,255,0.06)] shrink-0">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-[#00d4ff] to-[#0088ff] flex items-center justify-center">
            <Bot className="w-4 h-4 text-[#0a0a0f]" />
          </div>
          <div>
            <span className="text-sm text-white" style={{ fontWeight: 500 }}>J.A.R.V.I.S.</span>
          </div>
        </div>
        <StatusChip label={loading ? "Thinking" : `${sessions.length} Sessions`} status={loading ? "active" : "success"} pulse={loading} />
      </div>

      {sessions.length > 0 && (
        <div className="px-4 pt-3 pb-2 shrink-0 overflow-x-auto">
          <div className="flex gap-2">
            {sessions.slice(0, 5).map((session) => (
              <button
                key={session.session_id}
                onClick={() => setSessionId(session.session_id)}
                className={`shrink-0 px-3 py-2 rounded-xl border text-left ${
                  sessionId === session.session_id
                    ? "bg-[rgba(0,212,255,0.08)] border-[rgba(0,212,255,0.16)]"
                    : "bg-[rgba(255,255,255,0.02)] border-[rgba(255,255,255,0.04)]"
                }`}
              >
                <div className="text-[11px] text-[#e2e2ea] truncate max-w-[180px]">{session.preview || "Recent session"}</div>
                <div className="text-[9px] text-[#4a4a5e] mt-0.5">
                  {session.device_name || "Unknown device"} • {formatRelativeTime(session.modified || session.created_at)}
                </div>
              </button>
            ))}
          </div>
        </div>
      )}

      {error && (
        <div className="px-4 shrink-0">
          <div className="px-3 py-2 rounded-xl bg-[rgba(255,184,0,0.08)] border border-[rgba(255,184,0,0.12)] text-[11px] text-[#ffb800]">
            {error}
          </div>
        </div>
      )}

      <div className="flex-1 overflow-y-auto px-4 py-4 space-y-4">
        {messages.length === 0 && (
          <div className="px-4 py-10 rounded-2xl bg-[#151520] border border-[rgba(255,255,255,0.04)] text-center">
            <div className="text-sm text-white">Connected to live chat backend</div>
            <div className="text-[11px] text-[#6b6b80] mt-1">Send a message to start a real Jarvis session.</div>
          </div>
        )}

        {messages.map((msg) => (
          <div key={msg.id} className={`flex gap-2.5 ${msg.role === "user" ? "justify-end" : ""}`}>
            {msg.role === "assistant" && (
              <div className="w-6 h-6 rounded-md bg-gradient-to-br from-[#00d4ff] to-[#0088ff] flex items-center justify-center shrink-0 mt-1">
                <Bot className="w-3 h-3 text-[#0a0a0f]" />
              </div>
            )}
            <div className={`max-w-[80%] ${msg.role === "user" ? "order-first" : ""}`}>
              <div
                className={`px-3 py-2.5 rounded-2xl text-[13px] leading-relaxed ${
                  msg.role === "user"
                    ? "bg-[rgba(0,212,255,0.1)] text-[#e2e2ea] border border-[rgba(0,212,255,0.15)] rounded-br-md"
                    : "bg-[#151520] text-[#c8c8d8] border border-[rgba(255,255,255,0.04)] rounded-bl-md"
                }`}
              >
                {msg.content.split("\n").map((line, index) => (
                  <p key={index} className={index > 0 ? "mt-1.5" : ""}>{line}</p>
                ))}
              </div>

              <div className="flex items-center gap-1 mt-1 px-1">
                <span className="text-[9px] text-[#3a3a4e]">{msg.timestamp}</span>
              </div>
            </div>
            {msg.role === "user" && (
              <div className="w-6 h-6 rounded-full bg-gradient-to-br from-[#8b5cf6] to-[#0088ff] flex items-center justify-center shrink-0 mt-1">
                <User className="w-3 h-3 text-white" />
              </div>
            )}
          </div>
        ))}

        {loading && (
          <div className="px-3 py-2 rounded-2xl bg-[#151520] text-[12px] text-[#6b6b80] border border-[rgba(255,255,255,0.04)] max-w-[75%]">
            Jarvis is processing your request…
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <div className="px-4 pb-4 pt-2 shrink-0">
        <div className="flex items-end gap-2 bg-[#151520] border border-[rgba(255,255,255,0.06)] rounded-2xl px-3 py-2.5 focus-within:border-[rgba(0,212,255,0.2)]">
          <button className="p-1 text-[#6b6b80] shrink-0">
            <Paperclip className="w-4 h-4" />
          </button>
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleSend();
              }
            }}
            placeholder="Message..."
            rows={1}
            className="flex-1 bg-transparent text-[#e2e2ea] placeholder-[#4a4a5e] outline-none text-sm resize-none max-h-24"
          />
          <button className="p-1 text-[#6b6b80] shrink-0">
            <Mic className="w-4 h-4" />
          </button>
          <button onClick={handleSend} className="p-2 rounded-xl bg-[#00d4ff] text-[#0a0a0f] shrink-0">
            <Send className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    </div>
  );
}
