import React, { useState, useCallback, useRef, useEffect } from "react";
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  addEdge,
  useNodesState,
  useEdgesState,
  Connection,
  Edge,
  Node,
  Handle,
  Position,
  ReactFlowProvider,
  useReactFlow,
  NodeProps,
  EdgeProps,
  getBezierPath,
  MarkerType,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { motion, AnimatePresence } from "motion/react";
import {
  Play,
  Plus,
  Trash2,
  Edit,
  Clock,
  AlertCircle,
  CheckCircle,
  XCircle,
  MoreVertical,
  Zap,
  GitBranch,
  X,
  Activity,
  FileText,
  ArrowRight,
  Terminal,
  Globe,
  Mail,
  Bell,
  Timer,
  Code,
  Code2,
  ChevronRight,
  ChevronDown,
  RefreshCw,
  Eye,
  Pause,
  Settings2,
  Layers,
  Bug,
  Compass,
  Camera,
  ArrowRightCircle,
  TerminalSquare,
  Folder,
  GitBranch as BranchIcon,
  ToggleRight,
  Search,
  RotateCcw,
  Loader2,
  TerminalSquareIcon,
} from "lucide-react";
import * as api from "@/lib/api";

const BLOCK_TYPES = [
  { type: "log", label: "Log Output", icon: "Terminal", color: "#00D4FF", category: "Output" },
  { type: "notification", label: "Notification", icon: "Bell", color: "#FF3B30", category: "Output" },
  { type: "webhook", label: "Webhook", icon: "Globe", color: "#00D4FF", category: "Network" },
  { type: "email", label: "Send Mail", icon: "Mail", color: "#4ECDC4", category: "Output" },
  { type: "llm", label: "AI Process", icon: "Brain", color: "#7C6AEF", category: "AI" },
  { type: "delay", label: "Wait", icon: "Timer", color: "#FF9500", category: "Flow" },
  { type: "run_skill", label: "Run Skill", icon: "Layers", color: "#7C6AEF", category: "AI" },
  { type: "reminder", label: "Reminder", icon: "Clock", color: "#FF9500", category: "Output" },
  { type: "browser_scrape", label: "Scrape Data", icon: "Bug", color: "#4ECDC4", category: "Network" },
  { type: "browser_navigate", label: "Navigate", icon: "Compass", color: "#00D4FF", category: "Network" },
  { type: "screenshot", label: "Screenshot", icon: "Camera", color: "#00D4FF", category: "Network" },
  { type: "http_request", label: "HTTP Request", icon: "ArrowRight", color: "#00D4FF", category: "Network" },
  { type: "shell_command", label: "Shell Command", icon: "TerminalSquare", color: "#4ECDC4", category: "Code" },
  { type: "python_code", label: "Python Script", icon: "Code2", color: "#FFCC00", category: "Code" },
  { type: "file_operation", label: "File Op", icon: "Folder", color: "#00D4FF", category: "Code" },
  { type: "condition", label: "Condition", icon: "GitBranch", color: "#4ECDC4", category: "Flow" },
  { type: "switch", label: "Switch", icon: "ToggleRight", color: "#7C6AEF", category: "Flow" },
];

const iconMap: Record<string, React.ComponentType<{ className?: string }>> = {
  Terminal,
  Bell,
  Globe,
  Mail,
  Brain: Code,
  Timer,
  Layers,
  Clock,
  Bug,
  Compass,
  Camera,
  ArrowRight,
  TerminalSquare,
  Code2,
  Folder,
  GitBranch: BranchIcon,
  ToggleRight,
};

interface LogEntry {
  id: string;
  type: "SYS" | "INF" | "OK" | "ERR";
  message: string;
  timestamp: Date;
}

function GlowEdge({ id, sourceX, sourceY, targetX, targetY, sourcePosition, targetPosition, selected, data }: EdgeProps) {
  const [edgePath, labelX, labelY] = getBezierPath({
    sourceX,
    sourceY,
    sourcePosition,
    targetX,
    targetY,
    targetPosition,
  });

  return (
    <>
      <path
        id={id}
        className="react-flow__edge-path"
        d={edgePath}
        stroke={selected ? "#00D4FF" : "#00D4FF"}
        strokeWidth={selected ? 3 : 2}
        strokeDasharray={data?.active ? "8 4" : "6 3"}
        fill="none"
        style={{ filter: data?.active ? "drop-shadow(0 0 6px rgba(0, 212, 255, 0.5))" : "none" }}
      />
      <path
        d={edgePath}
        stroke="transparent"
        strokeWidth={selected ? 10 : 5}
        fill="none"
        style={{ filter: data?.active ? "blur(6px)" : "blur(3px)" }}
      />
      <polygon
        points={`${labelX},${labelY - 8} ${labelX + 6},${labelY} ${labelX},${labelY + 8} ${labelX - 6},${labelY}`}
        fill={selected ? "#00D4FF" : "#00D4FF"}
        style={{ filter: data?.active ? "drop-shadow(0 0 4px rgba(0, 212, 255, 0.8))" : "none" }}
      />
    </>
  );
}

function WorkflowNode({ id, data, selected }: NodeProps) {
  const block = BLOCK_TYPES.find((b) => b.type === data.type) || BLOCK_TYPES[0];
  const IconComponent = iconMap[block.icon] || Activity;

  const statusColors: Record<string, string> = {
    idle: "border-cyan-500/20",
    running: "border-cyan-500/50 shadow-[0_0_20px_rgba(0,212,255,0.3)]",
    success: "border-teal-500/40 shadow-[0_0_15px_rgba(78,205,196,0.3)]",
    error: "border-red-500/40 shadow-[0_0_15px_rgba(255,59,48,0.3)]",
  };

  return (
    <div
      className={`w-[260px] rounded-2xl bg-[#080818ee] backdrop-blur-xl border ${
        selected ? "border-cyan-500/35 shadow-[0_0_20px_rgba(0,212,255,0.25)]" : statusColors[data.status] || "border-cyan-500/8"
      } transition-all duration-200 ${selected ? "scale-[1.02]" : "hover:scale-[1.015]"}`}
      style={{ boxShadow: selected ? "0 0 30px rgba(0, 212, 255, 0.15)" : undefined }}
    >
      <Handle
        type="target"
        position={Position.Top}
        className={`!w-3 !h-3 !border-0 ${selected || data.status === "running" ? "bg-cyan-400 shadow-[0_0_8px_rgba(0,212,255,0.8)]" : "bg-cyan-600"}`}
      />

      <div className="relative">
        <div
          className="absolute left-0 top-0 bottom-0 w-[3px] rounded-l-xl"
          style={{ backgroundColor: block.color, boxShadow: `0 0 10px ${block.color}80` }}
        />
        
        {data.status === "running" && (
          <div className="absolute inset-0 overflow-hidden rounded-2xl">
            <div className="absolute inset-x-0 h-[2px] bg-gradient-to-b from-transparent via-cyan-400 to-transparent animate-scan" />
          </div>
        )}

        <div className="p-3 pl-4">
          <div className="flex items-center gap-2 mb-2">
            <div
              className="w-9 h-9 rounded-lg flex items-center justify-center"
              style={{ backgroundColor: `${block.color}20`, boxShadow: `0 0 12px ${block.color}30` }}
            >
              <IconComponent className="w-5 h-5" style={{ color: block.color }} />
            </div>
            <div className="flex-1 min-w-0">
              <div className="flex items-center justify-between">
                <span className="text-sm font-medium text-white/95 truncate">{data.label}</span>
                <span className="text-[10px] text-white/35 font-mono ml-2">{id}</span>
              </div>
              <div className="flex items-center gap-1 mt-0.5">
                {data.status === "running" ? (
                  <Loader2 className="w-3 h-3 text-cyan-400 animate-spin" style={{ filter: "drop-shadow(0 0 4px rgba(0,212,255,0.8))" }} />
                ) : data.status === "success" ? (
                  <div className="w-3 h-3 rounded-full bg-teal-400 flex items-center justify-center" style={{ boxShadow: "0 0 6px rgba(78,205,196,0.8)" }}>
                    <CheckCircle className="w-2 h-2 text-black" />
                  </div>
                ) : data.status === "error" ? (
                  <div className="w-3 h-3 rounded-full bg-red-400 flex items-center justify-center" style={{ boxShadow: "0 0 6px rgba(255,59,48,0.8)" }}>
                    <XCircle className="w-2 h-2 text-black" />
                  </div>
                ) : (
                  <div className="w-3 h-3 rounded-full bg-white/20" />
                )}
              </div>
            </div>
          </div>

          <div className="mt-2 text-[11px] text-white/50 font-mono">
            {data.params ? (
              <div className="space-y-1">
                {Object.entries(data.params).slice(0, 2).map(([key, val]) => (
                  <div key={key} className="flex items-center gap-1">
                    <span className="text-white/30">{key}:</span>
                    <span className="text-white/70 truncate max-w-[150px]">{String(val).substring(0, 20)}</span>
                  </div>
                ))}
              </div>
            ) : (
              <div className="flex items-center gap-1">
                <div className="w-1.5 h-1.5 rounded-full" style={{ backgroundColor: block.color }} />
                <span>Awaiting configuration</span>
              </div>
            )}
          </div>
        </div>
      </div>

      <Handle
        type="source"
        position={Position.Bottom}
        className={`!w-3 !h-3 !border-0 ${selected || data.status === "running" ? "bg-cyan-400 shadow-[0_0_8px_rgba(0,212,255,0.8)]" : "bg-cyan-600"}`}
      />
    </div>
  );
}

const nodeTypes = { workflow: WorkflowNode };
const edgeTypes = { glow: GlowEdge };

interface WorkflowBuilderProps {
  workflowId?: string;
}

function WorkflowBuilderInner({ workflowId }: WorkflowBuilderProps) {
  const [nodes, setNodes, onNodesChange] = useNodesState([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState([]);
  const [selectedNode, setSelectedNode] = useState<Node | null>(null);
  const [workflowName, setWorkflowName] = useState("Untitled Workflow");
  const [isEditingName, setIsEditingName] = useState(false);
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [isExecuting, setIsExecuting] = useState(false);
  const [activeExecutionId, setActiveExecutionId] = useState<string | null>(null);
  const [terminalExpanded, setTerminalExpanded] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("All");
  const [stepCounter, setStepCounter] = useState(1);
  const reactFlowInstance = useReactFlow();

  const categories = ["All", "Network", "AI", "Code", "Flow", "Output"];
  const filteredBlocks = BLOCK_TYPES.filter((block) => {
    const matchesSearch = block.label.toLowerCase().includes(searchQuery.toLowerCase());
    const matchesCategory = categoryFilter === "All" || block.category === categoryFilter;
    return matchesSearch && matchesCategory;
  });

  useEffect(() => {
    addLog("SYS", "J.A.R.V.I.S initialized. All systems online.");
    if (workflowId) {
      loadWorkflow(workflowId);
    }
  }, [workflowId]);

  const loadWorkflow = async (id: string) => {
    try {
      const { workflow } = await api.workflows.get(id);
      setWorkflowName(workflow.name);
      
      const newNodes: Node[] = workflow.steps.map((step, index) => ({
        id: step.id,
        type: "workflow",
        position: { x: 100 + (index % 3) * 300, y: 100 + Math.floor(index / 3) * 150 },
        data: {
          type: step.action.type,
          label: step.name || step.id,
          params: step.action.params,
          status: "idle",
        },
      }));

      const newEdges: Edge[] = [];
      workflow.steps.forEach((step) => {
        (step.next_steps || []).forEach((nextStepId) => {
          newEdges.push({
            id: `e-${step.id}-${nextStepId}`,
            source: step.id,
            target: nextStepId,
            type: "glow",
            animated: false,
            markerEnd: { type: MarkerType.ArrowClosed, color: "#00D4FF" },
          });
        });
      });

      setNodes(newNodes);
      setEdges(newEdges);
      setStepCounter(workflow.steps.length + 1);
      addLog("SYS", `Loaded workflow: ${workflow.name}`);
    } catch (error) {
      addLog("ERR", `Failed to load workflow: ${error}`);
    }
  };

  const addLog = (type: LogEntry["type"], message: string) => {
    setLogs((prev) => [
      ...prev,
      { id: crypto.randomUUID(), type, message, timestamp: new Date() },
    ].slice(-50));
  };

  const onConnect = useCallback(
    (params: Connection) => {
      setEdges((eds) =>
        addEdge(
          { ...params, type: "glow", animated: false, markerEnd: { type: MarkerType.ArrowClosed, color: "#00D4FF" } },
          eds
        )
      );
    },
    [setEdges]
  );

  const onDragOver = useCallback((event: React.DragEvent) => {
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
  }, []);

  const onDrop = useCallback(
    (event: React.DragEvent) => {
      event.preventDefault();
      const type = event.dataTransfer.getData("application/reactflow");
      if (!type) return;

      const block = BLOCK_TYPES.find((b) => b.type === type);
      if (!block) return;

      const position = reactFlowInstance.screenToFlowPosition({
        x: event.clientX,
        y: event.clientY,
      });

      const newNode: Node = {
        id: `step_${stepCounter}`,
        type: "workflow",
        position,
        data: {
          type,
          label: block.label,
          params: {},
          status: "idle",
        },
      };

      setNodes((nds) => nds.concat(newNode));
      setStepCounter((c) => c + 1);
      addLog("SYS", `Added ${block.label} node.`);
    },
    [reactFlowInstance, stepCounter, setNodes]
  );

  const onNodeClick = useCallback((_: React.MouseEvent, node: Node) => {
    setSelectedNode(node);
  }, []);

  const onNodeDelete = useCallback(() => {
    if (selectedNode) {
      setNodes((nds) => nds.filter((n) => n.id !== selectedNode.id));
      setEdges((eds) => eds.filter((e) => e.source !== selectedNode.id && e.target !== selectedNode.id));
      addLog("SYS", `Removed ${selectedNode.data.label} node.`);
      setSelectedNode(null);
    }
  }, [selectedNode, setNodes, setEdges]);

  const updateNodeData = useCallback((nodeId: string, data: Record<string, any>) => {
    setNodes((nds) =>
      nds.map((node) => {
        if (node.id === nodeId) {
          return { ...node, data: { ...node.data, ...data } };
        }
        return node;
      })
    );
  }, [setNodes]);

  const handleDragStart = (event: React.DragEvent, type: string) => {
    event.dataTransfer.setData("application/reactflow", type);
    event.dataTransfer.effectAllowed = "move";
  };

  const executeWorkflow = async () => {
    if (nodes.length === 0) {
      addLog("ERR", "No nodes to execute.");
      return;
    }

    setIsExecuting(true);
    addLog("SYS", "Starting backend workflow execution...");

    const targetWorkflowId = await saveWorkflow();
    if (!targetWorkflowId) {
      setIsExecuting(false);
      return;
    }

    try {
      const executeResult = await api.workflows.execute(targetWorkflowId, { test_mode: true });
      if (!executeResult.execution_id) {
        addLog("ERR", "Workflow execution did not return an execution id.");
        setIsExecuting(false);
        return;
      }

      setActiveExecutionId(executeResult.execution_id);
      addLog("INF", `Execution started: ${executeResult.execution_id}`);

      let done = false;
      while (!done) {
        await new Promise((resolve) => setTimeout(resolve, 1000));
        const statusResult = await api.workflows.getExecutionStatus(executeResult.execution_id);
        const execution = statusResult.execution;
        const status = statusResult.status || execution?.status || "unknown";

        const stepResults = execution?.step_results || {};
        setNodes((currentNodes) =>
          currentNodes.map((node) => {
            const step = stepResults[node.id] || {};
            let nextStatus = "idle";
            if (step.status === "completed") nextStatus = "success";
            else if (step.status === "failed") nextStatus = "error";
            else if (step.status === "running") nextStatus = "running";
            return { ...node, data: { ...node.data, status: nextStatus } };
          })
        );

        if (status === "running") {
          continue;
        }

        if (status === "completed") {
          addLog("OK", "Execution completed successfully.");
        } else if (status === "failed" || status === "cancelled" || status === "timeout") {
          addLog("ERR", `Execution ${status}: ${execution?.error_message || "no error details"}`);
        } else {
          addLog("SYS", `Execution finished with status: ${status}`);
        }

        done = true;
      }
    } catch (error) {
      addLog("ERR", `Execution failed: ${error}`);
    } finally {
      setIsExecuting(false);
      setActiveExecutionId(null);
      setEdges((eds) => eds.map((e) => ({ ...e, data: { ...e.data, active: false } })));
    }
  };

  const cancelExecution = async () => {
    if (!activeExecutionId) {
      return;
    }
    try {
      await api.workflows.cancelExecution(activeExecutionId);
      addLog("SYS", `Cancellation requested for ${activeExecutionId}`);
    } catch (error) {
      addLog("ERR", `Failed to cancel execution: ${error}`);
    }
  };

  const resetWorkflow = () => {
    setNodes((nds) =>
      nds.map((n) => ({ ...n, data: { ...n.data, status: "idle" } }))
    );
    setEdges((eds) => eds.map((e) => ({ ...e, data: { ...e.data, active: false } })));
    addLog("SYS", "Workflow reset.");
  };

  const saveWorkflow = async (): Promise<string | null> => {
    const steps = nodes.map((node) => ({
      id: node.id,
      name: node.data.label,
      action: {
        type: node.data.type,
        params: node.data.params || {},
      },
      next_steps: edges.filter((e) => e.source === node.id).map((e) => e.target),
    }));

    const workflowData = {
      name: workflowName,
      description: "",
      enabled: true,
      tags: [],
      steps,
    };

    try {
      if (workflowId) {
        await api.workflows.update(workflowId, workflowData);
        addLog("OK", `Workflow "${workflowName}" saved.`);
        return workflowId;
      }

      const result = await api.workflows.create(workflowData as any);
      const createdId = result.workflow.id;
      addLog("OK", `Workflow "${workflowName}" created.`);
      return createdId;
    } catch (error) {
      addLog("ERR", `Failed to save workflow: ${error}`);
      return null;
    }
  };

  const renderConfigPanel = () => {
    if (!selectedNode) {
      return (
        <div className="h-full flex flex-col items-center justify-center text-center p-6">
          <div className="w-16 h-16 rounded-xl border-2 border-dashed border-white/10 flex items-center justify-center mb-4">
            <Settings2 className="w-8 h-8 text-white/20" />
          </div>
          <h3 className="text-white/40 font-medium mb-1">No Action Selected</h3>
          <p className="text-white/20 text-sm">Click a node to configure it</p>
        </div>
      );
    }

    const block = BLOCK_TYPES.find((b) => b.type === selectedNode.data.type) || BLOCK_TYPES[0];
    const IconComponent = iconMap[block.icon] || Activity;

    return (
      <div className="space-y-4">
        <div className="flex items-center justify-between pb-3 border-b border-white/[0.04]">
          <div className="flex items-center gap-2">
            <div
              className="w-9 h-9 rounded-lg flex items-center justify-center"
              style={{ backgroundColor: `${block.color}20` }}
            >
              <IconComponent className="w-5 h-5" style={{ color: block.color }} />
            </div>
            <div>
              <span className="text-sm font-medium text-white">{selectedNode.data.label}</span>
              <div className="flex items-center gap-1">
                <span className="text-[10px] text-white/35 font-mono">{selectedNode.id}</span>
                <span
                  className="px-1.5 py-0.5 text-[9px] rounded"
                  style={{ backgroundColor: `${block.color}20`, color: block.color }}
                >
                  {block.category}
                </span>
              </div>
            </div>
          </div>
          <button
            onClick={onNodeDelete}
            className="p-1.5 rounded-lg hover:bg-red-500/10 text-white/40 hover:text-red-400 transition-colors"
          >
            <Trash2 className="w-4 h-4" />
          </button>
        </div>

        <div>
          <label className="block text-[11px] uppercase tracking-widest text-cyan-400/70 font-mono mb-2">
            General
          </label>
          <input
            type="text"
            value={selectedNode.data.label}
            onChange={(e) => updateNodeData(selectedNode.id, { label: e.target.value })}
            className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-cyan-500/50"
            placeholder="Step name"
          />
        </div>

        <div>
          <label className="block text-[11px] uppercase tracking-widest text-cyan-400/70 font-mono mb-2">
            Action Configuration
          </label>
          {renderActionConfig(selectedNode)}
        </div>

        <div className="pt-3 border-t border-white/[0.04]">
          <label className="flex items-center gap-2 text-[11px] uppercase tracking-widest text-cyan-400/70 font-mono mb-2">
            <AlertCircle className="w-3 h-3" />
            Error Handling
          </label>
          <div className="flex items-center justify-between">
            <span className="text-sm text-white/60">Auto-retry on failure</span>
            <button className="w-10 h-5 rounded-full bg-white/[0.1] relative transition-colors">
              <div className="absolute top-0.5 left-0.5 w-4 h-4 rounded-full bg-white/40 transition-colors" />
            </button>
          </div>
        </div>
      </div>
    );
  };

  const renderActionConfig = (node: Node) => {
    const { type, params } = node.data;
    
    switch (type) {
      case "log":
        return (
          <textarea
            value={params?.message || ""}
            onChange={(e) => updateNodeData(node.id, { params: { message: e.target.value } })}
            className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-2 text-sm text-white font-mono focus:outline-none focus:border-cyan-500/50 resize-none"
            rows={3}
            placeholder="Message to log..."
          />
        );
      case "notification":
        return (
          <div className="space-y-2">
            <input
              type="text"
              value={params?.title || ""}
              onChange={(e) => updateNodeData(node.id, { params: { ...params, title: e.target.value } })}
              className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-cyan-500/50"
              placeholder="Notification title"
            />
            <textarea
              value={params?.message || ""}
              onChange={(e) => updateNodeData(node.id, { params: { ...params, message: e.target.value } })}
              className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-cyan-500/50 resize-none"
              rows={2}
              placeholder="Notification message"
            />
          </div>
        );
      case "webhook":
      case "http_request":
        return (
          <div className="space-y-2">
            <input
              type="text"
              value={params?.url || ""}
              onChange={(e) => updateNodeData(node.id, { params: { ...params, url: e.target.value } })}
              className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-2 text-sm text-white font-mono focus:outline-none focus:border-cyan-500/50"
              placeholder="https://api.example.com/endpoint"
            />
            <select
              value={params?.method || "GET"}
              onChange={(e) => updateNodeData(node.id, { params: { ...params, method: e.target.value } })}
              className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-cyan-500/50"
            >
              <option value="GET">GET</option>
              <option value="POST">POST</option>
              <option value="PUT">PUT</option>
              <option value="DELETE">DELETE</option>
            </select>
            {params?.method !== "GET" && (
              <textarea
                value={params?.body || ""}
                onChange={(e) => updateNodeData(node.id, { params: { ...params, body: e.target.value } })}
                className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-2 text-sm text-white font-mono focus:outline-none focus:border-cyan-500/50 resize-none"
                rows={3}
                placeholder='{"key": "value"}'
              />
            )}
          </div>
        );
      case "email":
        return (
          <div className="space-y-2">
            <input
              type="email"
              value={params?.to || ""}
              onChange={(e) => updateNodeData(node.id, { params: { ...params, to: e.target.value } })}
              className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-cyan-500/50"
              placeholder="recipient@example.com"
            />
            <input
              type="text"
              value={params?.subject || ""}
              onChange={(e) => updateNodeData(node.id, { params: { ...params, subject: e.target.value } })}
              className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-cyan-500/50"
              placeholder="Email subject"
            />
            <textarea
              value={params?.body || ""}
              onChange={(e) => updateNodeData(node.id, { params: { ...params, body: e.target.value } })}
              className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-cyan-500/50 resize-none"
              rows={3}
              placeholder="Email body..."
            />
          </div>
        );
      case "llm":
        return (
          <div className="space-y-2">
            <select
              value={params?.model || "llama-3.3-70b-versatile"}
              onChange={(e) => updateNodeData(node.id, { params: { ...params, model: e.target.value } })}
              className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-cyan-500/50"
            >
              <option value="llama-3.3-70b-versatile">Llama 3.3 70B</option>
              <option value="llama-3.1-8b-instant">Llama 3.1 8B</option>
              <option value="mixtral-8x7b-32768">Mixtral 8x7B</option>
            </select>
            <textarea
              value={params?.prompt || ""}
              onChange={(e) => updateNodeData(node.id, { params: { ...params, prompt: e.target.value } })}
              className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-cyan-500/50 resize-none"
              rows={4}
              placeholder="System prompt..."
            />
          </div>
        );
      case "delay":
        return (
          <div>
            <label className="block text-xs text-white/50 mb-1">Duration (seconds)</label>
            <input
              type="number"
              value={params?.seconds || 1}
              onChange={(e) => updateNodeData(node.id, { params: { ...params, seconds: parseInt(e.target.value) } })}
              className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-cyan-500/50"
              min={1}
              max={300}
            />
          </div>
        );
      case "shell_command":
        return (
          <textarea
            value={params?.command || ""}
            onChange={(e) => updateNodeData(node.id, { params: { ...params, command: e.target.value } })}
            className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-2 text-sm text-white font-mono focus:outline-none focus:border-cyan-500/50 resize-none"
            rows={4}
            placeholder="Get-Process | Select-Object -First 5"
          />
        );
      case "python_code":
        return (
          <textarea
            value={params?.script || ""}
            onChange={(e) => updateNodeData(node.id, { params: { ...params, script: e.target.value } })}
            className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-2 text-sm text-yellow-400 font-mono focus:outline-none focus:border-yellow-500/50 resize-none"
            rows={6}
            placeholder="print('Hello, World!')"
          />
        );
      default:
        return (
          <p className="text-xs text-white/30 italic">No additional configuration</p>
        );
    }
  };

  return (
    <div className="h-screen flex flex-col bg-[#050510]">
      <style>{`
        @keyframes scan {
          0% { top: -10%; }
          100% { top: 110%; }
        }
        .animate-scan {
          animation: scan 1.2s ease-in-out infinite;
        }
        ::-webkit-scrollbar {
          width: 6px;
          height: 6px;
        }
        ::-webkit-scrollbar-track {
          background: transparent;
        }
        ::-webkit-scrollbar-thumb {
          background: rgba(0, 212, 255, 0.15);
          border-radius: 3px;
        }
        ::-webkit-scrollbar-thumb:hover {
          background: rgba(0, 212, 255, 0.3);
        }
      `}</style>

      {/* Top Bar */}
      <div className="h-[52px] bg-[#080818d9] backdrop-blur-xl border-b border-cyan-500/[0.06] flex items-center justify-between px-4">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <div className="w-2 h-2 rounded-full bg-cyan-400 animate-pulse" style={{ boxShadow: "0 0 8px rgba(0, 212, 255, 0.8)" }} />
            <span className="text-[10px] uppercase tracking-[0.2em] text-white/30 font-mono">J.A.R.V.I.S.</span>
          </div>
          <div className="w-px h-4 bg-white/[0.06]" />
          
          {isEditingName ? (
            <input
              type="text"
              value={workflowName}
              onChange={(e) => setWorkflowName(e.target.value)}
              onBlur={() => setIsEditingName(false)}
              onKeyDown={(e) => e.key === "Enter" && setIsEditingName(false)}
              className="bg-transparent border-b border-cyan-400 text-sm text-white/85 px-1 py-0.5 focus:outline-none"
              autoFocus
            />
          ) : (
            <button
              onClick={() => setIsEditingName(true)}
              className="flex items-center gap-1 text-sm text-white/85 hover:text-white transition-colors"
            >
              {workflowName}
              <ChevronDown className="w-3 h-3 text-white/40" />
            </button>
          )}
          
          <div className="flex items-center gap-1 text-[10px] font-mono text-white/50">
            <span className="text-cyan-400/50">{nodes.length}</span>
            <span className="text-white/20">nodes</span>
            <span className="text-white/20 mx-1">�?�</span>
            <span className="text-cyan-400/50">{edges.length}</span>
            <span className="text-white/20">edges</span>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={resetWorkflow}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-white/60 hover:text-white hover:bg-white/[0.06] transition-colors"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <span className="text-xs">Reset</span>
          </button>
          <button
            onClick={saveWorkflow}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-white/60 hover:text-white hover:bg-white/[0.06] transition-colors"
          >
            <Edit className="w-3.5 h-3.5" />
            <span className="text-xs">Save</span>
          </button>
          <button
            onClick={isExecuting ? cancelExecution : executeWorkflow}
            disabled={nodes.length === 0}
            className="flex items-center gap-2 px-4 py-1.5 bg-gradient-to-r from-cyan-500 to-cyan-600 text-black text-xs font-medium rounded-lg disabled:opacity-50 disabled:cursor-not-allowed transition-all"
            style={{ boxShadow: "0 0 20px rgba(0, 212, 255, 0.3)" }}
          >
            {isExecuting ? (
              <>
                <div className="w-2 h-2 rounded-full bg-black animate-pulse" />
                <span className="font-mono">Cancel</span>
              </>
            ) : (
              <>
                <Play className="w-3 h-3" />
                <span>Execute</span>
              </>
            )}
          </button>
        </div>
      </div>

      {/* Main Content */}
      <div className="flex-1 flex overflow-hidden">
        {/* Left Sidebar */}
        <div className="w-[272px] bg-[#080818d9] backdrop-blur-xl border-r border-cyan-500/[0.06] flex flex-col">
          <div className="p-3 border-b border-white/[0.04]">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-sm font-medium text-cyan-400" style={{ textShadow: "0 0 10px rgba(0, 212, 255, 0.5)" }}>
                Actions
              </h2>
              <span className="text-[10px] text-white/40 font-mono">{BLOCK_TYPES.length} items</span>
            </div>
            
            <div className="relative mb-3">
              <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-white/30" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg pl-8 pr-3 py-2 text-xs text-white placeholder-white/30 focus:outline-none focus:border-cyan-500/30"
                placeholder="Search actions..."
              />
            </div>

            <div className="flex flex-wrap gap-1">
              {categories.map((cat) => (
                <button
                  key={cat}
                  onClick={() => setCategoryFilter(cat)}
                  className={`px-2 py-1 text-[10px] rounded-full transition-colors ${
                    categoryFilter === cat
                      ? "bg-cyan-500/12 text-cyan-400 border border-cyan-500/30"
                      : "text-white/35 border border-transparent hover:text-white/60"
                  }`}
                >
                  {cat}
                </button>
              ))}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-2 space-y-1">
            {filteredBlocks.map((block) => {
              const IconComponent = iconMap[block.icon] || Activity;
              return (
                <div
                  key={block.type}
                  draggable
                  onDragStart={(e) => handleDragStart(e, block.type)}
                  className="flex items-center gap-3 p-2.5 rounded-lg cursor-grab hover:bg-cyan-500/[0.04] transition-all hover:translate-x-0.5 group"
                >
                  <div
                    className="w-8 h-8 rounded-lg flex items-center justify-center transition-transform group-hover:scale-105"
                    style={{ backgroundColor: `${block.color}20`, boxShadow: `0 0 8px ${block.color}30` }}
                  >
                    <IconComponent className="w-4 h-4" style={{ color: block.color }} />
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="text-[13px] text-white/85">{block.label}</div>
                    <div className="text-[11px] text-white/30">{block.category}</div>
                  </div>
                  <div className="opacity-0 group-hover:opacity-100 transition-opacity">
                    <div className="grid grid-cols-2 gap-0.5">
                      <div className="w-0.5 h-0.5 rounded-full bg-white/15" />
                      <div className="w-0.5 h-0.5 rounded-full bg-white/15" />
                      <div className="w-0.5 h-0.5 rounded-full bg-white/15" />
                      <div className="w-0.5 h-0.5 rounded-full bg-white/15" />
                      <div className="w-0.5 h-0.5 rounded-full bg-white/15" />
                      <div className="w-0.5 h-0.5 rounded-full bg-white/15" />
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Canvas */}
        <div className="flex-1 relative" style={{ background: "radial-gradient(ellipse at center, #0a0a15 0%, #050510 100%)" }}>
          <div className="absolute inset-0 opacity-[0.04]" style={{ 
            backgroundImage: "linear-gradient(rgba(0,212,255,0.3) 1px, transparent 1px), linear-gradient(90deg, rgba(0,212,255,0.3) 1px, transparent 1px)",
            backgroundSize: "60px 60px",
            animation: "gridPulse 4s ease-in-out infinite"
          }} />
          
          <ReactFlow
            nodes={nodes}
            edges={edges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onConnect={onConnect}
            onDrop={onDrop}
            onDragOver={onDragOver}
            onNodeClick={onNodeClick}
            nodeTypes={nodeTypes}
            edgeTypes={edgeTypes}
            fitView
            className="bg-transparent"
            defaultEdgeOptions={{ type: "glow" }}
          >
            <Background color="rgba(0, 212, 255, 0.04)" gap={40} size={1} />
            <Controls className="!bg-[#080818] !border-white/10 !rounded-xl" />
            <MiniMap
              className="!bg-[#080818] !border-white/10 !rounded-lg"
              nodeColor={(node) => BLOCK_TYPES.find((b) => b.type === node.data?.type)?.color || "#00D4FF"}
              maskColor="rgba(5, 5, 16, 0.75)"
            />
          </ReactFlow>

          {nodes.length === 0 && (
            <div className="absolute inset-0 flex items-center justify-center pointer-events-none z-10">
              <motion.div
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                className="text-center"
              >
                <div className="w-20 h-20 rounded-2xl border-2 border-dashed border-cyan-500/20 flex items-center justify-center mx-auto mb-4">
                  <Zap className="w-10 h-10 text-cyan-400/20" />
                </div>
                <h3 className="text-white/40 font-medium mb-1">Start building your workflow</h3>
                <p className="text-white/20 text-sm">Drag actions from the sidebar</p>
              </motion.div>
            </div>
          )}
        </div>

        {/* Right Config Panel */}
        <div className="w-[300px] bg-[#080818d9] backdrop-blur-xl border-l border-cyan-500/[0.06] flex flex-col overflow-hidden">
          <div className="p-4 flex-1 overflow-y-auto">
            {renderConfigPanel()}
          </div>
        </div>
      </div>

      {/* Bottom Terminal */}
      <div className={`bg-[#050510f2] border-t border-cyan-500/06 transition-all duration-300 ${terminalExpanded ? "h-[176px]" : "h-10"}`}>
        <div
          className="h-10 flex items-center justify-between px-4 cursor-pointer"
          onClick={() => setTerminalExpanded(!terminalExpanded)}
        >
          <div className="flex items-center gap-2">
            <TerminalSquareIcon className="w-4 h-4 text-cyan-400" style={{ filter: "drop-shadow(0 0 4px rgba(0, 212, 255, 0.5))" }} />
            <span className="text-[11px] uppercase tracking-widest text-cyan-400 font-mono" style={{ textShadow: "0 0 10px rgba(0, 212, 255, 0.5)" }}>
              Console
            </span>
            <span className="text-[10px] text-white/20 font-mono">[{logs.length}]</span>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={(e) => { e.stopPropagation(); setLogs([]); }}
              className="p-1 rounded hover:bg-white/[0.06] text-white/40 hover:text-red-400 transition-colors"
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
            <ChevronDown className={`w-4 h-4 text-white/40 transition-transform ${terminalExpanded ? "rotate-180" : ""}`} />
          </div>
        </div>

        <AnimatePresence>
          {terminalExpanded && (
            <motion.div
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: "calc(100% - 40px)", opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              className="overflow-hidden"
            >
              <div className="h-full overflow-y-auto px-4 pb-4">
                <div className="bg-[#03030c99] rounded-lg p-2 h-full font-mono text-[11px] space-y-0.5">
                  {logs.map((log) => (
                    <div key={log.id} className="flex items-start gap-2">
                      <span className="text-white/15 w-14 flex-shrink-0">
                        {log.timestamp.toLocaleTimeString()}
                      </span>
                      <span
                        className={`w-12 text-center flex-shrink-0 ${
                          log.type === "SYS" ? "text-cyan-400/70" :
                          log.type === "INF" ? "text-white/60" :
                          log.type === "OK" ? "text-teal-400/70" :
                          "text-red-400/70"
                        }`}
                      >
                        {log.type}
                      </span>
                      <span className={log.type === "ERR" ? "text-red-400" : "text-white/70"}>
                        {log.message}
                      </span>
                    </div>
                  ))}
                  <div className="flex items-center gap-1 mt-1">
                    <div className="w-1.5 h-3 bg-cyan-400 animate-pulse" style={{ filter: "drop-shadow(0 0 4px rgba(0, 212, 255, 0.8))" }} />
                  </div>
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}

export function WorkflowBuilder({ workflowId }: WorkflowBuilderProps) {
  return (
    <ReactFlowProvider>
      <WorkflowBuilderInner workflowId={workflowId} />
    </ReactFlowProvider>
  );
}






