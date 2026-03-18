import React, { useState } from "react";
import { motion } from "motion/react";
import { AlertCircle, ArrowRight, Lock, Network } from "lucide-react";
import { useAuth } from "@/lib/auth";

export function Login() {
  const { login } = useAuth();
  const [pin, setPin] = useState("");
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!pin.trim()) {
      return;
    }
    setLoading(true);
    setError(false);
    const ok = await login(pin);
    if (!ok) {
      setError(true);
    }
    setLoading(false);
  };

  return (
    <div className="min-h-screen flex items-center justify-center px-4" style={{ background: "var(--app-bg)" }}>
      <motion.div
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
        className="jarvis-modal max-w-md p-8"
      >
        <div className="jarvis-empty-state">
          <div className="jarvis-empty-icon">
            <Network className="h-7 w-7" />
          </div>
          <div className="space-y-2">
            <p className="jarvis-page-kicker">Private access</p>
            <h1 className="jarvis-page-title text-center text-3xl tracking-[0.12em]">J.A.R.V.I.S</h1>
            <p className="jarvis-page-subtitle">Enter your PIN to continue.</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="mt-8 space-y-4">
          <div className="relative">
            <Lock className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 jarvis-faint" />
            <input
              type="password"
              value={pin}
              onChange={(event) => {
                setPin(event.target.value);
                setError(false);
              }}
              placeholder="PIN"
              autoFocus
              className="jarvis-input pl-11 pr-4 py-3.5 text-center text-lg tracking-[0.45em] jarvis-mono"
            />
          </div>

          {error && (
            <motion.div
              initial={{ opacity: 0, y: -4 }}
              animate={{ opacity: 1, y: 0 }}
              className="jarvis-pill danger w-full justify-center py-3 text-sm"
            >
              <AlertCircle className="h-4 w-4" />
              Incorrect PIN
            </motion.div>
          )}

          <motion.button
            whileTap={{ scale: 0.98 }}
            type="submit"
            disabled={loading || !pin.trim()}
            className="jarvis-button-primary w-full py-3.5 text-sm disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading ? (
              <motion.div
                animate={{ rotate: 360 }}
                transition={{ duration: 1, repeat: Infinity, ease: "linear" }}
                className="h-4 w-4 rounded-full border-2 border-white/25 border-t-white"
              />
            ) : (
              <>
                Unlock
                <ArrowRight className="h-4 w-4" />
              </>
            )}
          </motion.button>
        </form>
      </motion.div>
    </div>
  );
}
