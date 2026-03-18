import React, { useState, useEffect } from "react";
import {
  DollarSign,
  TrendingUp,
  TrendingDown,
  AlertTriangle,
  Plus,
  Trash2,
  Target,
  PieChart,
  Calendar,
  Wallet,
  ArrowUpRight,
  ArrowDownRight,
  X,
} from "lucide-react";
import { motion, AnimatePresence } from "motion/react";
import { GlassCard } from "../components/GlassCard";
import {
  finance,
  type Expense,
  type Budget,
  type MonthlyBreakdown,
  type SpendingAlert,
  type TrendMonth,
} from "@/lib/api";

const CATEGORY_COLORS: Record<string, string> = {
  Groceries: "#10B981",
  Dining: "#F59E0B",
  Transportation: "#3B82F6",
  Utilities: "#8B5CF6",
  Entertainment: "#EC4899",
  Shopping: "#F97316",
  Healthcare: "#EF4444",
  Housing: "#6366F1",
  Subscriptions: "#14B8A6",
  Other: "#6B7280",
};

function formatCurrency(amount: number): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  }).format(amount);
}

function getCurrentMonth(): string {
  return new Date().toISOString().slice(0, 7);
}

export function Finance() {
  const [expenses, setExpenses] = useState<Expense[]>([]);
  const [budgets, setBudgets] = useState<Budget[]>([]);
  const [breakdown, setBreakdown] = useState<MonthlyBreakdown | null>(null);
  const [alerts, setAlerts] = useState<SpendingAlert[]>([]);
  const [trends, setTrends] = useState<TrendMonth[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [month, setMonth] = useState(getCurrentMonth());
  const [loading, setLoading] = useState(true);
  const [expenseInput, setExpenseInput] = useState("");
  const [showBudgetModal, setShowBudgetModal] = useState(false);
  const [newBudget, setNewBudget] = useState({ category: "", amount: 0, alertThreshold: 0.8 });

  const loadData = async () => {
    setLoading(true);
    try {
      const [expData, budData, breakData, alertData, trendData, catData] = await Promise.all([
        finance.listExpenses(month),
        finance.listBudgets(month),
        finance.getBreakdown(month),
        finance.getAlerts(month),
        finance.getTrends(6),
        finance.getCategories(),
      ]);
      setExpenses(expData);
      setBudgets(budData);
      setBreakdown(breakData);
      setAlerts(alertData);
      setTrends(trendData);
      setCategories(catData);
    } catch (err) {
      console.error("Failed to load finance data:", err);
    }
    setLoading(false);
  };

  useEffect(() => {
    loadData();
  }, [month]);

  const handleAddExpense = async () => {
    if (!expenseInput.trim()) return;
    try {
      await finance.addExpense(expenseInput);
      setExpenseInput("");
      loadData();
    } catch (err) {
      console.error("Failed to add expense:", err);
    }
  };

  const handleDeleteExpense = async (id: string) => {
    try {
      await finance.deleteExpense(id);
      loadData();
    } catch (err) {
      console.error("Failed to delete expense:", err);
    }
  };

  const handleSetBudget = async () => {
    if (!newBudget.category || newBudget.amount <= 0) return;
    try {
      await finance.setBudget(newBudget.category, newBudget.amount, month, newBudget.alertThreshold);
      setShowBudgetModal(false);
      setNewBudget({ category: "", amount: 0, alertThreshold: 0.8 });
      loadData();
    } catch (err) {
      console.error("Failed to set budget:", err);
    }
  };

  const totalSpent = breakdown?.total || 0;
  const totalBudget = budgets.reduce((sum, b) => sum + b.amount, 0);
  const budgetPercent = totalBudget > 0 ? (totalSpent / totalBudget) * 100 : 0;

  return (
    <div className="jarvis-page h-full overflow-auto">
      <div className="jarvis-page-header">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-[1.1rem] border shadow-[var(--app-shadow-sm)]" style={{ borderColor: "color-mix(in srgb, #10b981 18%, var(--app-border))", background: "color-mix(in srgb, #10b981 14%, var(--app-surface-strong))" }}>
            <Wallet className="w-5 h-5 text-white" />
          </div>
          <div>
            <p className="jarvis-page-kicker">Money</p>
            <h1 className="jarvis-page-title">Finance Tracker</h1>
            <p className="jarvis-page-subtitle">Track expenses, budget pressure, and spending patterns without the dashboard noise.</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Calendar className="w-4 h-4 text-[color:var(--app-text-faint)]" />
          <input
            type="month"
            value={month}
            onChange={(e) => setMonth(e.target.value)}
            className="jarvis-input rounded-full px-3 py-2 text-sm"
          />
        </div>
      </div>

      {/* Alerts */}
      <AnimatePresence>
        {alerts.length > 0 && (
          <motion.div
            initial={{ opacity: 0, y: -10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            className="space-y-2"
          >
            {alerts.map((alert, i) => (
              <div
                key={i}
                className="flex items-center gap-3 rounded-[1.15rem] border p-3"
                style={{ background: "color-mix(in srgb, var(--app-warning) 12%, var(--app-surface-strong))", borderColor: "color-mix(in srgb, var(--app-warning) 24%, var(--app-border))" }}
              >
                <AlertTriangle className="w-4 h-4 text-amber-400 flex-shrink-0" />
                <span className="text-sm" style={{ color: "var(--app-warning)" }}>{alert.message}</span>
              </div>
            ))}
          </motion.div>
        )}
      </AnimatePresence>

      {/* Summary Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <GlassCard className="p-4">
          <div className="flex items-center gap-2 mb-2">
            <ArrowUpRight className="w-4 h-4 text-emerald-400" />
            <span className="text-xs uppercase tracking-wider text-[color:var(--app-text-faint)]">This Month</span>
          </div>
          <p className="text-2xl font-semibold">{formatCurrency(totalSpent)}</p>
          <p className="mt-1 text-xs text-[color:var(--app-text-soft)]">{expenses.length} expenses</p>
        </GlassCard>

        <GlassCard className="p-4">
          <div className="flex items-center gap-2 mb-2">
            <Target className="w-4 h-4 text-blue-400" />
            <span className="text-xs uppercase tracking-wider text-[color:var(--app-text-faint)]">Total Budget</span>
          </div>
          <p className="text-2xl font-semibold">{formatCurrency(totalBudget)}</p>
          <p className="mt-1 text-xs text-[color:var(--app-text-soft)]">{budgets.length} categories</p>
        </GlassCard>

        <GlassCard className="p-4">
          <div className="flex items-center gap-2 mb-2">
            {budgetPercent > 80 ? (
              <AlertTriangle className="w-4 h-4 text-amber-400" />
            ) : budgetPercent > 50 ? (
              <TrendingUp className="w-4 h-4 text-yellow-400" />
            ) : (
              <TrendingDown className="w-4 h-4 text-emerald-400" />
            )}
            <span className="text-xs uppercase tracking-wider text-[color:var(--app-text-faint)]">Budget Used</span>
          </div>
          <p className="text-2xl font-semibold">{budgetPercent.toFixed(0)}%</p>
          <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-[color:var(--app-surface-quiet)]">
            <div
              className={`h-full rounded-full transition-all ${
                budgetPercent > 80 ? "bg-amber-500" : budgetPercent > 50 ? "bg-yellow-500" : "bg-emerald-500"
              }`}
              style={{ width: `${Math.min(budgetPercent, 100)}%` }}
            />
          </div>
        </GlassCard>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Expense Entry */}
        <GlassCard className="p-4">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <Plus className="w-4 h-4 text-emerald-400" />
              <span className="text-sm font-medium text-[color:var(--app-text)]">Add Expense</span>
            </div>
          </div>
          <div className="flex gap-2">
            <input
              type="text"
              value={expenseInput}
              onChange={(e) => setExpenseInput(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleAddExpense()}
              placeholder='e.g., "spent $50 on groceries yesterday"'
              className="jarvis-input flex-1 rounded-[1rem] px-3 py-2 text-sm"
            />
            <button
              onClick={handleAddExpense}
              className="jarvis-button-primary rounded-[1rem] px-4 py-2 text-sm"
            >
              Add
            </button>
          </div>
          <p className="mt-2 text-xs text-[color:var(--app-text-soft)]">Natural language parsing supported</p>

          <div className="mt-4 space-y-2 max-h-48 overflow-auto">
            {expenses.slice(0, 10).map((expense) => (
              <div
                key={expense.id}
                className="flex items-center justify-between p-2 rounded-lg hover:bg-white/[0.02] group"
              >
                <div className="flex items-center gap-2">
                  <div
                    className="w-2 h-2 rounded-full"
                    style={{ backgroundColor: CATEGORY_COLORS[expense.category] || CATEGORY_COLORS.Other }}
                  />
                  <div>
                    <p className="text-sm text-white/70">{expense.description || expense.category}</p>
                    <p className="text-xs text-white/30">{expense.date}</p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-sm font-medium">{formatCurrency(expense.amount)}</span>
                  <button
                    onClick={() => handleDeleteExpense(expense.id)}
                    className="p-1 rounded opacity-0 group-hover:opacity-100 hover:bg-red-500/20 text-red-400 transition-all"
                  >
                    <Trash2 className="w-3 h-3" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </GlassCard>

        {/* Budget Management */}
        <GlassCard className="p-4">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <Target className="w-4 h-4 text-blue-400" />
              <span className="text-sm font-medium">Budgets</span>
            </div>
            <button
              onClick={() => setShowBudgetModal(true)}
              className="text-xs text-blue-400 hover:text-blue-300"
            >
              + Set Budget
            </button>
          </div>

          {budgets.length === 0 ? (
            <p className="text-sm text-white/30 text-center py-8">No budgets set for this month</p>
          ) : (
            <div className="space-y-3">
              {budgets.map((budget) => {
                const status = breakdown?.budget_status?.[budget.category];
                const percent = status?.percent_used || 0;
                return (
                  <div key={budget.id} className="space-y-1">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <div
                          className="w-2 h-2 rounded-full"
                          style={{ backgroundColor: CATEGORY_COLORS[budget.category] || CATEGORY_COLORS.Other }}
                        />
                        <span className="text-sm">{budget.category}</span>
                      </div>
                      <span className="text-xs text-white/40">
                        {formatCurrency(status?.spent || 0)} / {formatCurrency(budget.amount)}
                      </span>
                    </div>
                    <div className="h-1.5 bg-white/[0.06] rounded-full overflow-hidden">
                      <div
                        className={`h-full rounded-full ${
                          percent >= 100 ? "bg-red-500" : percent >= 80 ? "bg-amber-500" : "bg-blue-500"
                        }`}
                        style={{ width: `${Math.min(percent, 100)}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </GlassCard>
      </div>

      {/* Spending by Category */}
      <GlassCard className="p-4">
        <div className="flex items-center gap-2 mb-4">
          <PieChart className="w-4 h-4 text-purple-400" />
          <span className="text-sm font-medium">Spending by Category</span>
        </div>
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          {Object.entries(breakdown?.by_category || {}).map(([category, amount]) => (
            <div
              key={category}
              className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.04]"
            >
              <div className="flex items-center gap-2 mb-1">
                <div
                  className="w-2 h-2 rounded-full"
                  style={{ backgroundColor: CATEGORY_COLORS[category] || CATEGORY_COLORS.Other }}
                />
                <span className="text-xs text-white/50 truncate">{category}</span>
              </div>
              <p className="text-lg font-semibold">{formatCurrency(amount)}</p>
            </div>
          ))}
        </div>
      </GlassCard>

      {/* Spending Trends */}
      <GlassCard className="p-4">
        <div className="flex items-center gap-2 mb-4">
          <TrendingUp className="w-4 h-4 text-cyan-400" />
          <span className="text-sm font-medium">Spending Trends</span>
        </div>
        <div className="flex items-end gap-2 h-32">
          {trends.map((trend, i) => {
            const maxTotal = Math.max(...trends.map((t) => t.total), 1);
            const height = (trend.total / maxTotal) * 100;
            return (
              <div key={trend.month} className="flex-1 flex flex-col items-center gap-1">
                <span className="text-xs text-white/40">{formatCurrency(trend.total)}</span>
                <div
                  className="w-full bg-gradient-to-t from-cyan-500/30 to-cyan-500/10 rounded-t"
                  style={{ height: `${height}%`, minHeight: "4px" }}
                />
                <span className="text-[10px] text-white/30">{trend.month.slice(5)}</span>
              </div>
            );
          })}
        </div>
      </GlassCard>

      {/* Budget Modal */}
      <AnimatePresence>
        {showBudgetModal && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center z-50"
            onClick={() => setShowBudgetModal(false)}
          >
            <motion.div
              initial={{ scale: 0.95, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.95, opacity: 0 }}
              className="bg-[#0A0A0F] border border-white/[0.1] rounded-2xl p-6 w-full max-w-md"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-lg font-semibold">Set Budget</h3>
                <button onClick={() => setShowBudgetModal(false)} className="p-1 hover:bg-white/[0.05] rounded">
                  <X className="w-4 h-4" />
                </button>
              </div>

              <div className="space-y-4">
                <div>
                  <label className="text-xs text-white/40 uppercase tracking-wider">Category</label>
                  <select
                    value={newBudget.category}
                    onChange={(e) => setNewBudget({ ...newBudget, category: e.target.value })}
                    className="w-full mt-1 bg-white/[0.04] border border-white/[0.06] rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500/50"
                  >
                    <option value="">Select category</option>
                    {categories.map((cat) => (
                      <option key={cat} value={cat}>
                        {cat}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="text-xs text-white/40 uppercase tracking-wider">Monthly Budget</label>
                  <div className="mt-1 relative">
                    <DollarSign className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-white/30" />
                    <input
                      type="number"
                      value={newBudget.amount || ""}
                      onChange={(e) => setNewBudget({ ...newBudget, amount: parseFloat(e.target.value) || 0 })}
                      className="w-full bg-white/[0.04] border border-white/[0.06] rounded-lg pl-9 pr-3 py-2 text-sm focus:outline-none focus:border-blue-500/50"
                      placeholder="0.00"
                    />
                  </div>
                </div>

                <div>
                  <label className="text-xs text-white/40 uppercase tracking-wider">
                    Alert Threshold: {(newBudget.alertThreshold * 100).toFixed(0)}%
                  </label>
                  <input
                    type="range"
                    min="0.5"
                    max="1"
                    step="0.05"
                    value={newBudget.alertThreshold}
                    onChange={(e) => setNewBudget({ ...newBudget, alertThreshold: parseFloat(e.target.value) })}
                    className="w-full mt-2"
                  />
                </div>

                <button
                  onClick={handleSetBudget}
                  className="w-full py-2 bg-blue-500 hover:bg-blue-600 rounded-lg font-medium transition-colors"
                >
                  Set Budget
                </button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
