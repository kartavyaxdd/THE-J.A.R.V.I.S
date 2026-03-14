import React, { useEffect, useState } from "react";
import { motion } from "motion/react";

export type JarvisOrbState = "idle" | "listening" | "thinking" | "acting" | "speaking" | "error";

interface JarvisOrbProps {
  state: JarvisOrbState;
  pulseKey: number;
  variant?: "hero" | "ambient";
}

const stateConfig = {
  idle: {
    base: "#173b82",
    accent: "#79dbff",
    wash: "rgba(55, 116, 224, 0.26)",
    glow: "rgba(116, 223, 255, 0.34)",
    shadow: "rgba(7, 24, 70, 0.42)",
  },
  listening: {
    base: "#5f4bd9",
    accent: "#cab3ff",
    wash: "rgba(124, 98, 255, 0.28)",
    glow: "rgba(202, 166, 255, 0.36)",
    shadow: "rgba(37, 18, 92, 0.42)",
  },
  thinking: {
    base: "#d57229",
    accent: "#ffd985",
    wash: "rgba(242, 145, 62, 0.26)",
    glow: "rgba(255, 215, 120, 0.34)",
    shadow: "rgba(94, 44, 8, 0.38)",
  },
  acting: {
    base: "#c84e87",
    accent: "#ff9ec1",
    wash: "rgba(221, 86, 152, 0.24)",
    glow: "rgba(255, 166, 204, 0.34)",
    shadow: "rgba(90, 14, 54, 0.38)",
  },
  speaking: {
    base: "#0a8da8",
    accent: "#92f4ff",
    wash: "rgba(31, 173, 199, 0.24)",
    glow: "rgba(136, 240, 255, 0.34)",
    shadow: "rgba(8, 54, 70, 0.36)",
  },
  error: {
    base: "#b94a52",
    accent: "#ffb08f",
    wash: "rgba(214, 97, 100, 0.24)",
    glow: "rgba(255, 181, 143, 0.32)",
    shadow: "rgba(86, 18, 20, 0.38)",
  },
} satisfies Record<JarvisOrbState, {
  base: string;
  accent: string;
  wash: string;
  glow: string;
  shadow: string;
}>;

export function JarvisOrb({
  state,
  pulseKey,
  variant = "hero",
}: JarvisOrbProps) {
  const [boosted, setBoosted] = useState(false);

  useEffect(() => {
    if (pulseKey <= 0) {
      return;
    }
    setBoosted(true);
    const timeout = window.setTimeout(() => setBoosted(false), 420);
    return () => window.clearTimeout(timeout);
  }, [pulseKey]);

  const config = stateConfig[state];
  const orbStyle = {
    "--orb-base": config.base,
    "--orb-accent": config.accent,
    "--orb-wash": config.wash,
    "--orb-glow": config.glow,
    "--orb-shadow": config.shadow,
  } as React.CSSProperties;

  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.94 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 0.55, ease: "easeOut" }}
      className={`jarvis-orb${variant === "ambient" ? " is-ambient" : " is-hero"}`}
      style={orbStyle}
      aria-hidden="true"
    >
      <div
        className={`jarvis-orb-stage${boosted ? " is-boosted" : ""}`}
        data-state={state}
      >
        <div className="jarvis-orb-atmosphere" />
        <div className="jarvis-orb-wash" />
        <div className="jarvis-orb-shell">
          <div className="jarvis-orb-halo" />
          <div className="jarvis-orb-state-ring" />
          <div className="jarvis-orb-shell-rim" />

          <div className="jarvis-orb-core">
            <div className="jarvis-orb-core-plasma" />
            <div className="jarvis-orb-core-sheen" />
            <div className="jarvis-orb-core-ember" />
          </div>
        </div>
      </div>
    </motion.div>
  );
}
