import React, { useState, useEffect } from "react";
import { motion, AnimatePresence } from "motion/react";
import { ShieldCheck, ExternalLink, RefreshCw, CheckCircle2, XCircle, AlertTriangle, Loader2 } from "lucide-react";

interface Claim {
  id: string;
  text: string;
  verdict: "verified" | "false" | "partial" | "checking";
  confidence: number;
  sources: { name: string; url: string }[];
  summary: string;
}

const claimsPool: Omit<Claim, "id">[] = [
  {
    text: "GPT-4 has 1.7 trillion parameters",
    verdict: "partial",
    confidence: 62,
    sources: [
      { name: "OpenAI Blog", url: "#" },
      { name: "arXiv 2303.08774", url: "#" },
    ],
    summary: "Parameter count unconfirmed by OpenAI. Widely cited estimate but not officially verified.",
  },
  {
    text: "React 19 introduced server components",
    verdict: "partial",
    confidence: 78,
    sources: [
      { name: "React RFC", url: "#" },
      { name: "React Docs", url: "#" },
    ],
    summary: "Server Components were introduced as experimental in React 18. React 19 made them stable.",
  },
  {
    text: "The speed of light is 299,792,458 m/s",
    verdict: "verified",
    confidence: 99,
    sources: [
      { name: "NIST", url: "#" },
      { name: "SI Definition", url: "#" },
    ],
    summary: "Exact value. The meter is defined in terms of the speed of light since 1983.",
  },
  {
    text: "Mars has 3 moons",
    verdict: "false",
    confidence: 98,
    sources: [
      { name: "NASA", url: "#" },
      { name: "JPL", url: "#" },
    ],
    summary: "Mars has 2 moons: Phobos and Deimos. Both are small, irregularly shaped captured asteroids.",
  },
  {
    text: "TypeScript was created at Google",
    verdict: "false",
    confidence: 99,
    sources: [
      { name: "Microsoft DevBlog", url: "#" },
      { name: "Wikipedia", url: "#" },
    ],
    summary: "TypeScript was created at Microsoft by Anders Hejlsberg. First released in October 2012.",
  },
];

const verdictConfig = {
  verified: { icon: CheckCircle2, color: "#4ECDC4", label: "Verified", bg: "bg-emerald-400/8" },
  false: { icon: XCircle, color: "#EF4444", label: "False", bg: "bg-red-400/8" },
  partial: { icon: AlertTriangle, color: "#F59E0B", label: "Partially True", bg: "bg-amber-400/8" },
  checking: { icon: Loader2, color: "#7C6AEF", label: "Checking...", bg: "bg-purple-400/8" },
};

export function FactVerification() {
  const [currentClaim, setCurrentClaim] = useState<Claim>({
    id: "initial",
    ...claimsPool[0],
    verdict: "checking",
  });
  const [claimIndex, setClaimIndex] = useState(0);
  const [phase, setPhase] = useState<"checking" | "result">("checking");

  // Cycle through claims
  useEffect(() => {
    const cycle = () => {
      // Start checking
      setPhase("checking");
      const nextIdx = (claimIndex + 1) % claimsPool.length;
      const claim = claimsPool[nextIdx];
      setCurrentClaim({ id: `claim-${Date.now()}`, ...claim, verdict: "checking" });

      // Show result after delay
      setTimeout(() => {
        setCurrentClaim((prev) => ({ ...prev, verdict: claim.verdict }));
        setPhase("result");
        setClaimIndex(nextIdx);
      }, 2500);
    };

    // Initial check
    const initialTimer = setTimeout(() => {
      setCurrentClaim((prev) => ({ ...prev, verdict: claimsPool[0].verdict }));
      setPhase("result");
    }, 2000);

    const interval = setInterval(cycle, 12000);
    return () => {
      clearInterval(interval);
      clearTimeout(initialTimer);
    };
  }, []);

  const cfg = verdictConfig[currentClaim.verdict];
  const Icon = cfg.icon;

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5, delay: 0.25 }}
      className="bg-white/[0.03] border border-white/[0.06] rounded-2xl backdrop-blur-xl p-4"
    >
      <div className="flex items-center gap-2 mb-4">
        <ShieldCheck className="w-4 h-4 text-[#4ECDC4]" />
        <span className="text-[10px] text-white/30 uppercase tracking-widest">Fact Check</span>
        {phase === "checking" && (
          <motion.div
            className="ml-auto"
            animate={{ rotate: 360 }}
            transition={{ duration: 1, repeat: Infinity, ease: "linear" }}
          >
            <RefreshCw className="w-3 h-3 text-[#7C6AEF]/50" />
          </motion.div>
        )}
      </div>

      <AnimatePresence mode="wait">
        <motion.div
          key={currentClaim.id}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -8 }}
          transition={{ duration: 0.3 }}
        >
          {/* Claim text */}
          <div className="mb-3">
            <p className="text-[11px] text-white/60 leading-relaxed italic">
              "{currentClaim.text}"
            </p>
          </div>

          {/* Verdict badge */}
          <div className="flex items-center gap-2 mb-3">
            <div className={`flex items-center gap-1.5 px-2 py-1 rounded-lg ${cfg.bg} border border-white/[0.04]`}>
              <Icon
                className={`w-3 h-3 ${phase === "checking" ? "animate-spin" : ""}`}
                style={{ color: cfg.color }}
              />
              <span className="text-[10px]" style={{ color: cfg.color }}>
                {cfg.label}
              </span>
            </div>
            {phase === "result" && (
              <motion.div
                initial={{ opacity: 0, width: 0 }}
                animate={{ opacity: 1, width: "auto" }}
                className="flex items-center gap-1"
              >
                <span className="text-[10px] text-white/20 font-mono">{currentClaim.confidence}%</span>
                {/* Confidence bar */}
                <div className="w-12 h-1 bg-white/[0.04] rounded-full overflow-hidden">
                  <motion.div
                    className="h-full rounded-full"
                    style={{ backgroundColor: cfg.color }}
                    initial={{ width: 0 }}
                    animate={{ width: `${currentClaim.confidence}%` }}
                    transition={{ duration: 0.8, ease: "easeOut" }}
                  />
                </div>
              </motion.div>
            )}
          </div>

          {/* Summary */}
          {phase === "result" && (
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ delay: 0.2 }}
            >
              <p className="text-[10px] text-white/35 leading-relaxed mb-2">
                {currentClaim.summary}
              </p>

              {/* Sources */}
              <div className="flex items-center gap-2 flex-wrap">
                {currentClaim.sources.map((source, i) => (
                  <div
                    key={i}
                    className="flex items-center gap-1 text-[9px] text-white/20 hover:text-white/40 cursor-pointer transition-colors"
                  >
                    <ExternalLink className="w-2.5 h-2.5" />
                    <span>{source.name}</span>
                  </div>
                ))}
              </div>
            </motion.div>
          )}
        </motion.div>
      </AnimatePresence>
    </motion.div>
  );
}
