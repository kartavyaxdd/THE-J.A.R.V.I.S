import React, { useEffect, useState } from "react";
import { motion } from "motion/react";

export type JarvisOrbState = "idle" | "listening" | "thinking" | "acting" | "speaking" | "error";

interface JarvisOrbProps {
  state: JarvisOrbState;
  pulseKey: number;
  variant?: "hero" | "ambient";
}

const particleSeeds = [
  { x: "8%", y: "44%", delay: "0.2s", duration: "8.2s", scale: "1.1" },
  { x: "19%", y: "18%", delay: "1.1s", duration: "7.1s", scale: "0.9" },
  { x: "28%", y: "68%", delay: "0.7s", duration: "8.8s", scale: "1.2" },
  { x: "40%", y: "10%", delay: "1.8s", duration: "9.4s", scale: "0.8" },
  { x: "52%", y: "77%", delay: "0.3s", duration: "7.8s", scale: "1.1" },
  { x: "64%", y: "20%", delay: "1.4s", duration: "8.6s", scale: "0.95" },
  { x: "75%", y: "57%", delay: "0.9s", duration: "9.1s", scale: "1.15" },
  { x: "87%", y: "33%", delay: "1.6s", duration: "7.4s", scale: "0.85" },
  { x: "82%", y: "80%", delay: "0.5s", duration: "9.7s", scale: "1.2" },
  { x: "11%", y: "79%", delay: "1.9s", duration: "8.9s", scale: "0.78" },
];

const stateConfig = {
  idle: {
    base: "#2c6bff",
    accent: "#8fe5ff",
    wash: "rgba(46, 112, 255, 0.34)",
    glow: "rgba(97, 212, 255, 0.5)",
    shadow: "rgba(12, 48, 120, 0.34)",
  },
  listening: {
    base: "#7b4dff",
    accent: "#c084ff",
    wash: "rgba(124, 88, 255, 0.36)",
    glow: "rgba(201, 122, 255, 0.54)",
    shadow: "rgba(58, 18, 112, 0.38)",
  },
  thinking: {
    base: "#ff8a2a",
    accent: "#ffd166",
    wash: "rgba(255, 149, 71, 0.34)",
    glow: "rgba(255, 204, 97, 0.54)",
    shadow: "rgba(130, 66, 10, 0.34)",
  },
  acting: {
    base: "#ff4f8a",
    accent: "#ff8cb6",
    wash: "rgba(255, 79, 138, 0.32)",
    glow: "rgba(255, 144, 194, 0.5)",
    shadow: "rgba(129, 20, 76, 0.34)",
  },
  speaking: {
    base: "#00a9c7",
    accent: "#6af7ff",
    wash: "rgba(0, 184, 204, 0.32)",
    glow: "rgba(99, 247, 255, 0.52)",
    shadow: "rgba(6, 84, 102, 0.34)",
  },
  error: {
    base: "#ff4b4b",
    accent: "#ff9d7a",
    wash: "rgba(255, 92, 92, 0.3)",
    glow: "rgba(255, 162, 122, 0.48)",
    shadow: "rgba(122, 18, 18, 0.36)",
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
  const particles = variant === "ambient" ? particleSeeds.slice(0, 6) : particleSeeds;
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
        <div className="jarvis-orb-wash" />
        <div className="jarvis-orb-grid" />
        <div className="jarvis-orb-pedestal" />

        <div className="jarvis-orb-shell">
          <div className="jarvis-orb-ring jarvis-orb-ring-a" />
          <div className="jarvis-orb-ring jarvis-orb-ring-b" />
          <div className="jarvis-orb-ring jarvis-orb-ring-c" />
          <div className="jarvis-orb-ring jarvis-orb-ring-d" />

          <div className="jarvis-orb-core">
            <div className="jarvis-orb-core-heart" />
            <div className="jarvis-orb-core-sheen" />
            <div className="jarvis-orb-core-noise" />
          </div>
        </div>

        {particles.map((seed, index) => (
          <span
            key={`${seed.x}-${seed.y}-${index}`}
            className="jarvis-orb-particle"
            style={
              {
                "--particle-x": seed.x,
                "--particle-y": seed.y,
                "--particle-delay": seed.delay,
                "--particle-duration": seed.duration,
                "--particle-scale": seed.scale,
              } as React.CSSProperties
            }
          />
        ))}
      </div>
    </motion.div>
  );
}
