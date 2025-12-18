import React, { useState, useEffect } from 'react';
import { 
  TrendingUp, 
  DollarSign, 
  Zap, 
  AlertTriangle,
  Calendar,
  RefreshCw,
  Activity
} from 'lucide-react';
import { 
  LineChart, 
  Line, 
  PieChart, 
  Pie, 
  Cell,
  XAxis, 
  YAxis, 
  CartesianGrid, 
  Tooltip, 
  Legend, 
  ResponsiveContainer 
} from 'recharts';
import api from '../services/api';

interface UsageSummary {
  total_tokens: number;
  total_cost: number;
  operation_count: number;
  threshold: {
    current_cost: number;
    monthly_limit: number;
    remaining: number;
    percentage_used: number;
    alert_level: string;
  };
}

interface BreakdownItem {
  operation_type: string;
  total_tokens: number;
  total_cost: number;
  operation_count: number;
  percentage: number;
  [key: string]: string | number;  // Index signature for Recharts compatibility
}

interface DailyUsageItem {
  date: string;
  total_tokens: number;
  total_cost: number;
  operation_count: number;
}

interface RecentLog {
  id: number;
  operation_type: string;
  model: string;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  cost: number;
  timestamp: string;
}

interface ReconciliationReport {
  date_range: {
    start: string;
    end: string;
  };
  summary: {
    total_logged_cost: number;
    total_recalculated_cost: number;
    cost_discrepancy: number;
    discrepancy_percentage: number;
  };
  by_model: Record<string, {
    total_input_tokens: number;
    total_output_tokens: number;
    total_tokens: number;
    total_cost: number;
    operation_count: number;
  }>;
  by_operation: Record<string, {
    count: number;
    total_cost: number;
  }>;
  integrity_checks: {
    total_logs: number;
    logs_with_missing_tokens: number;
    logs_with_zero_cost: number;
    recalculated_cost_matches: number;
    recalculated_cost_mismatches: number;
  };
  status: string;
}

const COLORS = ['#3b82f6', '#8b5cf6', '#ec4899', '#f59e0b', '#10b981', '#6366f1'];

const OPERATION_LABELS: Record<string, string> = {
  'email_classification': 'Email Classification',
  'shipment_extraction': 'Shipment Data Extraction',
  'auto_reply': 'Auto-Reply Generation',
  'content_analysis': 'Content Analysis',
  'other': 'Other Operations'
};

export const AIUsage: React.FC = () => {
  const [summary, setSummary] = useState<UsageSummary | null>(null);
  const [breakdown, setBreakdown] = useState<BreakdownItem[]>([]);
  const [dailyUsage, setDailyUsage] = useState<DailyUsageItem[]>([]);
  const [recentLogs, setRecentLogs] = useState<RecentLog[]>([]);
  const [reconciliationReport, setReconciliationReport] = useState<ReconciliationReport | null>(null);
  const [showReconciliation, setShowReconciliation] = useState(false);
  const [loadingReconciliation, setLoadingReconciliation] = useState(false);
  const [loading, setLoading] = useState(true);
  const [dateRange, setDateRange] = useState<'7d' | '30d' | 'all'>('30d');

  useEffect(() => {
    loadUsageData();
  }, [dateRange]);

  const loadUsageData = async () => {
    try {
      setLoading(true);
      
      // Load all data in parallel
      const [summaryRes, breakdownRes, dailyRes, recentRes] = await Promise.all([
        api.get('/usage/summary'),
        api.get('/usage/breakdown'),
        api.get(`/usage/daily?days=${dateRange === '7d' ? 7 : 30}`),
        api.get('/usage/recent?limit=20')
      ]);

      setSummary(summaryRes.data);
      setBreakdown(breakdownRes.data.breakdown || []);
      setDailyUsage(dailyRes.data.daily_usage || []);
      setRecentLogs(recentRes.data.logs || []);
    } catch (error) {
      console.error('Failed to load usage data:', error);
    } finally {
      setLoading(false);
    }
  };

  const loadReconciliationReport = async () => {
    try {
      setLoadingReconciliation(true);
      const days = dateRange === '7d' ? 7 : 30;
      const response = await api.get(`/usage/reconciliation?days=${days}`);
      setReconciliationReport(response.data);
      setShowReconciliation(true);
    } catch (error) {
      console.error('Failed to load reconciliation report:', error);
    } finally {
      setLoadingReconciliation(false);
    }
  };

  const formatCost = (cost: number) => `$${cost.toFixed(4)}`;
  const formatNumber = (num: number) => num.toLocaleString();
  
  const getAlertColor = (level: string) => {
    switch (level) {
      case 'critical': return 'bg-red-50 border-red-200 text-red-700';
      case 'warning': return 'bg-amber-50 border-amber-200 text-amber-700';
      default: return 'bg-green-50 border-green-200 text-green-700';
    }
  };

  const getAlertIcon = (level: string) => {
    if (level === 'critical' || level === 'warning') {
      return <AlertTriangle size={20} />;
    }
    return <Activity size={20} />;
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="flex flex-col items-center gap-4">
          <div className="w-12 h-12 border-4 border-blue-100 border-t-blue-600 rounded-full animate-spin"></div>
          <p className="text-slate-600 font-medium">Loading usage data...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-7xl mx-auto p-6 space-y-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold text-slate-900 flex items-center gap-3">
            <div className="p-2 bg-blue-600 text-white rounded-xl">
              <Zap size={28} />
            </div>
            AI Usage & Credits
          </h1>
          <p className="text-slate-500 mt-2">
            Monitor your AI API consumption and manage costs
          </p>
        </div>
        <div className="flex items-center gap-3">
          <select
            value={dateRange}
            onChange={(e) => setDateRange(e.target.value as any)}
            className="px-4 py-2 border border-slate-200 rounded-lg text-sm font-medium focus:ring-2 focus:ring-blue-500 outline-none"
          >
            <option value="7d">Last 7 Days</option>
            <option value="30d">Last 30 Days</option>
            <option value="all">All Time</option>
          </select>
          <button
            onClick={loadReconciliationReport}
            disabled={loadingReconciliation}
            className="flex items-center gap-2 px-4 py-2 bg-purple-600 text-white rounded-lg text-sm font-medium hover:bg-purple-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {loadingReconciliation ? (
              <RefreshCw size={16} className="animate-spin" />
            ) : (
              <Activity size={16} />
            )}
            Reconciliation
          </button>
          <button
            onClick={loadUsageData}
            className="flex items-center gap-2 px-4 py-2 bg-white border border-slate-200 rounded-lg text-sm font-medium hover:bg-slate-50 transition-colors"
          >
            <RefreshCw size={16} />
            Refresh
          </button>
        </div>
      </div>

      {/* Alert Banner */}
      {summary && summary.threshold.alert_level !== 'none' && (
        <div className={`p-4 rounded-xl border-2 flex items-center gap-4 ${getAlertColor(summary.threshold.alert_level)}`}>
          {getAlertIcon(summary.threshold.alert_level)}
          <div className="flex-1">
            <h3 className="font-bold text-sm">
              {summary.threshold.alert_level === 'critical' ? 'Critical: Usage Limit Nearly Reached' : 'Warning: High Usage Detected'}
            </h3>
            <p className="text-xs mt-1">
              You've used {summary.threshold.percentage_used}% of your monthly limit. 
              ${summary.threshold.remaining.toFixed(2)} remaining.
            </p>
          </div>
        </div>
      )}

      {/* Summary Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
        <div className="bg-gradient-to-br from-blue-500 to-blue-600 p-6 rounded-2xl shadow-lg text-white">
          <div className="flex items-center justify-between mb-4">
            <DollarSign size={28} className="opacity-80" />
            <span className="text-xs font-bold opacity-80 uppercase tracking-wider">Total Cost</span>
          </div>
          <div className="text-3xl font-black">{summary ? formatCost(summary.total_cost) : '$0.00'}</div>
          <p className="text-xs mt-2 opacity-80">
            {summary ? formatNumber(summary.operation_count) : 0} API calls
          </p>
        </div>

        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between mb-4">
            <TrendingUp size={28} className="text-purple-600" />
            <span className="text-xs font-bold text-slate-400 uppercase tracking-wider">Total Tokens</span>
          </div>
          <div className="text-3xl font-black text-slate-900">
            {summary ? formatNumber(summary.total_tokens) : 0}
          </div>
          <p className="text-xs mt-2 text-slate-500">
            Input + Output combined
          </p>
        </div>

        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between mb-4">
            <Activity size={28} className="text-green-600" />
            <span className="text-xs font-bold text-slate-400 uppercase tracking-wider">Usage %</span>
          </div>
          <div className="text-3xl font-black text-slate-900">
            {summary ? summary.threshold.percentage_used.toFixed(1) : 0}%
          </div>
          <p className="text-xs mt-2 text-slate-500">
            of ${summary?.threshold.monthly_limit || 100} limit
          </p>
        </div>

        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between mb-4">
            <Calendar size={28} className="text-amber-600" />
            <span className="text-xs font-bold text-slate-400 uppercase tracking-wider">Remaining</span>
          </div>
          <div className="text-3xl font-black text-slate-900">
            {summary ? formatCost(summary.threshold.remaining) : '$0.00'}
          </div>
          <p className="text-xs mt-2 text-slate-500">
            This billing period
          </p>
        </div>
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Daily Usage Trend */}
        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm">
          <h3 className="text-lg font-bold text-slate-900 mb-4 flex items-center gap-2">
            <TrendingUp size={20} className="text-blue-600" />
            Daily Usage Trend
          </h3>
          <ResponsiveContainer width="100%" height={300}>
            <LineChart data={dailyUsage}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis 
                dataKey="date" 
                stroke="#64748b"
                tick={{ fontSize: 12 }}
                tickFormatter={(value) => new Date(value).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })}
              />
              <YAxis stroke="#64748b" tick={{ fontSize: 12 }} />
              <Tooltip 
                contentStyle={{ borderRadius: '8px', border: '1px solid #e2e8f0' }}
                formatter={(value: any) => typeof value === 'number' && value < 1 ? `$${value.toFixed(4)}` : value}
              />
              <Legend />
              <Line 
                type="monotone" 
                dataKey="total_cost" 
                stroke="#3b82f6" 
                strokeWidth={3}
                name="Cost ($)" 
                dot={{ fill: '#3b82f6', r: 4 }}
              />
              <Line 
                type="monotone" 
                dataKey="operation_count" 
                stroke="#8b5cf6" 
                strokeWidth={2}
                name="Operations"
                dot={{ fill: '#8b5cf6', r: 3 }}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>

        {/* Usage by Feature */}
        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm">
          <h3 className="text-lg font-bold text-slate-900 mb-4 flex items-center gap-2">
            <Activity size={20} className="text-purple-600" />
            Usage by Feature
          </h3>
          <ResponsiveContainer width="100%" height={300}>
            <PieChart>
              <Pie
                data={breakdown}
                dataKey="total_cost"
                nameKey="operation_type"
                cx="50%"
                cy="50%"
                outerRadius={100}
                label={({ percent }) => `${((percent ?? 0) * 100).toFixed(0)}%`}
                labelLine={false}
              >
                {breakdown.map((_, index) => (
                  <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                ))}
              </Pie>
              <Tooltip 
                contentStyle={{ borderRadius: '8px', border: '1px solid #e2e8f0' }}
                formatter={(value: any) => formatCost(value as number)}
              />
              <Legend 
                formatter={(value) => OPERATION_LABELS[value] || value}
                wrapperStyle={{ fontSize: '12px' }}
              />
            </PieChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Breakdown Table */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200">
          <h3 className="text-lg font-bold text-slate-900">Usage Breakdown</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead className="bg-slate-50 border-b border-slate-200">
              <tr>
                <th className="px-6 py-3 text-left text-xs font-bold text-slate-600 uppercase tracking-wider">
                  Operation Type
                </th>
                <th className="px-6 py-3 text-right text-xs font-bold text-slate-600 uppercase tracking-wider">
                  Total Tokens
                </th>
                <th className="px-6 py-3 text-right text-xs font-bold text-slate-600 uppercase tracking-wider">
                  API Calls
                </th>
                <th className="px-6 py-3 text-right text-xs font-bold text-slate-600 uppercase tracking-wider">
                  Total Cost
                </th>
                <th className="px-6 py-3 text-right text-xs font-bold text-slate-600 uppercase tracking-wider">
                  % of Total
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {breakdown.map((item, index) => (
                <tr key={index} className="hover:bg-slate-50 transition-colors">
                  <td className="px-6 py-4 text-sm font-medium text-slate-900">
                    {OPERATION_LABELS[item.operation_type] || item.operation_type}
                  </td>
                  <td className="px-6 py-4 text-sm text-right text-slate-600">
                    {formatNumber(item.total_tokens)}
                  </td>
                  <td className="px-6 py-4 text-sm text-right text-slate-600">
                    {formatNumber(item.operation_count)}
                  </td>
                  <td className="px-6 py-4 text-sm text-right font-semibold text-slate-900">
                    {formatCost(item.total_cost)}
                  </td>
                  <td className="px-6 py-4 text-sm text-right">
                    <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-bold bg-blue-100 text-blue-700">
                      {item.percentage}%
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Reconciliation Report Modal/Section */}
      {showReconciliation && reconciliationReport && (
        <div className="bg-gradient-to-br from-purple-50 to-blue-50 rounded-2xl border-2 border-purple-200 shadow-lg overflow-hidden">
          <div className="px-6 py-4 bg-purple-600 text-white flex items-center justify-between">
            <div>
              <h3 className="text-lg font-bold flex items-center gap-2">
                <Activity size={20} />
                Reconciliation Report
              </h3>
              <p className="text-xs text-purple-100 mt-1">
                Internal consistency check • Compare with OpenAI billing dashboard
              </p>
            </div>
            <button
              onClick={() => setShowReconciliation(false)}
              className="text-white hover:bg-purple-700 rounded-lg px-3 py-1 text-sm"
            >
              Close
            </button>
          </div>

          <div className="p-6 space-y-6">
            {/* Summary Status */}
            <div className={`p-4 rounded-xl border-2 flex items-center gap-4 ${
              reconciliationReport.status === 'healthy' 
                ? 'bg-blue-50 border-blue-200 text-blue-700'
                : 'bg-blue-100 border-blue-300 text-blue-800'
            }`}>
              {reconciliationReport.status === 'healthy' ? (
                <Activity size={24} />
              ) : (
                <AlertTriangle size={24} />
              )}
              <div>
                <h4 className="font-bold text-sm">
                  {reconciliationReport.status === 'healthy' ? 'All Checks Passed' : 'Review Recommended'}
                </h4>
                <p className="text-xs mt-1">
                  {reconciliationReport.status === 'healthy'
                    ? 'Internal tracking is consistent. Compare totals with OpenAI dashboard for final verification.'
                    : 'Some inconsistencies detected. Review the details below.'}
                </p>
              </div>
            </div>

            {/* Cost Summary */}
            <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
              <div className="bg-white p-4 rounded-xl border border-slate-200">
                <div className="text-xs font-bold text-slate-500 uppercase">Logged Cost</div>
                <div className="text-2xl font-black text-slate-900 mt-2">
                  {formatCost(reconciliationReport.summary.total_logged_cost)}
                </div>
              </div>
              <div className="bg-white p-4 rounded-xl border border-slate-200">
                <div className="text-xs font-bold text-slate-500 uppercase">Recalculated</div>
                <div className="text-2xl font-black text-slate-900 mt-2">
                  {formatCost(reconciliationReport.summary.total_recalculated_cost)}
                </div>
              </div>
              <div className="bg-white p-4 rounded-xl border border-slate-200">
                <div className="text-xs font-bold text-slate-500 uppercase">Discrepancy</div>
                <div className={`text-2xl font-black mt-2 ${
                  Math.abs(reconciliationReport.summary.cost_discrepancy) < 0.01 
                    ? 'text-blue-600' 
                    : 'text-blue-700'
                }`}>
                  {formatCost(Math.abs(reconciliationReport.summary.cost_discrepancy))}
                </div>
              </div>
              <div className="bg-white p-4 rounded-xl border border-slate-200">
                <div className="text-xs font-bold text-slate-500 uppercase">Accuracy</div>
                <div className="text-2xl font-black text-blue-600 mt-2">
                  {(100 - reconciliationReport.summary.discrepancy_percentage).toFixed(2)}%
                </div>
              </div>
            </div>

            {/* By Model Breakdown */}
            <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
              <div className="px-4 py-3 bg-slate-50 border-b border-slate-200">
                <h4 className="font-bold text-sm text-slate-900">Usage by Model</h4>
              </div>
              <table className="w-full text-sm">
                <thead className="bg-slate-50 border-b border-slate-100">
                  <tr>
                    <th className="px-4 py-2 text-left font-bold text-slate-600">Model</th>
                    <th className="px-4 py-2 text-right font-bold text-slate-600">Input Tokens</th>
                    <th className="px-4 py-2 text-right font-bold text-slate-600">Output Tokens</th>
                    <th className="px-4 py-2 text-right font-bold text-slate-600">Total Cost</th>
                    <th className="px-4 py-2 text-right font-bold text-slate-600">Operations</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {Object.entries(reconciliationReport.by_model).map(([model, data]) => (
                    <tr key={model} className="hover:bg-slate-50">
                      <td className="px-4 py-3 font-medium text-slate-900">{model}</td>
                      <td className="px-4 py-3 text-right text-slate-600">
                        {formatNumber(data.total_input_tokens)}
                      </td>
                      <td className="px-4 py-3 text-right text-slate-600">
                        {formatNumber(data.total_output_tokens)}
                      </td>
                      <td className="px-4 py-3 text-right font-semibold text-slate-900">
                        {formatCost(data.total_cost)}
                      </td>
                      <td className="px-4 py-3 text-right text-slate-600">
                        {formatNumber(data.operation_count)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Integrity Checks */}
            <div className="bg-white rounded-xl border border-slate-200 p-4">
              <h4 className="font-bold text-sm text-slate-900 mb-3">Data Integrity Checks</h4>
              <div className="grid grid-cols-2 md:grid-cols-5 gap-3 text-center">
                <div className="p-3 bg-slate-50 rounded-lg">
                  <div className="text-2xl font-bold text-slate-900">
                    {reconciliationReport.integrity_checks.total_logs}
                  </div>
                  <div className="text-xs text-slate-500 mt-1">Total Logs</div>
                </div>
                <div className="p-3 bg-blue-50 rounded-lg">
                  <div className="text-2xl font-bold text-blue-600">
                    {reconciliationReport.integrity_checks.recalculated_cost_matches}
                  </div>
                  <div className="text-xs text-slate-500 mt-1">Cost Matches</div>
                </div>
                <div className={`p-3 rounded-lg ${
                  reconciliationReport.integrity_checks.recalculated_cost_mismatches > 0
                    ? 'bg-blue-100'
                    : 'bg-slate-50'
                }`}>
                  <div className={`text-2xl font-bold ${
                    reconciliationReport.integrity_checks.recalculated_cost_mismatches > 0
                      ? 'text-blue-700'
                      : 'text-slate-900'
                  }`}>
                    {reconciliationReport.integrity_checks.recalculated_cost_mismatches}
                  </div>
                  <div className="text-xs text-slate-500 mt-1">Mismatches</div>
                </div>
                <div className={`p-3 rounded-lg ${
                  reconciliationReport.integrity_checks.logs_with_missing_tokens > 0
                    ? 'bg-blue-100'
                    : 'bg-slate-50'
                }`}>
                  <div className={`text-2xl font-bold ${
                    reconciliationReport.integrity_checks.logs_with_missing_tokens > 0
                      ? 'text-blue-700'
                      : 'text-slate-900'
                  }`}>
                    {reconciliationReport.integrity_checks.logs_with_missing_tokens}
                  </div>
                  <div className="text-xs text-slate-500 mt-1">Missing Tokens</div>
                </div>
                <div className={`p-3 rounded-lg ${
                  reconciliationReport.integrity_checks.logs_with_zero_cost > 0
                    ? 'bg-blue-100'
                    : 'bg-slate-50'
                }`}>
                  <div className={`text-2xl font-bold ${
                    reconciliationReport.integrity_checks.logs_with_zero_cost > 0
                      ? 'text-blue-700'
                      : 'text-slate-900'
                  }`}>
                    {reconciliationReport.integrity_checks.logs_with_zero_cost}
                  </div>
                  <div className="text-xs text-slate-500 mt-1">Zero Cost</div>
                </div>
              </div>
            </div>

            {/* Instructions */}
            <div className="bg-blue-50 border border-blue-200 rounded-xl p-4">
              <h4 className="font-bold text-sm text-blue-900 mb-2">📋 Manual Verification Steps</h4>
              <ol className="text-xs text-blue-800 space-y-1 list-decimal list-inside">
                <li>Log into your OpenAI account and navigate to the Usage dashboard</li>
                <li>Select the same date range: {new Date(reconciliationReport.date_range.start).toLocaleDateString()} - {new Date(reconciliationReport.date_range.end).toLocaleDateString()}</li>
                <li>Compare the total cost from OpenAI with our logged cost: {formatCost(reconciliationReport.summary.total_logged_cost)}</li>
                <li>If there's a significant discrepancy (&gt;1%), review the model breakdown above</li>
                <li>Note: Small differences (&lt;0.1%) are normal due to timing and rounding</li>
              </ol>
            </div>
          </div>
        </div>
      )}

      {/* Recent Activity */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200">
          <h3 className="text-lg font-bold text-slate-900">Recent Activity</h3>
          <p className="text-xs text-slate-500 mt-1">Last 20 AI API calls</p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead className="bg-slate-50 border-b border-slate-200">
              <tr>
                <th className="px-6 py-3 text-left text-xs font-bold text-slate-600 uppercase tracking-wider">
                  Timestamp
                </th>
                <th className="px-6 py-3 text-left text-xs font-bold text-slate-600 uppercase tracking-wider">
                  Operation
                </th>
                <th className="px-6 py-3 text-left text-xs font-bold text-slate-600 uppercase tracking-wider">
                  Model
                </th>
                <th className="px-6 py-3 text-right text-xs font-bold text-slate-600 uppercase tracking-wider">
                  Tokens
                </th>
                <th className="px-6 py-3 text-right text-xs font-bold text-slate-600 uppercase tracking-wider">
                  Cost
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {recentLogs.map((log) => (
                <tr key={log.id} className="hover:bg-slate-50 transition-colors">
                  <td className="px-6 py-4 text-sm text-slate-600">
                    {new Date(log.timestamp).toLocaleString('en-US', {
                      month: 'short',
                      day: 'numeric',
                      hour: '2-digit',
                      minute: '2-digit'
                    })}
                  </td>
                  <td className="px-6 py-4 text-sm font-medium text-slate-900">
                    {OPERATION_LABELS[log.operation_type] || log.operation_type}
                  </td>
                  <td className="px-6 py-4 text-sm">
                    <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-slate-100 text-slate-700">
                      {log.model}
                    </span>
                  </td>
                  <td className="px-6 py-4 text-sm text-right text-slate-600">
                    {formatNumber(log.total_tokens)}
                  </td>
                  <td className="px-6 py-4 text-sm text-right font-semibold text-slate-900">
                    {formatCost(log.cost)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

export default AIUsage;
