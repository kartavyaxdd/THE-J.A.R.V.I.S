import React from "react";
import {
  BaseEdge,
  getSmoothStepPath,
  EdgeLabelRenderer,
  type EdgeProps,
} from "@xyflow/react";

export const GlowEdge = ({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  style = {},
  data,
  selected,
}: EdgeProps) => {
  const [edgePath, labelX, labelY] = getSmoothStepPath({
    sourceX,
    sourceY,
    sourcePosition,
    targetX,
    targetY,
    targetPosition,
    borderRadius: 20,
  });

  const isActive = (data as any)?.active;
  const strokeColor = isActive ? "#00D4FF" : "rgba(0,212,255,0.3)";

  return (
    <>
      {/* Outer glow layer */}
      <path
        d={edgePath}
        fill="none"
        stroke={strokeColor}
        strokeWidth={isActive ? 10 : 5}
        strokeOpacity={isActive ? 0.15 : 0.05}
        style={{ filter: `blur(${isActive ? 6 : 3}px)` }}
      />

      {/* Main edge */}
      <BaseEdge
        id={id}
        path={edgePath}
        style={{
          stroke: strokeColor,
          strokeWidth: isActive ? 2 : 1.5,
          strokeDasharray: isActive ? "8 4" : "none",
          filter: isActive
            ? "drop-shadow(0 0 4px rgba(0,212,255,0.5))"
            : "none",
          ...style,
        }}
      />

      {/* Custom arrowhead at target */}
      <EdgeLabelRenderer>
        <div
          style={{
            position: "absolute",
            transform: `translate(-50%, -50%) translate(${targetX}px,${targetY - 12}px)`,
            pointerEvents: "none",
          }}
        >
          <svg width="12" height="8" viewBox="0 0 12 8">
            <polygon
              points="6,8 0,0 12,0"
              fill={strokeColor}
              style={{
                filter: isActive
                  ? "drop-shadow(0 0 3px rgba(0,212,255,0.5))"
                  : "none",
              }}
            />
          </svg>
        </div>
      </EdgeLabelRenderer>

      {/* Connection label on select */}
      {selected && (
        <EdgeLabelRenderer>
          <div
            style={{
              position: "absolute",
              transform: `translate(-50%, -50%) translate(${labelX}px,${labelY}px)`,
              pointerEvents: "all",
              background: "rgba(8,8,24,0.92)",
              border: "1px solid rgba(0,212,255,0.2)",
              borderRadius: "6px",
              padding: "2px 10px",
              fontSize: "10px",
              color: "#00D4FF",
              backdropFilter: "blur(8px)",
              boxShadow: "0 0 10px rgba(0,212,255,0.1)",
              fontFamily: "monospace",
            }}
          >
            connected
          </div>
        </EdgeLabelRenderer>
      )}
    </>
  );
};
