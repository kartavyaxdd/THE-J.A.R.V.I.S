import React, { useState, useEffect } from "react";
import { motion } from "motion/react";
import { GlassCard } from "../components/GlassCard";
import {
  Mic,
  Bell,
  Zap,
} from "lucide-react";
import * as api from "@/lib/api";

interface ToggleProps {
  enabled: boolean;
  onChange: () => void;
  color?: string;
}

function Toggle({ enabled, onChange, color = "#00D4FF" }: ToggleProps) {
  return (
    <button
      onClick={onChange}
      className="relative w-10 h-5 rounded-full transition-all duration-200"
      style={{ backgroundColor: enabled ? `${color}30` : "rgba(255,255,255,0.06)" }}
    >
      <motion.div
        animate={{ x: enabled ? 20 : 2 }}
        transition={{ duration: 0.2 }}
        className="absolute top-0.5 w-4 h-4 rounded-full"
        style={{ backgroundColor: enabled ? color : "rgba(255,255,255,0.3)" }}
      />
    </button>
  );
}

interface SelectProps {
  value: string;
  options: { value: string; label: string }[];
  onChange: (val: string) => void;
}

function SelectField({ value, options, onChange }: SelectProps) {
  return (
    <select
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-1.5 text-[11px] text-white focus:outline-none focus:border-[#00D4FF]/20 appearance-none cursor-pointer"
    >
      {options.map((o) => (
        <option key={o.value} value={o.value} className="bg-[#0A0A0F] text-white">
          {o.label}
        </option>
      ))}
    </select>
  );
}

interface InputProps {
  value: string | number;
  type?: "text" | "number";
  min?: number;
  max?: number;
  onChange: (val: string) => void;
}

function InputField({ value, type = "text", min, max, onChange }: InputProps) {
  return (
    <input
      type={type}
      value={value}
      min={min}
      max={max}
      onChange={(e) => onChange(e.target.value)}
      className="w-28 bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-1.5 text-[11px] text-white focus:outline-none focus:border-[#00D4FF]/20"
    />
  );
}

export function Settings() {
  const [settings, setSettings] = useState<Record<string, any>>({});
  const [voiceOptions, setVoiceOptions] = useState<{ value: string; label: string }[]>([]);
  const [schemaDefaults, setSchemaDefaults] = useState<Record<string, any>>({});
  const [loading, setLoading] = useState(true);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    api.settings.get().then((d) => {
      const s = d?.settings || d || {};
      const defaults = d?.schema?.defaults || {};
      const enums = d?.schema?.enums || {};
      setSettings(s);
      setSchemaDefaults(defaults);
      if (Array.isArray(enums.tts_voice) && enums.tts_voice.length > 0) {
        setVoiceOptions(enums.tts_voice.map((v: any) => ({ value: v.value || v, label: v.label || v })));
      }
      setLoading(false);
    }).catch(() => setLoading(false));
  }, []);

  const updateSetting = async (key: string, value: any) => {
    const next = { ...settings, [key]: value };
    setSettings(next);
    try {
      await api.settings.update({ [key]: value });
      setSaved(true);
      setTimeout(() => setSaved(false), 1500);
    } catch {}
  };

  const toggleBool = (key: string) => updateSetting(key, !settings[key]);
  const hasKey = (key: string) => Object.prototype.hasOwnProperty.call(schemaDefaults, key);

  if (loading) {
    return (
      <div className="h-full flex items-center justify-center">
        <p className="text-sm text-white/20">Loading settings...</p>
      </div>
    );
  }

  const sections = [
    {
      title: "Voice & Audio",
      icon: Mic,
      color: "#7C6AEF",
      items: [
        ...(hasKey("voice_enabled") ? [{ type: "toggle" as const, label: "Voice Interface", desc: "Enable voice commands and responses", key: "voice_enabled", color: "#7C6AEF" }] : []),
        ...(hasKey("auto_listen") ? [{ type: "toggle" as const, label: "Auto-Listen Mode", desc: "Always listen for wake word", key: "auto_listen", color: "#7C6AEF" }] : []),
        ...(hasKey("voice_continuous_mode") ? [{ type: "toggle" as const, label: "Continuous Voice", desc: "Keep listening until manually stopped", key: "voice_continuous_mode", color: "#7C6AEF" }] : []),
        ...(hasKey("wake_word") ? [{ type: "input" as const, inputType: "text" as const, label: "Wake Word", desc: "Word that activates voice command mode", key: "wake_word", color: "#7C6AEF" }] : []),
        ...(hasKey("voice_silence_ms") ? [{ type: "input" as const, inputType: "number" as const, min: 500, max: 3000, label: "Silence Timeout (ms)", desc: "End command after this much silence", key: "voice_silence_ms", color: "#7C6AEF" }] : []),
        ...(voiceOptions.length > 0
          ? [{ type: "select" as const, label: "TTS Voice", desc: "Text-to-speech voice", key: "tts_voice", color: "#7C6AEF", options: voiceOptions }]
          : []),
      ],
    },
    ...(hasKey("notification_sound")
      ? [{
          title: "Notifications",
          icon: Bell,
          color: "#00D4FF",
          items: [
            { type: "toggle" as const, label: "Notification Sound", desc: "Play sound for system alerts", key: "notification_sound", color: "#00D4FF" },
          ],
        }]
      : []),
    ...(hasKey("welcome_chips")
      ? [{
          title: "System",
          icon: Zap,
          color: "#4ECDC4",
          items: [
            { type: "toggle" as const, label: "Welcome Chips", desc: "Show quick actions on empty chat", key: "welcome_chips", color: "#4ECDC4" },
          ],
        }]
      : []),
  ];

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="max-w-2xl mx-auto space-y-6">
        <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} className="space-y-1">
          <div className="flex items-center gap-3">
            <h2 className="text-lg text-white/80 tracking-wide">Settings</h2>
            {saved && (
              <motion.span initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="text-[10px] text-[#4ECDC4]">
                Saved
              </motion.span>
            )}
          </div>
          <p className="text-xs text-white/30">Configure JARVIS system preferences</p>
        </motion.div>

        {sections.map((section, si) => (
          <GlassCard key={section.title} delay={si * 0.1} className="overflow-hidden">
            <div className="p-4 border-b border-white/[0.04] flex items-center gap-3">
              <div className="w-8 h-8 rounded-xl flex items-center justify-center" style={{ backgroundColor: `${section.color}12` }}>
                <section.icon className="w-4 h-4" style={{ color: section.color }} />
              </div>
              <span className="text-sm text-white/70">{section.title}</span>
            </div>
            <div className="divide-y divide-white/[0.03]">
              {section.items.map((item: any) => (
                <div key={item.key} className="flex items-center justify-between px-4 py-3.5 hover:bg-white/[0.015] transition-colors">
                  <div className="space-y-0.5">
                    <p className="text-xs text-white/70">{item.label}</p>
                    <p className="text-[11px] text-white/25">{item.desc}</p>
                  </div>
                  {item.type === "toggle" ? (
                    <Toggle enabled={!!settings[item.key]} onChange={() => toggleBool(item.key)} color={item.color} />
                  ) : item.type === "select" ? (
                    <SelectField value={settings[item.key] || ""} options={item.options} onChange={(v) => updateSetting(item.key, v)} />
                  ) : item.type === "input" ? (
                    <InputField
                      type={item.inputType}
                      value={settings[item.key] ?? ""}
                      min={item.min}
                      max={item.max}
                      onChange={(v) => updateSetting(item.key, item.inputType === "number" ? Number(v) : v)}
                    />
                  ) : null}
                </div>
              ))}
            </div>
          </GlassCard>
        ))}

        <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.5 }} className="text-center py-4 space-y-1">
          <p className="text-[11px] text-white/15 font-mono">JARVIS · Build {new Date().toISOString().slice(0, 10).replace(/-/g, "")}</p>
        </motion.div>
      </div>
    </div>
  );
}
