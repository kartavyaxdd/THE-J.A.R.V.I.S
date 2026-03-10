import { useState } from "react";
import { EmailDraftModal } from "./components/email-draft-modal";
import { Send } from "lucide-react";
import { toast, Toaster } from "sonner";

const sampleDraft = {
  to: "sarah.chen@acmecorp.io",
  subject: "Re: Q1 Product Roadmap - Review & Feedback Requested",
  body: `Hi Sarah,

I hope this message finds you well. I wanted to follow up on our discussion from last week's product sync regarding the Q1 roadmap priorities.

After reviewing the data from our latest user research sessions and aligning with the engineering team's capacity estimates, I've put together an updated roadmap proposal that I'd love your input on:

1. Authentication Redesign (Jan 15 - Feb 12)
   - Implement passwordless login flow
   - Add SSO support for enterprise clients
   - Migrate existing users to new auth system

2. Dashboard Analytics v2 (Feb 1 - Mar 15)
   - Real-time metrics with WebSocket integration
   - Custom report builder for power users
   - Export functionality (PDF, CSV, JSON)

3. API Rate Limiting & Performance (Feb 20 - Mar 30)
   - Implement tiered rate limiting per plan
   - Cache layer optimization
   - Response time improvements (target: <200ms p95)

Could you review the timeline and let me know if there are any conflicts with the design team's schedule? I'd especially appreciate your thoughts on the authentication redesign — the UX flows need to be finalized by end of next week.

Happy to jump on a quick call if that's easier.

Best regards,
Alex Thompson
Senior Product Manager`,
};

export default function App() {
  const [isModalOpen, setIsModalOpen] = useState(true);

  const handleSend = () => {
    setIsModalOpen(false);
    toast.success("Transmission complete", {
      description: `Email dispatched to ${sampleDraft.to}`,
    });
  };

  const handleDiscard = () => {
    setIsModalOpen(false);
    toast.error("Draft terminated", {
      description: "Email draft has been purged from memory.",
    });
  };

  const handleEdit = () => {
    setIsModalOpen(false);
    toast("Returning to compose mode", {
      description: "Draft loaded for modification.",
    });
  };

  return (
    <div className="size-full flex flex-col items-center justify-center relative overflow-hidden" style={{ background: "#0a0a1a" }}>
      <Toaster
        theme="dark"
        position="bottom-center"
        toastOptions={{
          style: {
            background: "#0d0d20",
            border: "1px solid rgba(0,255,255,0.15)",
            color: "rgba(255,255,255,0.85)",
            fontFamily: "monospace",
          },
        }}
      />

      {/* Background holographic grid */}
      <div
        className="absolute inset-0 opacity-[0.04]"
        style={{
          backgroundImage:
            "linear-gradient(rgba(0,255,255,0.4) 1px, transparent 1px), linear-gradient(90deg, rgba(0,255,255,0.4) 1px, transparent 1px)",
          backgroundSize: "60px 60px",
        }}
      />

      {/* Background radial glow */}
      <div
        className="absolute inset-0"
        style={{
          background:
            "radial-gradient(ellipse at 50% 40%, rgba(0,255,255,0.06) 0%, transparent 60%), radial-gradient(ellipse at 80% 20%, rgba(0,255,255,0.03) 0%, transparent 50%)",
        }}
      />

      {/* Open modal button */}
      {!isModalOpen && (
        <button
          onClick={() => setIsModalOpen(true)}
          className="relative z-10 flex items-center gap-3 px-7 py-3 rounded-xl text-[12px] tracking-[0.15em] uppercase transition-all duration-300 cursor-pointer"
          style={{
            background: "rgba(0,255,255,0.08)",
            border: "1px solid rgba(0,255,255,0.3)",
            color: "#00ffff",
            boxShadow: "0 0 20px rgba(0,255,255,0.1), inset 0 0 20px rgba(0,255,255,0.03)",
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.background = "rgba(0,255,255,0.15)";
            e.currentTarget.style.boxShadow =
              "0 0 30px rgba(0,255,255,0.2), inset 0 0 20px rgba(0,255,255,0.05)";
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.background = "rgba(0,255,255,0.08)";
            e.currentTarget.style.boxShadow =
              "0 0 20px rgba(0,255,255,0.1), inset 0 0 20px rgba(0,255,255,0.03)";
          }}
        >
          <Send className="w-4 h-4" />
          Review Email Draft
        </button>
      )}

      <EmailDraftModal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        onSend={handleSend}
        onDiscard={handleDiscard}
        onEdit={handleEdit}
        draft={sampleDraft}
      />

      {/* Global keyframe animations */}
      <style>{`
        @keyframes scanlines {
          0% { background-position: 0 0; }
          100% { background-position: 0 100%; }
        }
        @keyframes borderPulse {
          0%, 100% { box-shadow: 0 0 15px rgba(0,255,255,0.08); }
          50% { box-shadow: 0 0 25px rgba(0,255,255,0.18), 0 0 50px rgba(0,255,255,0.06); }
        }
        @keyframes dotPulse {
          0%, 100% { opacity: 0.4; transform: scale(1); }
          50% { opacity: 1; transform: scale(1.3); }
        }
      `}</style>
    </div>
  );
}
