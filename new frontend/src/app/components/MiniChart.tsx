import React, { useMemo } from "react";
import { motion } from "motion/react";

interface MiniChartProps {
  data?: number[];
  color?: string;
  height?: number;
  width?: number;
}

export function MiniChart({ 
  data, 
  color = "#00D4FF", 
  height = 40, 
  width = 120 
}: MiniChartProps) {
  const gradId = useMemo(() => `grad-${Math.random().toString(36).slice(2, 8)}`, []);
  const chartData = useMemo(() => {
    return data || Array.from({ length: 20 }, () => Math.random() * 100);
  }, [data]);

  const max = Math.max(...chartData);
  const min = Math.min(...chartData);
  const range = max - min || 1;

  const points = chartData.map((val, i) => {
    const x = (i / (chartData.length - 1)) * width;
    const y = height - ((val - min) / range) * (height * 0.8) - height * 0.1;
    return `${x},${y}`;
  }).join(" ");

  const areaPoints = `0,${height} ${points} ${width},${height}`;

  return (
    <motion.svg
      width="100%"
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      preserveAspectRatio="none"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 1 }}
    >
      <defs>
        <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={color} stopOpacity={0.3} />
          <stop offset="100%" stopColor={color} stopOpacity={0} />
        </linearGradient>
      </defs>
      <polygon
        points={areaPoints}
        fill={`url(#${gradId})`}
      />
      <polyline
        points={points}
        fill="none"
        stroke={color}
        strokeWidth={1.5}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </motion.svg>
  );
}