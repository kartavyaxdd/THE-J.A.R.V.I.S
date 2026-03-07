import React, { useState, useCallback, useRef } from "react";
import {
  ReactFlow,
  ReactFlowProvider,
  addEdge,
  useNodesState,
  useEdgesState,
  Controls,
  Background,
  BackgroundVariant,
  Connection,
  ConnectionLineType,
  Edge,
  Node,
  MarkerType,
  MiniMap,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import "../styles/custom.css";
import "../styles/fonts.css";
import { motion, AnimatePresence } from "motion/react";
import {
  Play,
  ChevronDown,
  Workflow,
  RotateCcw,
} from "lucide-react";

import { CustomNode } from "./components/CustomNode";
import { GlowEdge } from "./components/GlowEdge";
import { Sidebar, BLOCKS } from "./components/Sidebar";
import { ConfigPanel } from "./components/ConfigPanel";
import { TerminalLog } from "./components/TerminalLog";

const nodeTypes = { custom: CustomNode };
const edgeTypes = { glow: GlowEdge };

let id = 1;
const getId = () => `step_${id++}`;

export default function App() {
  const reactFlowWrapper = useRef<HTMLDivElement>(null);
  const [nodes, setNodes, onNodesChange] = useNodesState<Node>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);
  const [reactFlowInstance, setReactFlowInstance] = useState<any>(null);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const selectedNode = nodes.find((n) => n.id === selectedNodeId);
  const [isExecuting, setIsExecuting] = useState(false);
  const [workflowName, setWorkflowName] = useState("Untitled Workflow");
  const [isEditingName, setIsEditingName] = useState(false);

  const [logs, setLogs] = useState<
    {
      time: string;
      msg: string;
      type: "info" | "success" | "error" | "system";
    }[]
  >([
    {
      time: new Date().toISOString().split("T")[1].slice(0, 8),
      msg: "J.A.R.V.I.S. initialized. All systems online.",
      type: "system",
    },
  ]);

  const addLog = (
    msg: string,
    type: "info" | "success" | "error" | "system" = "info"
  ) => {
    setLogs((prev) => [
      ...prev,
      { time: new Date().toISOString().split("T")[1].slice(0, 8), msg, type },
    ]);
  };

  const onConnect = useCallback(
    (params: Connection | Edge) =>
      setEdges((eds) =>
        addEdge(
          {
            ...params,
            type: "glow",
            data: { active: false },
            markerEnd: {
              type: MarkerType.ArrowClosed,
              color: "rgba(0,212,255,0.5)",
              width: 16,
              height: 16,
            },
          },
          eds
        )
      ),
    [setEdges]
  );

  const onDragOver = useCallback((event: React.DragEvent) => {
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
  }, []);

  const onDrop = useCallback(
    (event: React.DragEvent) => {
      event.preventDefault();
      if (!reactFlowInstance) return;

      const type = event.dataTransfer.getData("application/reactflow");
      const name = event.dataTransfer.getData("nodeName");

      if (!type) return;

      const position = reactFlowInstance.screenToFlowPosition({
        x: event.clientX,
        y: event.clientY,
      });

      const newNodeId = getId();
      const newNode: Node = {
        id: newNodeId,
        type: "custom",
        position,
        data: { id: newNodeId, label: name, type, status: "idle" },
      };

      setNodes((nds) => nds.concat(newNode));
      addLog(`Added ${name} node.`, "info");
      setSelectedNodeId(newNodeId);
    },
    [reactFlowInstance, setNodes]
  );

  const onNodeClick = (_: React.MouseEvent, node: Node) => {
    setSelectedNodeId(node.id);
  };

  const onPaneClick = () => {
    setSelectedNodeId(null);
  };

  const updateNodeData = (id: string, data: any) => {
    setNodes((nds) =>
      nds.map((node) => {
        if (node.id === id) {
          node.data = { ...node.data, ...data };
        }
        return node;
      })
    );
  };

  const deleteNode = (id: string) => {
    setNodes((nds) => nds.filter((n) => n.id !== id));
    setEdges((eds) => eds.filter((e) => e.source !== id && e.target !== id));
    setSelectedNodeId(null);
    addLog(`Removed node ${id}.`, "info");
  };

  const handleRun = async () => {
    if (nodes.length === 0) {
      addLog("No actions configured in the canvas.", "error");
      return;
    }

    setIsExecuting(true);
    addLog(`Executing workflow: ${workflowName}`, "system");

    const sortedNodes = [...nodes].sort(
      (a, b) => a.position.y - b.position.y || a.position.x - b.position.x
    );

    for (let i = 0; i < sortedNodes.length; i++) {
      const node = sortedNodes[i];

      // Highlight active edges
      setEdges((eds) =>
        eds.map((e) => ({
          ...e,
          data: {
            ...e.data,
            active: e.source === node.id || e.target === node.id,
          },
        }))
      );

      setNodes((nds) =>
        nds.map((n) =>
          n.id === node.id
            ? { ...n, data: { ...n.data, status: "running" } }
            : n
        )
      );
      addLog(`Running ${node.data.label}...`, "info");

      await new Promise((r) => setTimeout(r, 1200));

      const isError = Math.random() > 0.9;

      if (isError) {
        setNodes((nds) =>
          nds.map((n) =>
            n.id === node.id
              ? { ...n, data: { ...n.data, status: "error" } }
              : n
          )
        );
        addLog(`Error in ${node.data.label}.`, "error");
        if (!node.data.retry) break;
      } else {
        setNodes((nds) =>
          nds.map((n) =>
            n.id === node.id
              ? { ...n, data: { ...n.data, status: "success" } }
              : n
          )
        );
        addLog(`Completed ${node.data.label}.`, "success");
      }
    }

    // Reset edges
    setEdges((eds) =>
      eds.map((e) => ({ ...e, data: { ...e.data, active: false } }))
    );
    setIsExecuting(false);
    addLog("Execution finished.", "system");
  };

  const resetWorkflow = () => {
    setNodes((nds) =>
      nds.map((n) => ({ ...n, data: { ...n.data, status: "idle" } }))
    );
    setEdges((eds) =>
      eds.map((e) => ({ ...e, data: { ...e.data, active: false } }))
    );
    addLog("Workflow state reset.", "system");
  };

  return (
    <div
      className="w-full h-screen text-white flex flex-col font-sans overflow-hidden relative selection:bg-[#00D4FF]/20 selection:text-[#00D4FF]"
      style={{ background: "#050510" }}
    >
      {/* Top Bar */}
      <header
        className="h-[52px] flex items-center justify-between px-5 z-30 shrink-0"
        style={{
          background: "rgba(8,8,24,0.85)",
          backdropFilter: "blur(24px)",
          borderBottom: "1px solid rgba(0,212,255,0.06)",
        }}
      >
        <div className="flex items-center gap-4 flex-1">
          {/* JARVIS badge */}
          <div className="flex items-center gap-2">
            <div
              className="w-2 h-2 rounded-full bg-[#00D4FF]"
              style={{
                boxShadow: "0 0 6px rgba(0,212,255,0.6)",
                animation: "pulse-ring 2s infinite",
              }}
            />
            <span className="text-[10px] text-[rgba(255,255,255,0.3)] uppercase tracking-[0.2em] font-mono hidden md:block">
              J.A.R.V.I.S.
            </span>
          </div>

          <div className="w-px h-5 bg-[rgba(255,255,255,0.06)] hidden md:block" />

          {/* Workflow name */}
          {isEditingName ? (
            <input
              autoFocus
              value={workflowName}
              onChange={(e) => setWorkflowName(e.target.value)}
              onBlur={() => setIsEditingName(false)}
              onKeyDown={(e) => e.key === "Enter" && setIsEditingName(false)}
              className="bg-transparent text-[#00D4FF] text-[14px] focus:outline-none w-56 border-b border-[rgba(0,212,255,0.4)] pb-0.5"
            />
          ) : (
            <button
              onClick={() => setIsEditingName(true)}
              className="text-[14px] text-[rgba(255,255,255,0.85)] flex items-center gap-1.5 hover:text-white px-1.5 py-1 rounded-md hover:bg-[rgba(255,255,255,0.04)] transition-all"
            >
              {workflowName}
              <ChevronDown
                size={12}
                className="text-[rgba(255,255,255,0.3)]"
              />
            </button>
          )}

          {/* Stats */}
          <div className="hidden md:flex items-center gap-3 ml-3">
            <span className="text-[10px] text-[rgba(255,255,255,0.2)] font-mono">
              <span className="text-[rgba(0,212,255,0.5)]">{nodes.length}</span>{" "}
              nodes
            </span>
            <span className="text-[10px] text-[rgba(255,255,255,0.2)] font-mono">
              <span className="text-[rgba(0,212,255,0.5)]">{edges.length}</span>{" "}
              edges
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {/* Reset */}
          <button
            onClick={resetWorkflow}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[rgba(255,255,255,0.4)] text-[12px] hover:text-[rgba(255,255,255,0.7)] hover:bg-[rgba(255,255,255,0.04)] transition-all"
            title="Reset status"
          >
            <RotateCcw size={13} />
          </button>

          {/* Run */}
          {isExecuting ? (
            <button
              disabled
              className="flex items-center gap-2 px-4 py-1.5 rounded-lg text-[rgba(255,255,255,0.4)] text-[12px] cursor-not-allowed font-mono"
              style={{
                background: "rgba(0,212,255,0.06)",
                border: "1px solid rgba(0,212,255,0.1)",
              }}
            >
              <div className="w-2 h-2 rounded-full bg-[#00D4FF] animate-pulse" />
              Running...
            </button>
          ) : (
            <button
              onClick={handleRun}
              className="flex items-center gap-2 px-5 py-1.5 rounded-lg text-[#050510] transition-all text-[12px]"
              style={{
                background:
                  "linear-gradient(135deg, #00D4FF, #00B4E6)",
                boxShadow:
                  "0 0 20px rgba(0,212,255,0.3), 0 2px 8px rgba(0,0,0,0.3)",
              }}
            >
              <Play size={12} fill="currentColor" />
              Execute
            </button>
          )}
        </div>
      </header>

      {/* Main Workspace */}
      <div className="flex-1 flex overflow-hidden z-10">
        <Sidebar />

        {/* Center Canvas */}
        <div className="flex-1 h-full relative" ref={reactFlowWrapper}>
          {/* Animated grid overlay */}
          <div className="jarvis-grid-overlay" />
          <div className="jarvis-scanline" />

          <ReactFlowProvider>
            <ReactFlow
              nodes={nodes}
              edges={edges}
              onNodesChange={onNodesChange}
              onEdgesChange={onEdgesChange}
              onConnect={onConnect}
              onInit={setReactFlowInstance}
              onDrop={onDrop}
              onDragOver={onDragOver}
              onNodeClick={onNodeClick}
              onPaneClick={onPaneClick}
              nodeTypes={nodeTypes}
              edgeTypes={edgeTypes}
              defaultEdgeOptions={{
                type: "glow",
                markerEnd: {
                  type: MarkerType.ArrowClosed,
                  color: "rgba(0,212,255,0.5)",
                  width: 16,
                  height: 16,
                },
              }}
              fitView
              className="bg-transparent"
              connectionLineStyle={{
                stroke: "#00D4FF",
                strokeWidth: 2,
                strokeDasharray: "6 3",
              }}
              connectionLineType={ConnectionLineType.SmoothStep}
            >
              <Background
                gap={40}
                color="rgba(0,212,255,0.04)"
                variant={BackgroundVariant.Dots}
                size={1}
              />

              <Controls
                className="overflow-hidden !rounded-xl"
                style={{
                  background: "rgba(8,8,24,0.85)",
                  backdropFilter: "blur(16px)",
                  border: "1px solid rgba(0,212,255,0.08)",
                  borderRadius: "12px",
                }}
              />
              <MiniMap
                className="!rounded-xl overflow-hidden"
                style={{
                  background: "rgba(8,8,24,0.85)",
                  backdropFilter: "blur(16px)",
                  border: "1px solid rgba(0,212,255,0.08)",
                  borderRadius: "12px",
                  width: 160,
                  height: 100,
                }}
                nodeColor={(node) => {
                  const blockDef = BLOCKS.find(
                    (b) => b.type === node.data?.type
                  );
                  return blockDef ? blockDef.color : "#00D4FF";
                }}
                maskColor="rgba(5, 5, 16, 0.75)"
              />
            </ReactFlow>
          </ReactFlowProvider>

          {/* Empty canvas state */}
          {nodes.length === 0 && (
            <div className="absolute inset-0 flex items-center justify-center pointer-events-none z-[5]">
              <motion.div
                initial={{ opacity: 0, scale: 0.95 }}
                animate={{ opacity: 1, scale: 1 }}
                className="text-center"
              >
                <div
                  className="w-20 h-20 mx-auto mb-5 rounded-2xl border border-dashed border-[rgba(0,212,255,0.12)] flex items-center justify-center"
                  style={{
                    background: "rgba(0,212,255,0.02)",
                  }}
                >
                  <Workflow
                    size={32}
                    className="text-[rgba(0,212,255,0.2)]"
                  />
                </div>
                <h3 className="text-[rgba(255,255,255,0.4)] text-[15px] tracking-tight mb-1">
                  Start building your workflow
                </h3>
                <p className="text-[rgba(255,255,255,0.2)] text-[12px] max-w-[260px]">
                  Drag actions from the sidebar and connect them to create an
                  automated pipeline
                </p>
              </motion.div>
            </div>
          )}
        </div>

        <ConfigPanel
          selectedNode={selectedNode}
          updateNodeData={updateNodeData}
          onDeleteNode={deleteNode}
        />
      </div>

      <TerminalLog logs={logs} onClear={() => setLogs([])} />
    </div>
  );
}