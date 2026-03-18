import React, { useEffect, useState } from "react";
import {
  motion,
  useMotionTemplate,
  useMotionValue,
  useReducedMotion,
  useSpring,
  useTransform,
} from "motion/react";

export type JarvisOrbState = "idle" | "listening" | "thinking" | "acting" | "speaking" | "error";

interface JarvisOrbProps {
  state: JarvisOrbState;
  pulseKey: number;
  variant?: "hero" | "ambient";
}

const stateConfig = {
  idle: {
    base: "rgba(109, 136, 242, 0.24)",
    glow: "rgba(191, 208, 255, 0.72)",
    wash: "rgba(218, 229, 255, 0.82)",
  },
  listening: {
    base: "rgba(145, 126, 243, 0.24)",
    glow: "rgba(212, 202, 255, 0.74)",
    wash: "rgba(238, 232, 255, 0.82)",
  },
  thinking: {
    base: "rgba(208, 155, 94, 0.24)",
    glow: "rgba(248, 224, 187, 0.74)",
    wash: "rgba(255, 244, 222, 0.84)",
  },
  acting: {
    base: "rgba(224, 126, 152, 0.22)",
    glow: "rgba(255, 214, 224, 0.72)",
    wash: "rgba(255, 236, 241, 0.82)",
  },
  speaking: {
    base: "rgba(100, 178, 206, 0.24)",
    glow: "rgba(203, 238, 247, 0.74)",
    wash: "rgba(229, 248, 255, 0.84)",
  },
  error: {
    base: "rgba(214, 109, 95, 0.24)",
    glow: "rgba(248, 204, 196, 0.72)",
    wash: "rgba(255, 232, 228, 0.82)",
  },
} satisfies Record<JarvisOrbState, { base: string; glow: string; wash: string }>;

export function JarvisOrb({ state, pulseKey, variant = "hero" }: JarvisOrbProps) {
  const prefersReducedMotion = useReducedMotion();
  const isAmbient = variant === "ambient";
  const [boosted, setBoosted] = useState(false);
  const [canTrackPointer, setCanTrackPointer] = useState(false);

  const pointerX = useMotionValue(0.5);
  const pointerY = useMotionValue(0.5);

  const spring = isAmbient
    ? { damping: 38, stiffness: 88, mass: 1.04 }
    : { damping: 28, stiffness: 108, mass: 0.9 };

  const smoothX = useSpring(pointerX, spring);
  const smoothY = useSpring(pointerY, spring);

  const distanceFromCenter = useTransform(() => {
    const dx = smoothX.get() - 0.5;
    const dy = smoothY.get() - 0.5;
    return Math.min(Math.sqrt(dx * dx + dy * dy) / 0.72, 1);
  });

  const shellX = useTransform(smoothX, [0, 1], isAmbient ? [-8, 8] : [-16, 16]);
  const shellY = useTransform(smoothY, [0, 1], isAmbient ? [-4, 4] : [-10, 10]);
  const rotateX = useTransform(smoothY, [0, 1], isAmbient ? [3.5, -3.5] : [7, -7]);
  const rotateY = useTransform(smoothX, [0, 1], isAmbient ? [-5, 5] : [-11, 11]);
  const stageScale = useTransform(distanceFromCenter, [0, 1], isAmbient ? [1.006, 0.992] : [1.014, 0.982]);

  const farX = useTransform(smoothX, [0, 1], isAmbient ? [10, -10] : [30, -30]);
  const farY = useTransform(smoothY, [0, 1], isAmbient ? [8, -8] : [22, -22]);
  const midX = useTransform(smoothX, [0, 1], isAmbient ? [-6, 6] : [-18, 18]);
  const midY = useTransform(smoothY, [0, 1], isAmbient ? [4, -4] : [12, -12]);
  const nearX = useTransform(smoothX, [0, 1], isAmbient ? [-10, 10] : [-24, 24]);
  const nearY = useTransform(smoothY, [0, 1], isAmbient ? [-6, 6] : [-16, 16]);
  const farScale = useTransform(distanceFromCenter, [0, 1], isAmbient ? [1.01, 0.986] : [1.02, 0.968]);
  const midScale = useTransform(distanceFromCenter, [0, 1], isAmbient ? [1.004, 0.994] : [1.01, 0.982]);
  const nearScale = useTransform(distanceFromCenter, [0, 1], isAmbient ? [1.006, 0.996] : [1.012, 0.988]);

  const glowX = useTransform(smoothX, [0, 1], ["18%", "82%"]);
  const glowY = useTransform(smoothY, [0, 1], ["20%", "78%"]);
  const causticX = useTransform(smoothX, [0, 1], ["28%", "72%"]);
  const causticY = useTransform(smoothY, [0, 1], ["34%", "66%"]);

  const spotlightBg = useMotionTemplate`radial-gradient(circle at ${glowX} ${glowY}, rgba(255, 255, 255, 0.94), rgba(255, 255, 255, 0.42) 12%, transparent 44%)`;
  const backwashBg = useMotionTemplate`radial-gradient(circle at ${causticX} ${causticY}, var(--orb-wash), transparent 48%)`;

  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }
    const query = window.matchMedia("(hover: hover) and (pointer: fine)");
    const applyCapability = () => setCanTrackPointer(query.matches);
    applyCapability();
    const listener = () => applyCapability();
    query.addEventListener?.("change", listener);
    return () => query.removeEventListener?.("change", listener);
  }, []);

  useEffect(() => {
    if (prefersReducedMotion || !canTrackPointer) {
      pointerX.set(0.5);
      pointerY.set(0.5);
      return;
    }

    const onPointerMove = (event: PointerEvent) => {
      pointerX.set(event.clientX / window.innerWidth);
      pointerY.set(event.clientY / window.innerHeight);
    };

    const onPointerLeave = () => {
      pointerX.set(0.5);
      pointerY.set(0.5);
    };

    window.addEventListener("pointermove", onPointerMove, { passive: true });
    window.addEventListener("pointerleave", onPointerLeave);
    return () => {
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerleave", onPointerLeave);
    };
  }, [canTrackPointer, pointerX, pointerY, prefersReducedMotion]);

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
    "--orb-glow": config.glow,
    "--orb-wash": config.wash,
  } as React.CSSProperties;

  const stageMotion = prefersReducedMotion
    ? undefined
    : {
        x: shellX,
        y: shellY,
        rotateX,
        rotateY,
        scale: stageScale,
      };

  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.96 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 0.55, ease: "easeOut" }}
      className={`jarvis-orb${isAmbient ? " is-ambient" : ""}`}
      style={orbStyle}
      aria-hidden="true"
    >
      <motion.div
        className={`jarvis-orb-stage${boosted ? " is-boosted" : ""}`}
        data-state={state}
        style={stageMotion}
      >
        <motion.div className="jarvis-orb-far" style={prefersReducedMotion ? undefined : { x: farX, y: farY, scale: farScale }}>
          <motion.div className="jarvis-orb-backwash" style={{ background: backwashBg }} />
          <motion.div className="jarvis-orb-atmosphere" />
        </motion.div>
        <motion.div className="jarvis-orb-mid" style={prefersReducedMotion ? undefined : { x: midX, y: midY, scale: midScale }}>
          <motion.div className="jarvis-orb-plane" />
          <motion.div className="jarvis-orb-cloud" />
          <motion.div className="jarvis-orb-ribbon" />
        </motion.div>
        <motion.div className="jarvis-orb-near" style={prefersReducedMotion ? undefined : { x: nearX, y: nearY, scale: nearScale }}>
          <motion.div className="jarvis-orb-focal" />
          <motion.div className="jarvis-orb-shine" style={{ background: spotlightBg }} />
        </motion.div>
      </motion.div>
    </motion.div>
  );
}
