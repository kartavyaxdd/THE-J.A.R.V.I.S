import { useEffect, useState } from "react";
import { DollarSign, TrendingUp, CreditCard, PiggyBank, ArrowUpRight, ArrowDownRight } from "lucide-react";
import { GlassPanel } from "../components/jarvis/GlassPanel";
import { MetricCard } from "../components/jarvis/MetricCard";
import { formatCurrency, formatRelativeTime, isUnavailableError, jarvisApi, normalizeError, type FinanceBudgetRecord, type FinanceExpenseRecord } from "../lib/jarvis";

export function Finance() {
  const [transactions, setTransactions] = useState<FinanceExpenseRecord[]>([]);
  const [budgets, setBudgets] = useState<FinanceBudgetRecord[]>([]);
  const [alerts, setAlerts] = useState<any[]>([]);
  const [error, setError] = useState("");
  const [serviceUnavailable, setServiceUnavailable] = useState(false);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      const month = new Date().toISOString().slice(0, 7);
      try {
        setError("");
        const [expensesResponse, budgetsResponse, alertsResponse] = await Promise.allSettled([
          jarvisApi.financeExpenses(month),
          jarvisApi.financeBudgets(month),
          jarvisApi.financeAlerts(month),
        ]);
        if (cancelled) {
          return;
        }
        if (expensesResponse.status === "fulfilled") {
          setTransactions(expensesResponse.value || []);
        }
        if (budgetsResponse.status === "fulfilled") {
          setBudgets(budgetsResponse.value || []);
        }
        if (alertsResponse.status === "fulfilled") {
          setAlerts(alertsResponse.value || []);
        }
        const failures = [expensesResponse, budgetsResponse, alertsResponse].filter((result) => result.status === "rejected");
        if (failures.length) {
          const firstFailure = (failures[0] as PromiseRejectedResult).reason;
          if (isUnavailableError(firstFailure)) {
            setServiceUnavailable(true);
            setError("Finance tracker service is not available on the backend yet.");
          } else {
            setError(normalizeError(firstFailure));
          }
        } else {
          setServiceUnavailable(false);
        }
      } catch (loadError) {
        if (!cancelled) {
          setError(normalizeError(loadError));
        }
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, []);

  const totalIncome = transactions.filter((item) => item.amount > 0).reduce((sum, item) => sum + item.amount, 0);
  const totalSpend = transactions.filter((item) => item.amount < 0).reduce((sum, item) => sum + Math.abs(item.amount), 0);
  const savingsRate = totalIncome > 0 ? Math.round(((totalIncome - totalSpend) / totalIncome) * 100) : 0;

  return (
    <div className="px-4 pt-12 pb-4 space-y-4">
      <h2 className="text-white">Finance</h2>

      {error && <div className="text-[11px] text-[#ffb800]">{error}</div>}
      {serviceUnavailable && <div className="text-[11px] text-[#6b6b80]">The page will stay available, but live finance data depends on the optional finance backend module.</div>}

      <div className="grid grid-cols-2 gap-3">
        <MetricCard label="Budget Lines" value={String(budgets.length)} change={`${alerts.length} alerts`} changeType="neutral" icon={TrendingUp} glow="cyan" />
        <MetricCard label="Income" value={formatCurrency(totalIncome)} change={`${transactions.filter((item) => item.amount > 0).length} credits`} changeType="up" icon={DollarSign} glow="blue" />
        <MetricCard label="Spend" value={formatCurrency(totalSpend)} change={`${transactions.filter((item) => item.amount < 0).length} debits`} changeType="up" icon={CreditCard} glow="amber" />
        <MetricCard label="Savings" value={`${Math.max(0, savingsRate)}%`} change={`${Math.max(0, totalIncome - totalSpend).toFixed(2)} left`} changeType="up" icon={PiggyBank} glow="violet" />
      </div>

      <GlassPanel className="p-4">
        <div className="flex items-center justify-between mb-3">
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>Budgets</span>
          <span className="text-[10px] text-[#6b6b80]">Current Month</span>
        </div>
        <div className="space-y-3">
          {budgets.length === 0 && <div className="text-[11px] text-[#6b6b80]">No budgets stored for this month.</div>}
          {budgets.map((budget) => {
            const spent = transactions
              .filter((transaction) => transaction.category === budget.category && transaction.amount < 0)
              .reduce((sum, transaction) => sum + Math.abs(transaction.amount), 0);
            const pct = budget.amount > 0 ? Math.round((spent / budget.amount) * 100) : 0;
            return (
              <div key={budget.id}>
                <div className="flex justify-between mb-1">
                  <span className="text-[11px] text-[#a0a0b8]">{budget.category}</span>
                  <span className="text-[10px] text-[#6b6b80]">{formatCurrency(spent)}/{formatCurrency(budget.amount)}</span>
                </div>
                <div className="h-1.5 bg-[rgba(255,255,255,0.04)] rounded-full overflow-hidden">
                  <div className="h-full rounded-full" style={{ width: `${Math.min(pct, 100)}%`, backgroundColor: pct > 90 ? "#ff3b5c" : "#00d4ff" }} />
                </div>
                {pct > 90 && <span className="text-[9px] text-[#ff3b5c] mt-0.5 block">Alert: {pct}% used</span>}
              </div>
            );
          })}
        </div>
      </GlassPanel>

      <GlassPanel className="p-0 overflow-hidden">
        <div className="flex items-center justify-between px-4 py-3 border-b border-[rgba(255,255,255,0.06)]">
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>Transactions</span>
        </div>
        <div className="divide-y divide-[rgba(255,255,255,0.04)]">
          {transactions.length === 0 && <div className="px-4 py-5 text-[11px] text-[#6b6b80]">No finance entries found.</div>}
          {transactions.map((transaction) => (
            <div key={transaction.id} className="flex items-center justify-between px-4 py-3">
              <div>
                <div className="text-[12px] text-[#e2e2ea]">{transaction.description || transaction.category}</div>
                <div className="flex gap-2 mt-0.5">
                  <span className="text-[9px] text-[#6b6b80]">{transaction.category}</span>
                  <span className="text-[9px] text-[#4a4a5e]">{formatRelativeTime(transaction.date)}</span>
                </div>
              </div>
              <div className="flex items-center gap-1">
                {transaction.amount > 0 ? <ArrowUpRight className="w-3 h-3 text-[#00e676]" /> : <ArrowDownRight className="w-3 h-3 text-[#ff3b5c]" />}
                <span className={`text-[13px] ${transaction.amount > 0 ? "text-[#00e676]" : "text-[#e2e2ea]"}`} style={{ fontWeight: 500 }}>
                  {transaction.amount > 0 ? "+" : ""}{formatCurrency(Math.abs(transaction.amount))}
                </span>
              </div>
            </div>
          ))}
        </div>
      </GlassPanel>
    </div>
  );
}
