import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Pencil, Send, Trash2, X } from "lucide-react";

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
    }, 900);
  };

  return (
    <AnimatePresence>
      {isOpen && (
        <>
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="jarvis-modal-backdrop z-40"
            onClick={onClose}
          />
          <motion.div
            initial={{ opacity: 0, y: 24, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 24, scale: 0.98 }}
            transition={{ duration: 0.28, ease: "easeOut" }}
            className="fixed inset-0 z-50 flex items-center justify-center p-4"
          >
            <div className="jarvis-modal overflow-hidden" onClick={(event) => event.stopPropagation()}>
              <div className="flex items-start justify-between gap-4 border-b border-[color:var(--app-border)] px-6 py-5">
                <div className="space-y-1">
                  <p className="jarvis-page-kicker">Draft review</p>
                  <h3 className="text-lg text-[color:var(--app-text)]">Review email draft</h3>
                  <p className="text-sm jarvis-muted">Check the message before sending it out.</p>
                </div>
                <button onClick={onClose} className="jarvis-icon-button h-10 w-10 rounded-full">
                  <X className="h-4 w-4" />
                </button>
              </div>

              <div className="space-y-4 px-6 py-5">
                <div className="jarvis-surface-quiet rounded-[1.1rem] px-4 py-3">
                  <p className="jarvis-page-kicker mb-2">To</p>
                  <p className="text-sm text-[color:var(--app-text)]">{draft.to || "No recipient"}</p>
                </div>

                <div className="jarvis-surface-quiet rounded-[1.1rem] px-4 py-3">
                  <p className="jarvis-page-kicker mb-2">Subject</p>
                  <p className="text-sm text-[color:var(--app-text)]">{draft.subject || "No subject"}</p>
                </div>

                <div className="jarvis-surface-quiet rounded-[1.2rem] px-4 py-4">
                  <p className="jarvis-page-kicker mb-3">Body</p>
                  <div className="jarvis-scroll max-h-[260px] overflow-auto whitespace-pre-wrap text-sm leading-7 text-[color:var(--app-text-soft)]">
                    {draft.body || "No body content"}
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-end gap-3 border-t border-[color:var(--app-border)] px-6 py-5">
                {onEdit && (
                  <button onClick={onEdit} className="jarvis-button-secondary px-4 py-2.5 text-sm">
                    <Pencil className="h-4 w-4" />
                    Edit
                  </button>
                )}
                <button onClick={onDiscard} className="jarvis-button-danger px-4 py-2.5 text-sm">
                  <Trash2 className="h-4 w-4" />
                  Discard
                </button>
                <button onClick={handleSend} disabled={isSending} className="jarvis-button-primary px-5 py-2.5 text-sm disabled:opacity-50">
                  {isSending ? (
                    <motion.div
                      animate={{ rotate: 360 }}
                      transition={{ duration: 1, repeat: Infinity, ease: "linear" }}
                      className="h-4 w-4 rounded-full border-2 border-white/30 border-t-white"
                    />
                  ) : (
                    <Send className="h-4 w-4" />
                  )}
                  {isSending ? "Sending..." : "Send email"}
                </button>
              </div>
            </div>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  );
}
