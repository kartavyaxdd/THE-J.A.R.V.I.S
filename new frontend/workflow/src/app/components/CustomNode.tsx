import React, { memo } from "react";
import { Handle, Position } from "@xyflow/react";
import { BLOCKS } from "./Sidebar";
import { motion } from "motion/react";
import { Loader2, Check, X, MoreHorizontal, Trash2 } from "lucide-react";

export const CustomNode = memo(({ data, isConnectable, selected }: any) => {
  const blockDef = BLOCKS.find(b => b.type === data.type);
  const Icon = blockDef?.icon || BLOCKS[0].icon;
  const bgColor = blockDef?.bg || "rgba(0,212,255,0.15)";
  const iconColor = blockDef?.iconColor || "#00D4FF";
  const glowColor = blockDef?.color || "#00D4FF";
  const isRunning = data.status === "running";
  const isSuccess = data.status === "success";
  const isError = data.status === "error";

  return (
    <motion.div
      className="relative w-[260px] rounded-[16px] transition-all cursor-pointer overflow-visible"
      style={{
        background: "rgba(8, 8, 24, 0.92)",
        backdropFilter: "blur(24px)",
        border: `1px solid ${
          isRunning
            ? "rgba(0,212,255,0.5)"
            : isSuccess
            ? "rgba(78,205,196,0.4)"
            : isError
            ? "rgba(255,59,48,0.4)"
            : selected
            ? "rgba(0,212,255,0.35)"
            : "rgba(0,212,255,0.08)"
        }`,
        boxShadow: isRunning
          ? "0 0 30px rgba(0,212,255,0.2), 0 0 60px rgba(0,212,255,0.05), inset 0 0 30px rgba(0,212,255,0.03)"
          : isSuccess
          ? "0 0 20px rgba(78,205,196,0.15), 0 4px 20px rgba(0,0,0,0.4)"
          : isError
          ? "0 0 20px rgba(255,59,48,0.15), 0 4px 20px rgba(0,0,0,0.4)"
          : selected
          ? "0 0 25px rgba(0,212,255,0.12), 0 4px 24px rgba(0,0,0,0.5)"
          : "0 4px 24px rgba(0,0,0,0.5)",
        opacity: isError ? 0.85 : 1,
      }}
      initial={false}
      animate={{
        scale: selected ? 1.02 : 1,
      }}
      whileHover={{ scale: 1.015 }}
      whileTap={{ scale: 0.99 }}
      transition={{ type: "spring", stiffness: 400, damping: 30 }}
    >
      {/* Running scan line */}
      {isRunning && <div className="node-scan-line" />}

      {/* Color accent strip on the left */}
      <div
        className="absolute left-0 top-3 bottom-3 w-[3px] rounded-full"
        style={{
          background: glowColor,
          boxShadow: `0 0 8px ${glowColor}66`,
          opacity: selected || isRunning ? 1 : 0.5,
        }}
      />

      {/* Target Handle */}
      <Handle
        type="target"
        position={Position.Top}
        isConnectable={isConnectable}
        className="!w-3 !h-3 !border-0 !rounded-full z-10"
        style={{
          top: -6,
          background: selected || isRunning ? "#00D4FF" : "rgba(0,212,255,0.3)",
          boxShadow:
            selected || isRunning
              ? "0 0 8px rgba(0,212,255,0.6), 0 0 2px rgba(0,212,255,0.8)"
              : "0 0 4px rgba(0,0,0,0.5)",
        }}
      />

      <div className="flex flex-col relative z-10 overflow-hidden rounded-[16px]">
        {/* Header */}
        <div
          className="flex items-center justify-between px-4 py-3"
          style={{
            background:
              isRunning
                ? "rgba(0,212,255,0.04)"
                : "rgba(255,255,255,0.015)",
            borderBottom: "1px solid rgba(255,255,255,0.04)",
          }}
        >
          <div className="flex items-center gap-3 min-w-0">
            <div
              className="w-9 h-9 rounded-[10px] flex items-center justify-center shrink-0 relative"
              style={{
                backgroundColor: bgColor,
                boxShadow: `0 0 12px ${glowColor}22`,
              }}
            >
              <Icon size={17} color={iconColor} strokeWidth={2.5} />
              {isRunning && (
                <div
                  className="absolute inset-0 rounded-[10px] animate-ping"
                  style={{
                    background: `${glowColor}15`,
                    animationDuration: "1.5s",
                  }}
                />
              )}
            </div>
            <div className="flex flex-col min-w-0">
              <span className="text-[rgba(255,255,255,0.95)] text-[14px] leading-tight tracking-tight truncate">
                {data.label || blockDef?.label}
              </span>
              <span className="text-[rgba(255,255,255,0.35)] text-[11px] mt-0.5 font-mono">
                {data.id || "node"}
              </span>
            </div>
          </div>

          {/* Status */}
          <div className="flex items-center justify-center w-7 h-7 shrink-0">
            {isRunning && (
              <div className="relative">
                <Loader2
                  size={16}
                  className="animate-spin text-[#00D4FF]"
                  style={{ filter: "drop-shadow(0 0 4px rgba(0,212,255,0.5))" }}
                />
              </div>
            )}
            {isSuccess && (
              <div
                className="bg-[#4ECDC4] text-white rounded-full p-0.5"
                style={{ boxShadow: "0 0 10px rgba(78,205,196,0.4)" }}
              >
                <Check size={12} strokeWidth={3} />
              </div>
            )}
            {isError && (
              <div
                className="bg-[#FF3B30] text-white rounded-full p-0.5"
                style={{ boxShadow: "0 0 10px rgba(255,59,48,0.4)" }}
              >
                <X size={12} strokeWidth={3} />
              </div>
            )}
            {!data.status ||
              (data.status === "idle" && !isRunning && !isSuccess && !isError && (
                <MoreHorizontal
                  size={16}
                  className="text-[rgba(255,255,255,0.2)]"
                />
              ))}
          </div>
        </div>

        {/* Body */}
        <div className="px-4 py-3 min-h-[40px] flex flex-col justify-center gap-1.5">
          {Object.keys(data)
            .filter(
              (k) =>
                ![
                  "id",
                  "label",
                  "type",
                  "icon",
                  "status",
                  "description",
                  "timeout",
                  "retries",
                  "retryDelay",
                  "backoff",
                  "retry",
                ].includes(k)
            )
            .slice(0, 2)
            .map((key) => (
              <div
                key={key}
                className="flex items-center gap-2 text-[11px] truncate"
              >
                <span className="text-[rgba(255,255,255,0.3)] capitalize w-14 truncate font-mono">
                  {key}
                </span>
                <span className="text-[rgba(255,255,255,0.7)] truncate bg-[rgba(255,255,255,0.03)] px-2 py-0.5 rounded flex-1 border border-[rgba(255,255,255,0.04)] font-mono">
                  {String(data[key] || "")}
                </span>
              </div>
            ))}
          {Object.keys(data).filter(
            (k) =>
              ![
                "id",
                "label",
                "type",
                "icon",
                "status",
                "description",
                "timeout",
                "retries",
                "retryDelay",
                "backoff",
                "retry",
              ].includes(k)
          ).length === 0 && (
            <div className="text-[11px] text-[rgba(255,255,255,0.2)] font-mono flex items-center gap-1.5">
              <div
                className="w-1.5 h-1.5 rounded-full"
                style={{ background: glowColor, opacity: 0.5 }}
              />
              Awaiting configuration
            </div>
          )}
        </div>
      </div>

      {/* Source Handle */}
      <Handle
        type="source"
        position={Position.Bottom}
        isConnectable={isConnectable}
        className="!w-3 !h-3 !border-0 !rounded-full z-10"
        style={{
          bottom: -6,
          background: selected || isRunning ? "#00D4FF" : "rgba(0,212,255,0.3)",
          boxShadow:
            selected || isRunning
              ? "0 0 8px rgba(0,212,255,0.6), 0 0 2px rgba(0,212,255,0.8)"
              : "0 0 4px rgba(0,0,0,0.5)",
        }}
      />
    </motion.div>
  );
});
