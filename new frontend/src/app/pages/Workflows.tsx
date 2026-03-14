import React, { useState, useEffect } from "react";
import { useNavigate } from "react-router";
import { motion, AnimatePresence } from "motion/react";
import { GlassCard } from "../components/GlassCard";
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
  ChevronRight,
  ChevronDown,
  RefreshCw,
  Eye,
  Pause,
  LayoutGrid,
  Brain,
  Sparkles,
} from "lucide-react";
import * as api from "@/lib/api";

const actionIcons: Record<string, React.ReactNode> = {
  log: <Terminal className="w-4 h-4" />,
  notification: <Bell className="w-4 h-4" />,
  webhook: <Globe className="w-4 h-4" />,
  email: <Mail className="w-4 h-4" />,
  llm: <Code className="w-4 h-4" />,
  delay: <Timer className="w-4 h-4" />,
  run_skill: <Zap className="w-4 h-4" />,
  reminder: <Bell className="w-4 h-4" />,
  browser_scrape: <Globe className="w-4 h-4" />,
  browser_navigate: <Globe className="w-4 h-4" />,
  screenshot: <FileText className="w-4 h-4" />,
  default: <Activity className="w-4 h-4" />,
};

const actionColors: Record<string, string> = {
  log: "from-blue-500/20 to-blue-600/10 border-blue-500/30",
  notification: "from-purple-500/20 to-purple-600/10 border-purple-500/30",
  webhook: "from-green-500/20 to-green-600/10 border-green-500/30",
  email: "from-orange-500/20 to-orange-600/10 border-orange-500/30",
  llm: "from-pink-500/20 to-pink-600/10 border-pink-500/30",
  delay: "from-yellow-500/20 to-yellow-600/10 border-yellow-500/30",
  run_skill: "from-cyan-500/20 to-cyan-600/10 border-cyan-500/30",
  reminder: "from-red-500/20 to-red-600/10 border-red-500/30",
  browser_scrape: "from-emerald-500/20 to-emerald-600/10 border-emerald-500/30",
  browser_navigate: "from-indigo-500/20 to-indigo-600/10 border-indigo-500/30",
  screenshot: "from-teal-500/20 to-teal-600/10 border-teal-500/30",
  default: "from-gray-500/20 to-gray-600/10 border-gray-500/30",
};

interface WorkflowCardProps {
  workflow: api.Workflow;
  onExecute: (id: string) => void;
  onEdit: (workflow: api.Workflow) => void;
  onDelete: (id: string) => void;
  onViewExecutions: (workflow: api.Workflow) => void;
  onOpenBuilder: (workflowId: string) => void;
}

function WorkflowCard({ workflow, onExecute, onEdit, onDelete, onViewExecutions, onOpenBuilder }: WorkflowCardProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [expanded, setExpanded] = useState(false);

  const statusIcon = !workflow.enabled ? (
    <Pause className="w-4 h-4 text-gray-500" />
  ) : workflow.error_count > 0 && workflow.error_count > workflow.execution_count / 2 ? (
    <AlertCircle className="w-4 h-4 text-red-400" />
  ) : (
    <CheckCircle className="w-4 h-4 text-green-400" />
  );

  const successRate = workflow.execution_count > 0 
    ? Math.round(((workflow.execution_count - workflow.error_count) / workflow.execution_count) * 100)
    : 100;

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -10 }}
    >
      <GlassCard className="overflow-hidden">
        <div className="p-4">
          <div className="flex items-start justify-between">
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-3">
                <div className={`p-2 rounded-lg bg-gradient-to-br ${
                  workflow.enabled 
                    ? "from-[#7C6AEF]/20 to-[#7C6AEF]/5 border border-[#7C6AEF]/30"
                    : "from-gray-500/20 to-gray-600/10 border border-gray-500/30"
                }`}>
                  <Zap className={`w-5 h-5 ${workflow.enabled ? "text-[#7C6AEF]" : "text-gray-500"}`} />
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    {statusIcon}
                    <h3 className="text-base font-medium text-white">{workflow.name}</h3>
                  </div>
                  {workflow.description && (
                    <p className="text-xs text-white/50 mt-1">{workflow.description}</p>
                  )}
                </div>
              </div>
              
              <div className="flex items-center gap-6 mt-4">
                <div className="flex items-center gap-2">
                  <div className="px-2 py-1 rounded-md bg-white/[0.03] border border-white/[0.06]">
                    <span className="text-xs text-white/60 font-medium">{workflow.steps.length}</span>
                  </div>
                  <span className="text-xs text-white/40">steps</span>
                </div>
                <div className="flex items-center gap-2">
                  <div className="px-2 py-1 rounded-md bg-white/[0.03] border border-white/[0.06]">
                    <span className="text-xs text-white/60 font-medium">{workflow.execution_count}</span>
                  </div>
                  <span className="text-xs text-white/40">runs</span>
                </div>
                <div className="flex items-center gap-2">
                  <div className={`px-2 py-1 rounded-md border ${
                    successRate >= 80 ? "bg-green-500/10 border-green-500/30" :
                    successRate >= 50 ? "bg-yellow-500/10 border-yellow-500/30" :
                    "bg-red-500/10 border-red-500/30"
                  }`}>
                    <span className={`text-xs font-medium ${
                      successRate >= 80 ? "text-green-400" :
                      successRate >= 50 ? "text-yellow-400" :
                      "text-red-400"
                    }`}>{successRate}%</span>
                  </div>
                  <span className="text-xs text-white/40">success</span>
                </div>
                {workflow.last_executed && (
                  <div className="flex items-center gap-2">
                    <Clock className="w-3 h-3 text-white/40" />
                    <span className="text-xs text-white/40">
                      {new Date(workflow.last_executed).toLocaleDateString()}
                    </span>
                  </div>
                )}
              </div>

              {workflow.tags.length > 0 && (
                <div className="flex flex-wrap gap-1.5 mt-3">
                  {workflow.tags.map((tag) => (
                    <span
                      key={tag}
                      className="px-2 py-0.5 text-[10px] rounded-full bg-[#7C6AEF]/10 text-[#7C6AEF] border border-[#7C6AEF]/20"
                    >
                      {tag}
                    </span>
                  ))}
                </div>
              )}
            </div>
            
            <div className="flex items-center gap-1 ml-4">
              <button
                onClick={() => onViewExecutions(workflow)}
                className="p-2 rounded-lg hover:bg-white/[0.06] text-white/60 hover:text-white transition-colors"
                title="View Executions"
              >
                <Eye className="w-4 h-4" />
              </button>
              <button
                onClick={() => onExecute(workflow.id)}
                disabled={!workflow.enabled}
                className="p-2 rounded-lg hover:bg-green-500/10 text-white/60 hover:text-green-400 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
                title="Execute"
              >
                <Play className="w-4 h-4" />
              </button>
              <button
                onClick={() => onOpenBuilder(workflow.id)}
                className="p-2 rounded-lg hover:bg-cyan-500/10 text-white/60 hover:text-cyan-400 transition-colors"
                title="Visual Builder"
              >
                <LayoutGrid className="w-4 h-4" />
              </button>
              <button
                onClick={() => onEdit(workflow)}
                className="p-2 rounded-lg hover:bg-white/[0.06] text-white/60 hover:text-blue-400 transition-colors"
                title="Edit"
              >
                <Edit className="w-4 h-4" />
              </button>
              <div className="relative">
                <button
                  onClick={() => setMenuOpen(!menuOpen)}
                  className="p-2 rounded-lg hover:bg-white/[0.06] text-white/60 transition-colors"
                >
                  <MoreVertical className="w-4 h-4" />
                </button>
                <AnimatePresence>
                  {menuOpen && (
                    <motion.div
                      initial={{ opacity: 0, scale: 0.95 }}
                      animate={{ opacity: 1, scale: 1 }}
                      exit={{ opacity: 0, scale: 0.95 }}
                      className="absolute right-0 top-full mt-1 w-36 bg-[#0A0A0F] border border-white/[0.06] rounded-lg shadow-xl overflow-hidden z-50"
                    >
                      <button
                        onClick={() => {
                          onDelete(workflow.id);
                          setMenuOpen(false);
                        }}
                        className="w-full px-3 py-2 text-left text-xs text-red-400 hover:bg-white/[0.05] flex items-center gap-2"
                      >
                        <Trash2 className="w-3 h-3" />
                        Delete
                      </button>
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>
            </div>
          </div>

          <button
            onClick={() => setExpanded(!expanded)}
            className="w-full mt-3 pt-3 border-t border-white/[0.06] flex items-center justify-center gap-1 text-xs text-white/40 hover:text-white/60 transition-colors"
          >
            {expanded ? (
              <>Hide steps <ChevronDown className="w-3 h-3" /></>
            ) : (
              <>Show {workflow.steps.length} steps <ChevronRight className="w-3 h-3" /></>
            )}
          </button>

          <AnimatePresence>
            {expanded && (
              <motion.div
                initial={{ height: 0, opacity: 0 }}
                animate={{ height: "auto", opacity: 1 }}
                exit={{ height: 0, opacity: 0 }}
                className="overflow-hidden"
              >
                <div className="pt-3 space-y-2">
                  {workflow.steps.map((step, index) => {
                    const colorClass = actionColors[step.action?.type] || actionColors.default;
                    return (
                      <div key={step.id} className="flex items-center gap-2">
                        <div className={`flex-shrink-0 w-6 h-6 rounded-full bg-gradient-to-br ${colorClass} flex items-center justify-center`}>
                          <span className="text-[10px] font-medium text-white/80">{index + 1}</span>
                        </div>
                        <div className={`flex-1 px-3 py-2 rounded-lg bg-gradient-to-br ${colorClass} border`}>
                          <div className="flex items-center gap-2">
                            <span className="text-xs font-medium text-white/80">{step.name || step.id}</span>
                            <span className="text-[10px] text-white/40">{step.action?.type}</span>
                          </div>
                        </div>
                        {index < workflow.steps.length - 1 && (
                          <ArrowRight className="w-3 h-3 text-white/20 flex-shrink-0" />
                        )}
                      </div>
                    );
                  })}
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </GlassCard>
    </motion.div>
  );
}

interface Execution {
  id: string;
  status: string;
  started_at: string;
  finished_at?: string;
  steps_executed: number;
  steps_total: number;
  error_message?: string;
}

export function Workflows() {
  const navigate = useNavigate();
  const [workflows, setWorkflows] = useState<api.Workflow[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [editingWorkflow, setEditingWorkflow] = useState<api.Workflow | null>(null);
  const [selectedWorkflow, setSelectedWorkflow] = useState<api.Workflow | null>(null);
  const [executions, setExecutions] = useState<Execution[]>([]);
  const [showExecutions, setShowExecutions] = useState(false);
  const [executingId, setExecutingId] = useState<string | null>(null);
  const [formData, setFormData] = useState({
    name: "",
    description: "",
    enabled: true,
    tags: "",
  });
  const [showNLDialog, setShowNLDialog] = useState(false);
  const [nlDescription, setNlDescription] = useState("");
  const [nlLoading, setNlLoading] = useState(false);

  useEffect(() => {
    loadWorkflows();
  }, []);

  const loadWorkflows = async () => {
    setLoading(true);
    try {
      const data = await api.workflows.list();
      setWorkflows(data.workflows || []);
    } catch (error) {
      console.error("Failed to load workflows:", error);
    } finally {
      setLoading(false);
    }
  };

  const loadExecutions = async (workflowId: string) => {
    try {
      const data = await api.workflows.getExecutions(workflowId);
      setExecutions(data.executions || []);
    } catch (error) {
      console.error("Failed to load executions:", error);
    }
  };

  const handleExecute = async (id: string) => {
    setExecutingId(id);
    try {
      await api.workflows.execute(id);
      loadWorkflows();
    } catch (error) {
      console.error("Failed to execute workflow:", error);
    } finally {
      setExecutingId(null);
    }
  };

  const handleEdit = (workflow: api.Workflow) => {
    setEditingWorkflow(workflow);
    setFormData({
      name: workflow.name,
      description: workflow.description || "",
      enabled: workflow.enabled,
      tags: workflow.tags.join(", "),
    });
    setShowForm(true);
  };

  const handleViewExecutions = (workflow: api.Workflow) => {
    setSelectedWorkflow(workflow);
    loadExecutions(workflow.id);
    setShowExecutions(true);
  };

  const handleDelete = async (id: string) => {
    if (!confirm("Are you sure you want to delete this workflow?")) return;
    try {
      await api.workflows.delete(id);
      loadWorkflows();
    } catch (error) {
      console.error("Failed to delete workflow:", error);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const workflowData = {
        name: formData.name,
        description: formData.description,
        enabled: formData.enabled,
        tags: formData.tags.split(",").map((t) => t.trim()).filter(Boolean),
      };

      if (editingWorkflow) {
        await api.workflows.update(editingWorkflow.id, workflowData);
      } else {
        const createPayload = {
          ...workflowData,
          steps: [
            {
              id: "step1",
              name: "Initial Step",
              action: { type: "log", params: { message: "Workflow created" } },
              next_steps: [],
            },
          ],
        };
        const created = await api.workflows.create(createPayload as any);

        setShowForm(false);
        setEditingWorkflow(null);
        setFormData({ name: "", description: "", enabled: true, tags: "" });
        await loadWorkflows();
        navigate(`/workflows/builder/${created.workflow.id}`);
        return;
      }

      setShowForm(false);
      setEditingWorkflow(null);
      setFormData({ name: "", description: "", enabled: true, tags: "" });
      loadWorkflows();
    } catch (error) {
      console.error("Failed to save workflow:", error);
    }
  };

  const handleNLSubmit = async () => {
    if (!nlDescription.trim()) return;
    setNlLoading(true);
    try {
      const result = await api.workflows.createFromNL(nlDescription);
      setShowNLDialog(false);
      setNlDescription("");
      loadWorkflows();
      // Navigate to visual builder with the new workflow
      if (result.workflow_id) {
        navigate(`/workflows/builder/${result.workflow_id}`);
      }
    } catch (error) {
      console.error("Failed to create workflow from NL:", error);
    } finally {
      setNlLoading(false);
    }
  };

  const openNewForm = () => {
    setEditingWorkflow(null);
    setFormData({ name: "", description: "", enabled: true, tags: "" });
    setShowForm(true);
  };

  const totalRuns = workflows.reduce((sum, w) => sum + w.execution_count, 0);
  const totalErrors = workflows.reduce((sum, w) => sum + w.error_count, 0);
  const successRate = totalRuns > 0 ? Math.round(((totalRuns - totalErrors) / totalRuns) * 100) : 100;

  return (
    <div className="p-6 max-w-6xl mx-auto">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-xl font-semibold text-white">Workflows</h1>
          <p className="text-sm text-white/50 mt-1">
            Automate multi-step tasks with sequential workflows
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => navigate("/workflows/builder")}
            className="flex items-center gap-2 px-4 py-2 bg-gradient-to-r from-cyan-500 to-cyan-600 hover:from-cyan-600 hover:to-cyan-700 text-black text-sm rounded-lg transition-all shadow-lg shadow-cyan-500/20"
          >
            <LayoutGrid className="w-4 h-4" />
            Visual Builder
          </button>
          <button
            onClick={() => setShowNLDialog(true)}
            className="flex items-center gap-2 px-4 py-2 bg-gradient-to-r from-[#7C6AEF] to-[#6B5AE8] hover:from-[#6B5AE8] hover:to-[#5A4BD8] text-white text-sm rounded-lg transition-all shadow-lg shadow-[#7C6AEF]/20"
          >
            <Sparkles className="w-4 h-4" />
            AI Create
          </button>
          <button
            onClick={openNewForm}
            className="flex items-center gap-2 px-4 py-2 bg-white/[0.06] hover:bg-white/[0.1] text-white/80 text-sm rounded-lg transition-colors border border-white/[0.06]"
          >
            <Plus className="w-4 h-4" />
            New Workflow
          </button>
        </div>
      </div>

      <div className="grid grid-cols-4 gap-4 mb-6">
        <GlassCard className="p-4">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-lg bg-[#7C6AEF]/20">
              <Zap className="w-5 h-5 text-[#7C6AEF]" />
            </div>
            <div>
              <p className="text-2xl font-semibold text-white">{workflows.length}</p>
              <p className="text-xs text-white/50">Total Workflows</p>
            </div>
          </div>
        </GlassCard>
        <GlassCard className="p-4">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-lg bg-green-500/20">
              <Play className="w-5 h-5 text-green-400" />
            </div>
            <div>
              <p className="text-2xl font-semibold text-white">{totalRuns}</p>
              <p className="text-xs text-white/50">Total Runs</p>
            </div>
          </div>
        </GlassCard>
        <GlassCard className="p-4">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-lg bg-blue-500/20">
              <Activity className="w-5 h-5 text-blue-400" />
            </div>
            <div>
              <p className="text-2xl font-semibold text-white">{successRate}%</p>
              <p className="text-xs text-white/50">Success Rate</p>
            </div>
          </div>
        </GlassCard>
        <GlassCard className="p-4">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-lg bg-red-500/20">
              <AlertCircle className="w-5 h-5 text-red-400" />
            </div>
            <div>
              <p className="text-2xl font-semibold text-white">{totalErrors}</p>
              <p className="text-xs text-white/50">Total Errors</p>
            </div>
          </div>
        </GlassCard>
      </div>

      {loading ? (
        <div className="flex items-center justify-center py-20">
          <div className="w-8 h-8 border-2 border-[#7C6AEF]/30 border-t-[#7C6AEF] rounded-full animate-spin" />
        </div>
      ) : workflows.length === 0 ? (
        <GlassCard className="p-12 text-center">
          <div className="w-16 h-16 mx-auto mb-4 rounded-full bg-gradient-to-br from-[#7C6AEF]/20 to-[#7C6AEF]/5 flex items-center justify-center">
            <Zap className="w-8 h-8 text-[#7C6AEF]" />
          </div>
          <h3 className="text-white font-medium mb-2">No workflows yet</h3>
          <p className="text-sm text-white/50 mb-6 max-w-sm mx-auto">
            Create your first workflow to automate multi-step tasks. Build powerful automations by chaining actions together.
          </p>
          <button
            onClick={openNewForm}
            className="inline-flex items-center gap-2 px-5 py-2.5 bg-gradient-to-r from-[#7C6AEF] to-[#6B5AE8] hover:from-[#6B5AE8] hover:to-[#5A4BD8] text-white text-sm rounded-lg transition-all shadow-lg shadow-[#7C6AEF]/20"
          >
            <Plus className="w-4 h-4" />
            Create Workflow
          </button>
        </GlassCard>
      ) : (
        <div className="space-y-3">
          <AnimatePresence>
            {workflows.map((workflow) => (
              <WorkflowCard
                key={workflow.id}
                workflow={workflow}
                onExecute={handleExecute}
                onEdit={handleEdit}
                onDelete={handleDelete}
                onViewExecutions={handleViewExecutions}
                onOpenBuilder={(workflowId) => navigate(`/workflows/builder/${workflowId}`)}
              />
            ))}
          </AnimatePresence>
        </div>
      )}

      <AnimatePresence>
        {showForm && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50 p-4"
            onClick={() => setShowForm(false)}
          >
            <motion.div
              initial={{ scale: 0.95, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.95, opacity: 0 }}
              className="w-full max-w-md bg-[#0A0A0F] border border-white/[0.06] rounded-xl shadow-2xl"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center justify-between p-4 border-b border-white/[0.06]">
                <h2 className="text-lg font-medium text-white">
                  {editingWorkflow ? "Edit Workflow" : "New Workflow"}
                </h2>
                <button
                  onClick={() => setShowForm(false)}
                  className="p-1 rounded hover:bg-white/[0.06] text-white/60"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>
              <form onSubmit={handleSubmit} className="p-4 space-y-4">
                <div>
                  <label className="block text-xs text-white/60 mb-1.5">Name</label>
                  <input
                    type="text"
                    value={formData.name}
                    onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                    className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-2.5 text-sm text-white focus:outline-none focus:border-[#7C6AEF]/50"
                    placeholder="My Workflow"
                    required
                  />
                </div>
                <div>
                  <label className="block text-xs text-white/60 mb-1.5">Description</label>
                  <textarea
                    value={formData.description}
                    onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                    className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-2.5 text-sm text-white focus:outline-none focus:border-[#7C6AEF]/50 resize-none"
                    rows={3}
                    placeholder="What does this workflow do?"
                  />
                </div>
                <div>
                  <label className="block text-xs text-white/60 mb-1.5">Tags</label>
                  <input
                    type="text"
                    value={formData.tags}
                    onChange={(e) => setFormData({ ...formData, tags: e.target.value })}
                    className="w-full bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-2.5 text-sm text-white focus:outline-none focus:border-[#7C6AEF]/50"
                    placeholder="automation, scraping, daily"
                  />
                </div>
                <div className="flex items-center justify-between py-2">
                  <span className="text-sm text-white/80">Enabled</span>
                  <button
                    type="button"
                    onClick={() => setFormData({ ...formData, enabled: !formData.enabled })}
                    className={`relative w-12 h-6 rounded-full transition-all duration-200 ${
                      formData.enabled ? "bg-[#7C6AEF]" : "bg-white/[0.1]"
                    }`}
                  >
                    <motion.div
                      animate={{ x: formData.enabled ? 26 : 4 }}
                      transition={{ duration: 0.2 }}
                      className="absolute top-1 w-4 h-4 rounded-full bg-white shadow-md"
                    />
                  </button>
                </div>
                <div className="flex gap-2 pt-2">
                  <button
                    type="button"
                    onClick={() => setShowForm(false)}
                    className="flex-1 px-4 py-2.5 bg-white/[0.06] hover:bg-white/[0.1] text-white/80 text-sm rounded-lg transition-colors"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="flex-1 px-4 py-2.5 bg-gradient-to-r from-[#7C6AEF] to-[#6B5AE8] hover:from-[#6B5AE8] hover:to-[#5A4BD8] text-white text-sm rounded-lg transition-all"
                  >
                    {editingWorkflow ? "Save Changes" : "Create"}
                  </button>
                </div>
              </form>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      <AnimatePresence>
        {showExecutions && selectedWorkflow && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50 p-4"
            onClick={() => setShowExecutions(false)}
          >
            <motion.div
              initial={{ scale: 0.95, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.95, opacity: 0 }}
              className="w-full max-w-2xl max-h-[80vh] bg-[#0A0A0F] border border-white/[0.06] rounded-xl shadow-2xl flex flex-col"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center justify-between p-4 border-b border-white/[0.06]">
                <div>
                  <h2 className="text-lg font-medium text-white">Execution History</h2>
                  <p className="text-xs text-white/50">{selectedWorkflow.name}</p>
                </div>
                <button
                  onClick={() => setShowExecutions(false)}
                  className="p-1 rounded hover:bg-white/[0.06] text-white/60"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>
              <div className="flex-1 overflow-y-auto p-4">
                {executions.length === 0 ? (
                  <div className="text-center py-8">
                    <Clock className="w-12 h-12 text-white/20 mx-auto mb-3" />
                    <p className="text-sm text-white/50">No executions yet</p>
                  </div>
                ) : (
                  <div className="space-y-2">
                    {executions.map((exec) => (
                      <div
                        key={exec.id}
                        className="p-3 rounded-lg bg-white/[0.02] border border-white/[0.06] flex items-center justify-between"
                      >
                        <div className="flex items-center gap-3">
                          {exec.status === "completed" ? (
                            <CheckCircle className="w-5 h-5 text-green-400" />
                          ) : exec.status === "failed" ? (
                            <XCircle className="w-5 h-5 text-red-400" />
                          ) : exec.status === "running" ? (
                            <RefreshCw className="w-5 h-5 text-blue-400 animate-spin" />
                          ) : (
                            <Clock className="w-5 h-5 text-yellow-400" />
                          )}
                          <div>
                            <p className="text-sm text-white/80">
                              {exec.steps_executed}/{exec.steps_total} steps
                            </p>
                            <p className="text-xs text-white/40">
                              {new Date(exec.started_at).toLocaleString()}
                            </p>
                          </div>
                        </div>
                        <span className={`px-2 py-1 rounded text-xs font-medium ${
                          exec.status === "completed" ? "bg-green-500/20 text-green-400" :
                          exec.status === "failed" ? "bg-red-500/20 text-red-400" :
                          exec.status === "running" ? "bg-blue-500/20 text-blue-400" :
                          "bg-yellow-500/20 text-yellow-400"
                        }`}>
                          {exec.status}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* AI Create Dialog */}
      <AnimatePresence>
        {showNLDialog && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50 p-4"
            onClick={() => setShowNLDialog(false)}
          >
            <motion.div
              initial={{ scale: 0.95, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.95, opacity: 0 }}
              className="w-full max-w-lg bg-[#0A0A0F] border border-white/[0.06] rounded-xl shadow-2xl"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center justify-between p-4 border-b border-white/[0.06]">
                <div className="flex items-center gap-3">
                  <div className="p-2 rounded-lg bg-gradient-to-r from-[#7C6AEF]/20 to-[#7C6AEF]/5">
                    <Sparkles className="w-5 h-5 text-[#7C6AEF]" />
                  </div>
                  <div>
                    <h2 className="text-lg font-medium text-white">AI Workflow Builder</h2>
                    <p className="text-xs text-white/50">Describe what you want in plain English</p>
                  </div>
                </div>
                <button
                  onClick={() => setShowNLDialog(false)}
                  className="p-1 rounded hover:bg-white/[0.06] text-white/60"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>
              <div className="p-4 space-y-4">
                <div>
                  <textarea
                    value={nlDescription}
                    onChange={(e) => setNlDescription(e.target.value)}
                    className="w-full h-32 bg-white/[0.03] border border-white/[0.06] rounded-lg px-4 py-3 text-sm text-white placeholder-white/30 focus:outline-none focus:border-[#7C6AEF]/50 resize-none"
                    placeholder="Example: Create a workflow that checks my email every morning at 8am, summarizes important emails using AI, and sends me a notification with the summary..."
                    autoFocus
                  />
                </div>
                <div className="flex items-center gap-2 p-3 rounded-lg bg-cyan-500/5 border border-cyan-500/10">
                  <Brain className="w-4 h-4 text-cyan-400" />
                  <span className="text-xs text-cyan-300/70">
                    AI will analyze your request and build the workflow automatically
                  </span>
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => setShowNLDialog(false)}
                    className="flex-1 px-4 py-2.5 bg-white/[0.06] hover:bg-white/[0.1] text-white/80 text-sm rounded-lg transition-colors"
                  >
                    Cancel
                  </button>
                  <button
                    onClick={handleNLSubmit}
                    disabled={nlLoading || nlDescription.trim().length < 10}
                    className="flex-1 flex items-center justify-center gap-2 px-4 py-2.5 bg-gradient-to-r from-[#7C6AEF] to-[#6B5AE8] hover:from-[#6B5AE8] hover:to-[#5A4BD8] text-white text-sm rounded-lg transition-all disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    {nlLoading ? (
                      <>
                        <RefreshCw className="w-4 h-4 animate-spin" />
                        Creating...
                      </>
                    ) : (
                      <>
                        <Sparkles className="w-4 h-4" />
                        Create Workflow
                      </>
                    )}
                  </button>
                </div>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}


