import React, { useState } from "react";
import { motion } from "motion/react";
import { Network, Lock, ArrowRight, AlertCircle } from "lucide-react";
import { useAuth } from "@/lib/auth";

export function Login() {
  const { login } = useAuth();
  const [pin, setPin] = useState("");
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pin.trim()) return;
    setLoading(true);
    setError(false);
    const ok = await login(pin);
    if (!ok) setError(true);
    setLoading(false);
  };

  return (
    <div className="min-h-screen bg-[#0A0A0F] flex items-center justify-center px-4">
      <div className="absolute inset-0 opacity-[0.015]" style={{ backgroundImage: `radial-gradient(circle at 1px 1px, white 1px, transparent 0)`, backgroundSize: "32px 32px" }} />
      <div className="absolute inset-0" style={{ background: "radial-gradient(ellipse 600px 400px at 50% 40%, rgba(124,106,239,0.08), transparent)" }} />

      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.6 }}
        className="relative z-10 w-full max-w-sm"
      >
        <div className="flex flex-col items-center gap-6 mb-8">
          <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-[#0066FF] to-[#00D4FF] flex items-center justify-center shadow-[0_0_40px_rgba(0,212,255,0.3)]">
            <Network className="w-7 h-7 text-white" />
          </div>
          <div className="text-center space-y-1">
            <h1 className="text-2xl text-white/90 tracking-[0.3em] font-mono">J.A.R.V.I.S</h1>
            <p className="text-sm text-white/30">Enter your PIN to continue</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="relative">
            <Lock className="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-white/20" />
            <input
              type="password"
              value={pin}
              onChange={(e) => { setPin(e.target.value); setError(false); }}
              placeholder="PIN"
              autoFocus
              className="w-full bg-white/[0.03] border border-white/[0.08] rounded-2xl pl-12 pr-4 py-3.5 text-white text-center text-lg tracking-[0.5em] font-mono placeholder-white/15 focus:outline-none focus:border-[#7C6AEF]/30 focus:bg-white/[0.04] transition-all"
            />
          </div>

          {error && (
            <motion.div initial={{ opacity: 0, y: -5 }} animate={{ opacity: 1, y: 0 }} className="flex items-center gap-2 px-3 py-2 rounded-xl bg-red-500/10 border border-red-500/15">
              <AlertCircle className="w-3.5 h-3.5 text-red-400" />
              <span className="text-[11px] text-red-400">Incorrect PIN</span>
            </motion.div>
          )}

          <motion.button
            whileTap={{ scale: 0.97 }}
            type="submit"
            disabled={loading || !pin.trim()}
            className="w-full flex items-center justify-center gap-2 py-3.5 rounded-2xl bg-gradient-to-r from-[#7C6AEF] to-[#0066FF] text-white text-sm shadow-[0_0_20px_rgba(124,106,239,0.2)] hover:shadow-[0_0_30px_rgba(124,106,239,0.4)] transition-shadow disabled:opacity-40 disabled:cursor-not-allowed"
          >
            {loading ? (
              <motion.div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full" animate={{ rotate: 360 }} transition={{ duration: 1, repeat: Infinity, ease: "linear" }} />
            ) : (
              <>
                <span>Unlock</span>
                <ArrowRight className="w-4 h-4" />
              </>
            )}
          </motion.button>
        </form>
      </motion.div>
    </div>
  );
}
