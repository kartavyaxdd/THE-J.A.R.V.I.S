import { useState } from "react";
import { motion, AnimatePresence } from "motion/react";
import { X, Send, Trash2, Pencil } from "lucide-react";

interface EmailDraft {
  to: string;
  subject: string;
  body: string;
}

interface EmailDraftModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSend: () => void;
  onDiscard: () => void;
  onEdit?: () => void;
  draft: EmailDraft;
}

export function EmailDraftModal({
  isOpen,
  onClose,
  onSend,
  onDiscard,
  onEdit,
  draft,
}: EmailDraftModalProps) {
  const [isSending, setIsSending] = useState(false);

  const handleSend = () => {
    setIsSending(true);
    setTimeout(() => {
      setIsSending(false);
      onSend();
    }, 1200);
  };

  return (
    <AnimatePresence>
      {isOpen && (
        <>
          {/* Backdrop */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.3 }}
            className="fixed inset-0 z-40 bg-black/70 backdrop-blur-md"
            onClick={onClose}
          />

          {/* Modal */}
          <motion.div
            initial={{ opacity: 0, scale: 0.9, y: 24 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.9, y: 24 }}
            transition={{ duration: 0.4, ease: [0.16, 1, 0.3, 1] }}
            className="fixed inset-0 z-50 flex items-center justify-center p-4 pointer-events-none"
          >
            <div
              className="pointer-events-auto w-full max-w-[580px] max-h-[70vh] flex flex-col rounded-xl overflow-hidden relative"
              style={{
                background:
                  "linear-gradient(135deg, rgba(0,255,255,0.06) 0%, rgba(10,10,26,0.97) 30%, rgba(10,10,26,0.98) 70%, rgba(0,255,255,0.04) 100%)",
                border: "1px solid rgba(0,255,255,0.3)",
                boxShadow:
                  "0 0 30px rgba(0,255,255,0.15), 0 0 60px rgba(0,255,255,0.05), inset 0 0 30px rgba(0,255,255,0.03), 0 25px 50px -12px rgba(0,0,0,0.6)",
              }}
            >
              {/* Scanline overlay */}
              <div
                className="absolute inset-0 pointer-events-none z-10 opacity-[0.03]"
                style={{
                  backgroundImage:
                    "repeating-linear-gradient(0deg, transparent, transparent 2px, rgba(0,255,255,0.4) 2px, rgba(0,255,255,0.4) 3px)",
                  backgroundSize: "100% 4px",
                  animation: "scanlines 8s linear infinite",
                }}
              />

              {/* Holographic grid pattern overlay */}
              <div
                className="absolute inset-0 pointer-events-none z-[5] opacity-[0.02]"
                style={{
                  backgroundImage:
                    "linear-gradient(rgba(0,255,255,0.3) 1px, transparent 1px), linear-gradient(90deg, rgba(0,255,255,0.3) 1px, transparent 1px)",
                  backgroundSize: "40px 40px",
                }}
              />

              {/* Pulsing border glow */}
              <div
                className="absolute inset-0 pointer-events-none z-[6] rounded-xl"
                style={{
                  border: "1px solid transparent",
                  boxShadow: "0 0 20px rgba(0,255,255,0.12)",
                  animation: "borderPulse 3s ease-in-out infinite",
                }}
              />

              {/* Header */}
              <div className="relative z-20 flex items-center justify-between px-6 py-4 border-b border-cyan-400/20">
                <div className="flex items-center gap-3">
                  {/* Holographic indicator */}
                  <div className="relative flex items-center justify-center w-2.5 h-2.5">
                    <div
                      className="absolute inset-0 rounded-full bg-cyan-400"
                      style={{
                        animation: "dotPulse 2s ease-in-out infinite",
                        boxShadow: "0 0 8px rgba(0,255,255,0.6)",
                      }}
                    />
                    <div className="w-1.5 h-1.5 rounded-full bg-cyan-300" />
                  </div>
                  <span
                    className="text-[10px] tracking-[0.25em] uppercase"
                    style={{ color: "rgba(136,255,255,0.5)" }}
                  >
                    Holographic
                  </span>
                </div>
                <button
                  onClick={onClose}
                  className="flex items-center justify-center w-8 h-8 rounded-lg transition-all duration-200 cursor-pointer group"
                  style={{ color: "rgba(0,255,255,0.4)" }}
                >
                  <X className="w-4 h-4 group-hover:drop-shadow-[0_0_6px_rgba(0,255,255,0.6)] transition-all" style={{ color: "inherit" }} />
                  <style>{`.group:hover { color: rgba(0,255,255,0.9) !important; background: rgba(0,255,255,0.08); }`}</style>
                </button>
              </div>

              {/* Title */}
              <div className="relative z-20 px-6 py-4 text-center border-b border-cyan-400/10">
                <h2
                  className="text-[15px] tracking-[0.2em] uppercase text-white"
                  style={{
                    textShadow: "0 0 20px rgba(0,255,255,0.4), 0 0 40px rgba(0,255,255,0.15)",
                  }}
                >
                  Review Email Draft
                </h2>
              </div>

              {/* Fields */}
              <div className="relative z-20 px-6 pt-4 pb-2 space-y-2.5 border-b border-cyan-400/10">
                {/* To Field */}
                <div
                  className="flex items-center gap-3 px-4 py-2.5 rounded-lg"
                  style={{
                    background: "rgba(0,255,255,0.03)",
                    border: "1px solid rgba(0,255,255,0.1)",
                  }}
                >
                  <span
                    className="text-[11px] tracking-[0.15em] uppercase shrink-0"
                    style={{ color: "#88ffff" }}
                  >
                    To:
                  </span>
                  <span className="text-[13px] text-white/80 truncate font-mono">
                    {draft.to}
                  </span>
                </div>

                {/* Subject Field */}
                <div
                  className="flex items-center gap-3 px-4 py-2.5 rounded-lg mb-2"
                  style={{
                    background: "rgba(0,255,255,0.03)",
                    border: "1px solid rgba(0,255,255,0.1)",
                  }}
                >
                  <span
                    className="text-[11px] tracking-[0.15em] uppercase shrink-0"
                    style={{ color: "#88ffff" }}
                  >
                    Subject:
                  </span>
                  <span className="text-[13px] text-white/80 truncate font-mono">
                    {draft.subject}
                  </span>
                </div>
              </div>

              {/* Body Preview */}
              <div className="relative z-20 flex-1 min-h-0 px-6 py-4">
                <div
                  className="h-full max-h-[220px] overflow-y-auto rounded-lg p-4"
                  style={{
                    background: "rgba(0,255,255,0.02)",
                    border: "1px solid rgba(0,255,255,0.08)",
                    scrollbarWidth: "thin",
                    scrollbarColor: "rgba(0,255,255,0.2) transparent",
                  }}
                >
                  <p
                    className="text-[13px] leading-[1.7] whitespace-pre-wrap font-mono"
                    style={{ color: "rgba(255,255,255,0.7)" }}
                  >
                    {draft.body}
                  </p>
                </div>
              </div>

              {/* Action Buttons */}
              <div className="relative z-20 px-6 py-4 border-t border-cyan-400/15">
                <div className="flex items-center gap-2.5">
                  {/* Send Email */}
                  <button
                    onClick={handleSend}
                    disabled={isSending}
                    className="flex-1 flex items-center justify-center gap-2.5 px-5 py-2.5 rounded-lg text-[12px] tracking-[0.12em] uppercase transition-all duration-200 disabled:opacity-60 cursor-pointer"
                    style={{
                      background: "rgba(0,255,255,0.12)",
                      border: "1px solid rgba(0,255,255,0.35)",
                      color: "#00ffff",
                      boxShadow: "0 0 15px rgba(0,255,255,0.1), inset 0 0 15px rgba(0,255,255,0.05)",
                    }}
                    onMouseEnter={(e) => {
                      e.currentTarget.style.background = "rgba(0,255,255,0.2)";
                      e.currentTarget.style.boxShadow =
                        "0 0 25px rgba(0,255,255,0.25), inset 0 0 20px rgba(0,255,255,0.08)";
                      e.currentTarget.style.borderColor = "rgba(0,255,255,0.5)";
                    }}
                    onMouseLeave={(e) => {
                      e.currentTarget.style.background = "rgba(0,255,255,0.12)";
                      e.currentTarget.style.boxShadow =
                        "0 0 15px rgba(0,255,255,0.1), inset 0 0 15px rgba(0,255,255,0.05)";
                      e.currentTarget.style.borderColor = "rgba(0,255,255,0.35)";
                    }}
                  >
                    {isSending ? (
                      <motion.div
                        animate={{ rotate: 360 }}
                        transition={{ duration: 1, repeat: Infinity, ease: "linear" }}
                        className="w-3.5 h-3.5 border-2 rounded-full"
                        style={{
                          borderColor: "rgba(0,255,255,0.2)",
                          borderTopColor: "#00ffff",
                        }}
                      />
                    ) : (
                      <Send className="w-3.5 h-3.5" />
                    )}
                    {isSending ? "Transmitting..." : "Send Email"}
                  </button>

                  {/* Edit Draft */}
                  {onEdit && (
                    <button
                      onClick={onEdit}
                      className="flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg text-[12px] tracking-[0.1em] uppercase transition-all duration-200 cursor-pointer"
                      style={{
                        background: "rgba(255,102,0,0.08)",
                        border: "1px solid rgba(255,102,0,0.25)",
                        color: "#ff6600",
                      }}
                      onMouseEnter={(e) => {
                        e.currentTarget.style.background = "rgba(255,102,0,0.15)";
                        e.currentTarget.style.boxShadow = "0 0 15px rgba(255,102,0,0.15)";
                        e.currentTarget.style.borderColor = "rgba(255,102,0,0.4)";
                      }}
                      onMouseLeave={(e) => {
                        e.currentTarget.style.background = "rgba(255,102,0,0.08)";
                        e.currentTarget.style.boxShadow = "none";
                        e.currentTarget.style.borderColor = "rgba(255,102,0,0.25)";
                      }}
                    >
                      <Pencil className="w-3.5 h-3.5" />
                      Edit
                    </button>
                  )}

                  {/* Discard */}
                  <button
                    onClick={onDiscard}
                    className="flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg text-[12px] tracking-[0.1em] uppercase transition-all duration-200 cursor-pointer"
                    style={{
                      background: "rgba(255,51,51,0.08)",
                      border: "1px solid rgba(255,51,51,0.25)",
                      color: "#ff3333",
                    }}
                    onMouseEnter={(e) => {
                      e.currentTarget.style.background = "rgba(255,51,51,0.15)";
                      e.currentTarget.style.boxShadow = "0 0 15px rgba(255,51,51,0.15)";
                      e.currentTarget.style.borderColor = "rgba(255,51,51,0.4)";
                    }}
                    onMouseLeave={(e) => {
                      e.currentTarget.style.background = "rgba(255,51,51,0.08)";
                      e.currentTarget.style.boxShadow = "none";
                      e.currentTarget.style.borderColor = "rgba(255,51,51,0.25)";
                    }}
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    Discard
                  </button>
                </div>
              </div>

              {/* Bottom accent line */}
              <div
                className="relative z-20 h-[2px]"
                style={{
                  background:
                    "linear-gradient(90deg, transparent 0%, rgba(0,255,255,0.5) 30%, rgba(0,255,255,0.8) 50%, rgba(0,255,255,0.5) 70%, transparent 100%)",
                  boxShadow: "0 0 10px rgba(0,255,255,0.3)",
                }}
              />
            </div>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  );
}
