import React, { useMemo } from "react";
import { motion } from "motion/react";

interface AudioWaveformProps {
  bars?: number;
  color?: string;
  active?: boolean;
  height?: number;
}

export function AudioWaveform({ bars = 32, color = "#7C6AEF", active = true, height = 48 }: AudioWaveformProps) {
  const barData = useMemo(() => {
    return Array.from({ length: bars }, (_, i) => ({
      baseHeight: 0.15 + Math.random() * 0.25,
      peakHeight: 0.4 + Math.random() * 0.6,
      delay: i * 0.03,
      duration: 0.4 + Math.random() * 0.6,
    }));
  }, [bars]);

  return (
    <div className="flex items-center justify-center gap-[2px]" style={{ height }}>
      {barData.map((bar, i) => (
        <motion.div
          key={i}
          className="rounded-full"
          style={{
            width: Math.max(2, Math.round(120 / bars)),
            backgroundColor: color,
            opacity: active ? 0.8 : 0.2,
          }}
          animate={
            active
              ? {
                  height: [
                    height * bar.baseHeight,
                    height * bar.peakHeight,
                    height * bar.baseHeight,
                  ],
                }
              : { height: height * 0.1 }
          }
          transition={
            active
              ? {
                  duration: bar.duration,
                  repeat: Infinity,
                  delay: bar.delay,
                  ease: "easeInOut",
                }
              : { duration: 0.5 }
          }
        />
      ))}
    </div>
  );
}
