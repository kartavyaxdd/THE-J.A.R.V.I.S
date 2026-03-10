import React, { useState, useEffect } from "react";
import { Settings2, AlertCircle, Trash2 } from "lucide-react";
import { Node } from "@xyflow/react";
import { BLOCKS } from "./Sidebar";
import { motion, AnimatePresence } from "motion/react";

const inputClass =
  "w-full bg-[rgba(255,255,255,0.03)] border border-[rgba(255,255,255,0.06)] rounded-[8px] px-3 py-2 text-[13px] text-[rgba(255,255,255,0.85)] jarvis-input transition-all placeholder:text-[rgba(255,255,255,0.2)] hover:border-[rgba(0,212,255,0.15)]";
const labelClass = "text-[12px] text-[rgba(255,255,255,0.5)] block";
const sectionTitleClass =
  "text-[11px] text-[#00D4FF] uppercase tracking-widest font-mono";

export const ConfigPanel = ({
  selectedNode,
  updateNodeData,
  onDeleteNode,
}: {
  selectedNode?: Node;
  updateNodeData: (id: string, data: any) => void;
  onDeleteNode?: (id: string) => void;
}) => {
  const [formData, setFormData] = useState<any>({});

  useEffect(() => {
    if (selectedNode) {
      setFormData({ ...selectedNode.data, id: selectedNode.id });
    } else {
      setFormData({});
    }
  }, [selectedNode]);

  const handleChange = (
    e: React.ChangeEvent<
      HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement
    >
  ) => {
    const value =
      e.target.type === "checkbox"
        ? (e.target as HTMLInputElement).checked
        : e.target.value;
    setFormData((prev: any) => ({ ...prev, [e.target.name]: value }));
    if (selectedNode) {
      updateNodeData(selectedNode.id, {
        ...formData,
        [e.target.name]: value,
      });
    }
  };

  if (!selectedNode) {
    return (
      <aside className="w-[300px] jarvis-glass flex flex-col items-center justify-center p-8 text-center shrink-0 z-20">
        <div className="relative w-20 h-20 flex items-center justify-center mb-5">
          <div
            className="absolute inset-0 rounded-2xl border border-dashed border-[rgba(0,212,255,0.12)]"
            style={{ borderRadius: "20px" }}
          />
          <Settings2
            className="text-[rgba(0,212,255,0.25)]"
            size={30}
            strokeWidth={1.5}
          />
        </div>
        <h3 className="text-[rgba(255,255,255,0.7)] text-[14px] tracking-tight">
          No Action Selected
        </h3>
        <p className="text-[rgba(255,255,255,0.3)] text-[12px] mt-1.5 leading-relaxed max-w-[200px]">
          Click an action on the canvas to configure it here
        </p>
      </aside>
    );
  }

  const blockDef = BLOCKS.find((b) => b.type === selectedNode.data?.type);

  return (
    <AnimatePresence mode="wait">
      <motion.aside
        key={selectedNode.id}
        initial={{ opacity: 0, x: 10 }}
        animate={{ opacity: 1, x: 0 }}
        exit={{ opacity: 0, x: 10 }}
        transition={{ duration: 0.15 }}
        className="w-[300px] jarvis-glass flex flex-col z-20 overflow-y-auto custom-scrollbar shrink-0"
      >
        {/* Header with node type branding */}
        <div className="sticky top-0 z-10 bg-[rgba(8,8,24,0.95)] backdrop-blur-xl">
          <div
            className="p-4 flex items-center gap-3 border-b border-[rgba(255,255,255,0.04)]"
            style={{
              background: `linear-gradient(135deg, ${blockDef?.color}08, transparent)`,
            }}
          >
            <div
              className="w-10 h-10 rounded-[10px] flex items-center justify-center shrink-0"
              style={{
                backgroundColor: blockDef?.bg,
                boxShadow: `0 0 15px ${blockDef?.color}20`,
              }}
            >
              {blockDef && (
                <blockDef.icon
                  size={18}
                  color={blockDef.iconColor}
                  strokeWidth={2.5}
                />
              )}
            </div>
            <div className="flex-1 min-w-0">
              <div className="text-[14px] text-[rgba(255,255,255,0.9)] truncate">
                {formData.label || blockDef?.label}
              </div>
              <div className="text-[11px] text-[rgba(255,255,255,0.35)] font-mono truncate">
                {selectedNode.id} &middot;{" "}
                <span style={{ color: blockDef?.color }}>
                  {blockDef?.cat || blockDef?.type}
                </span>
              </div>
            </div>
            {onDeleteNode && (
              <button
                onClick={() => onDeleteNode(selectedNode.id)}
                className="w-8 h-8 flex items-center justify-center rounded-lg text-[rgba(255,255,255,0.25)] hover:text-[#FF3B30] hover:bg-[rgba(255,59,48,0.08)] transition-all shrink-0"
                title="Delete node"
              >
                <Trash2 size={15} />
              </button>
            )}
          </div>
        </div>

        <div className="p-4 flex-1 space-y-6">
          {/* GENERAL */}
          <div className="space-y-3">
            <h3 className={sectionTitleClass}>General</h3>
            <div className="space-y-1.5">
              <label className={labelClass}>Name</label>
              <input
                name="label"
                value={formData.label || ""}
                onChange={handleChange}
                className={inputClass}
              />
            </div>
            <div className="space-y-1.5">
              <label className={labelClass}>Description</label>
              <textarea
                name="description"
                value={formData.description || ""}
                onChange={handleChange}
                rows={2}
                className={`${inputClass} resize-none`}
                placeholder="Optional notes..."
              />
            </div>
          </div>

          <div className="h-px bg-[rgba(255,255,255,0.04)]" />

          {/* ACTION-SPECIFIC */}
          <div className="space-y-3">
            <h3 className={sectionTitleClass}>
              {blockDef?.label} Config
            </h3>

            {selectedNode.data?.type === "log" && (
              <div className="space-y-1.5">
                <label className={labelClass}>Message</label>
                <textarea
                  name="message"
                  value={formData.message || ""}
                  onChange={handleChange}
                  rows={3}
                  className={`${inputClass} font-mono resize-none`}
                  placeholder="Text to print..."
                />
              </div>
            )}

            {selectedNode.data?.type === "notification" && (
              <>
                <div className="space-y-1.5">
                  <label className={labelClass}>Title</label>
                  <input
                    name="title"
                    value={formData.title || ""}
                    onChange={handleChange}
                    className={inputClass}
                  />
                </div>
                <div className="space-y-1.5">
                  <label className={labelClass}>Message</label>
                  <textarea
                    name="message"
                    value={formData.message || ""}
                    onChange={handleChange}
                    className={`${inputClass} resize-none`}
                    rows={2}
                  />
                </div>
                <div className="space-y-1.5">
                  <label className={labelClass}>Priority</label>
                  <select
                    name="priority"
                    value={formData.priority || "normal"}
                    onChange={handleChange}
                    className={`${inputClass} appearance-none`}
                  >
                    <option value="low">Low</option>
                    <option value="normal">Normal</option>
                    <option value="high">High</option>
                    <option value="critical">Critical</option>
                  </select>
                </div>
              </>
            )}

            {selectedNode.data?.type === "webhook" && (
              <>
                <div className="space-y-1.5">
                  <label className={labelClass}>URL</label>
                  <input
                    name="url"
                    type="url"
                    value={formData.url || ""}
                    onChange={handleChange}
                    className={`${inputClass} font-mono`}
                    placeholder="https://"
                  />
                </div>
                <div className="space-y-1.5">
                  <label className={labelClass}>Method</label>
                  <select
                    name="method"
                    value={formData.method || "POST"}
                    onChange={handleChange}
                    className={`${inputClass} appearance-none`}
                  >
                    <option>GET</option>
                    <option>POST</option>
                    <option>PUT</option>
                    <option>DELETE</option>
                  </select>
                </div>
                <div className="space-y-1.5">
                  <label className={labelClass}>JSON Body</label>
                  <textarea
                    name="body"
                    value={formData.body || ""}
                    onChange={handleChange}
                    className={`${inputClass} font-mono text-[12px] custom-scrollbar resize-none`}
                    rows={4}
                    placeholder="{}"
                  />
                </div>
              </>
            )}

            {selectedNode.data?.type === "email" && (
              <>
                <div className="space-y-1.5">
                  <label className={labelClass}>To</label>
                  <input
                    name="to"
                    type="email"
                    value={formData.to || ""}
                    onChange={handleChange}
                    className={inputClass}
                    placeholder="recipient@email.com"
                  />
                </div>
                <div className="space-y-1.5">
                  <label className={labelClass}>Subject</label>
                  <input
                    name="subject"
                    value={formData.subject || ""}
                    onChange={handleChange}
                    className={inputClass}
                  />
                </div>
                <div className="space-y-1.5">
                  <label className={labelClass}>Body</label>
                  <textarea
                    name="body"
                    value={formData.body || ""}
                    onChange={handleChange}
                    className={`${inputClass} custom-scrollbar resize-none`}
                    rows={4}
                  />
                </div>
              </>
            )}

            {selectedNode.data?.type === "llm" && (
              <>
                <div className="space-y-1.5">
                  <label className={labelClass}>Model</label>
                  <select
                    name="model"
                    value={formData.model || "gpt-4"}
                    onChange={handleChange}
                    className={`${inputClass} appearance-none`}
                  >
                    <option value="gpt-4">GPT-4 Turbo</option>
                    <option value="claude-3">Claude 3 Opus</option>
                    <option value="llama-3">Llama 3 70B</option>
                  </select>
                </div>
                <div className="space-y-1.5">
                  <label className={labelClass}>Prompt</label>
                  <textarea
                    name="prompt"
                    value={formData.prompt || ""}
                    onChange={handleChange}
                    className={`${inputClass} custom-scrollbar resize-none`}
                    rows={5}
                    placeholder="Instructions for the AI..."
                  />
                </div>
              </>
            )}

            {selectedNode.data?.type === "delay" && (
              <div className="space-y-1.5">
                <label className={labelClass}>Duration (sec)</label>
                <input
                  name="duration"
                  type="number"
                  value={formData.duration || 5}
                  onChange={handleChange}
                  className={inputClass}
                />
              </div>
            )}

            {selectedNode.data?.type === "browser_scrape" && (
              <>
                <div className="space-y-1.5">
                  <label className={labelClass}>Target URL</label>
                  <input
                    name="url"
                    type="url"
                    value={formData.url || ""}
                    onChange={handleChange}
                    className={`${inputClass} font-mono`}
                  />
                </div>
                <div className="space-y-1.5">
                  <label className={labelClass}>CSS Selectors</label>
                  <input
                    name="selectors"
                    value={formData.selectors || ""}
                    onChange={handleChange}
                    className={`${inputClass} font-mono`}
                    placeholder=".title, .content"
                  />
                </div>
              </>
            )}

            {selectedNode.data?.type === "python_code" && (
              <div className="space-y-1.5">
                <label className={labelClass}>Script</label>
                <textarea
                  name="code"
                  value={formData.code || ""}
                  onChange={handleChange}
                  className={`${inputClass} font-mono text-[12px] custom-scrollbar resize-none`}
                  rows={6}
                  placeholder={"def execute(inputs):\n  return {'status': 'ok'}"}
                />
              </div>
            )}

            {![
              "log",
              "notification",
              "webhook",
              "email",
              "llm",
              "delay",
              "browser_scrape",
              "python_code",
            ].includes(selectedNode.data?.type) && (
              <div className="text-[12px] text-[rgba(255,255,255,0.25)] italic p-3 bg-[rgba(255,255,255,0.02)] rounded-lg text-center border border-[rgba(255,255,255,0.03)]">
                No additional properties
              </div>
            )}
          </div>

          <div className="h-px bg-[rgba(255,255,255,0.04)]" />

          {/* ERROR HANDLING */}
          <div className="space-y-3">
            <h3
              className={`${sectionTitleClass} flex items-center gap-1.5`}
            >
              <AlertCircle size={12} /> Error Handling
            </h3>

            <div className="space-y-1.5">
              <label className={labelClass}>Timeout (sec)</label>
              <input
                type="number"
                name="timeout"
                value={formData.timeout || 30}
                onChange={handleChange}
                className={inputClass}
              />
            </div>

            <label className="flex items-center gap-3 p-3 bg-[rgba(255,255,255,0.02)] rounded-lg cursor-pointer hover:bg-[rgba(0,212,255,0.04)] transition-colors border border-[rgba(255,255,255,0.04)]">
              <div className="relative flex items-center justify-center">
                <input
                  type="checkbox"
                  name="retry"
                  checked={formData.retry || false}
                  onChange={handleChange}
                  className="peer sr-only"
                />
                <div className="w-9 h-5 bg-[rgba(255,255,255,0.08)] rounded-full peer-checked:bg-[#00D4FF] transition-colors after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:after:translate-x-4 shadow-inner" />
              </div>
              <span className="text-[12px] text-[rgba(255,255,255,0.7)]">
                Auto-retry on failure
              </span>
            </label>

            {formData.retry && (
              <motion.div
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: "auto" }}
                exit={{ opacity: 0, height: 0 }}
                className="pl-3 space-y-2.5 border-l-2 border-[rgba(0,212,255,0.15)] ml-1.5"
              >
                <div className="flex items-center justify-between">
                  <label className="text-[12px] text-[rgba(255,255,255,0.4)]">
                    Max Retries
                  </label>
                  <input
                    type="number"
                    name="retries"
                    min="0"
                    max="5"
                    value={formData.retries || 3}
                    onChange={handleChange}
                    className="w-14 bg-[rgba(255,255,255,0.03)] border border-[rgba(255,255,255,0.06)] rounded-md px-2 py-1 text-center text-[12px] text-[rgba(255,255,255,0.85)] jarvis-input"
                  />
                </div>
                <div className="flex items-center justify-between">
                  <label className="text-[12px] text-[rgba(255,255,255,0.4)]">
                    Delay (sec)
                  </label>
                  <input
                    type="number"
                    name="retryDelay"
                    value={formData.retryDelay || 2}
                    onChange={handleChange}
                    className="w-14 bg-[rgba(255,255,255,0.03)] border border-[rgba(255,255,255,0.06)] rounded-md px-2 py-1 text-center text-[12px] text-[rgba(255,255,255,0.85)] jarvis-input"
                  />
                </div>
              </motion.div>
            )}
          </div>
        </div>
      </motion.aside>
    </AnimatePresence>
  );
};
