import React, { useState, useEffect } from "react";
import { motion } from "motion/react";
import { Cloud, Sun, Droplets, Wind, Thermometer, CloudRain, CloudSnow, CloudLightning } from "lucide-react";

interface ForecastItem {
  time: string;
  temp: number;
  icon: "sun" | "cloud" | "rain" | "storm";
}

const iconMap = {
  sun: Sun,
  cloud: Cloud,
  rain: CloudRain,
  storm: CloudLightning,
};

const forecast: ForecastItem[] = [
  { time: "Now", temp: 72, icon: "sun" },
  { time: "2PM", temp: 75, icon: "sun" },
  { time: "4PM", temp: 78, icon: "cloud" },
  { time: "6PM", temp: 74, icon: "cloud" },
  { time: "8PM", temp: 68, icon: "rain" },
  { time: "10PM", temp: 64, icon: "rain" },
];

export function WeatherPanel() {
  const [temp, setTemp] = useState(72);
  
  // Subtle temperature fluctuation
  useEffect(() => {
    const interval = setInterval(() => {
      setTemp((prev) => prev + (Math.random() > 0.5 ? 0.1 : -0.1));
    }, 5000);
    return () => clearInterval(interval);
  }, []);

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5, delay: 0.1 }}
      className="bg-white/[0.03] border border-white/[0.06] rounded-2xl backdrop-blur-xl overflow-hidden"
    >
      {/* Main weather */}
      <div className="p-4 pb-3">
        <div className="flex items-center justify-between mb-3">
          <span className="text-[10px] text-white/30 uppercase tracking-widest">Weather</span>
          <span className="text-[10px] text-white/20 font-mono">San Francisco, CA</span>
        </div>

        <div className="flex items-center gap-4">
          {/* Sun icon with glow */}
          <div className="relative">
            <motion.div
              className="absolute inset-0 rounded-full bg-amber-400/20 blur-lg"
              animate={{ scale: [1, 1.3, 1], opacity: [0.3, 0.6, 0.3] }}
              transition={{ duration: 3, repeat: Infinity }}
            />
            <Sun className="w-10 h-10 text-amber-400 relative z-10" />
          </div>
          <div>
            <div className="flex items-baseline gap-1">
              <span className="text-3xl text-white tracking-tight">{temp.toFixed(0)}</span>
              <span className="text-sm text-white/30">°F</span>
            </div>
            <p className="text-[11px] text-white/40">Sunny, clear skies</p>
          </div>
        </div>

        {/* Stats row */}
        <div className="flex items-center gap-4 mt-3 pt-3 border-t border-white/[0.04]">
          <div className="flex items-center gap-1.5">
            <Droplets className="w-3 h-3 text-blue-400/60" />
            <span className="text-[10px] text-white/35">32%</span>
          </div>
          <div className="flex items-center gap-1.5">
            <Wind className="w-3 h-3 text-[#4ECDC4]/60" />
            <span className="text-[10px] text-white/35">8 mph SW</span>
          </div>
          <div className="flex items-center gap-1.5">
            <Thermometer className="w-3 h-3 text-red-400/60" />
            <span className="text-[10px] text-white/35">H: 78° L: 61°</span>
          </div>
        </div>
      </div>

      {/* Forecast strip */}
      <div className="px-4 pb-3 pt-1">
        <div className="flex items-center gap-0">
          {forecast.map((item, i) => {
            const Icon = iconMap[item.icon];
            return (
              <motion.div
                key={item.time}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.3 + i * 0.06 }}
                className={`flex-1 flex flex-col items-center gap-1.5 py-2 rounded-lg ${
                  i === 0 ? "bg-white/[0.04]" : ""
                }`}
              >
                <span className={`text-[9px] ${i === 0 ? "text-white/60" : "text-white/25"}`}>{item.time}</span>
                <Icon className={`w-3.5 h-3.5 ${i === 0 ? "text-amber-400" : "text-white/20"}`} />
                <span className={`text-[10px] font-mono ${i === 0 ? "text-white/70" : "text-white/30"}`}>
                  {item.temp}°
                </span>
              </motion.div>
            );
          })}
        </div>
      </div>
    </motion.div>
  );
}
