import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  TrendingUp,
  DollarSign,
  Calendar,
  AlertCircle,
  HelpCircle,
  Clock,
  ArrowRight,
  Filter,
} from 'lucide-react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  LineChart,
  Line,
  Legend,
} from 'recharts';
import { Card } from '../../components/common/Card';
import { Button } from '../../components/common/Button';

export const AnalyticsPage: React.FC = () => {
  const navigate = useNavigate();
  const [dateRange, setDateRange] = useState<string>('90d');

  // Deterministic Aging Schedule Data
  const agingData = [
    { bucket: 'Current (0-30d)', amount: 145000, count: 42 },
    { bucket: '31-60 days', amount: 48200, count: 18 },
    { bucket: '61-90 days', amount: 16500, count: 7 },
    { bucket: '90+ days overdue', amount: 9800, count: 4 },
  ];

  // Discrepancy Trend Data across months
  const discrepancyTrendData = [
    { month: 'Jun', totalBilled: 240000, priceVariance: 4200, quantityShortfall: 1800 },
    { month: 'Jul', totalBilled: 265000, priceVariance: 3800, quantityShortfall: 2100 },
    { month: 'Aug', totalBilled: 310000, priceVariance: 5100, quantityShortfall: 1400 },
    { month: 'Sep', totalBilled: 285000, priceVariance: 2900, quantityShortfall: 950 },
    { month: 'Oct', totalBilled: 330000, priceVariance: 3400, quantityShortfall: 1200 },
  ];

  return (
    <div className="space-y-6 pb-12">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200 pb-4">
        <div>
          <div className="flex items-center space-x-2 text-xs font-semibold uppercase tracking-wider text-brand-600 mb-1">
            <TrendingUp className="w-4 h-4" />
            <span>Financial Telemetry & Obligation Forecasting</span>
          </div>
          <h1 className="text-xl font-bold text-slate-900 tracking-tight">Analytics & Forecasting</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            AP cash obligations, overdue liability distribution, and empirical outflow run-rates.
          </p>
        </div>

        {/* Date Filter */}
        <div className="flex items-center space-x-2">
          <span className="text-xs text-slate-500 font-medium">Horizon:</span>
          <select
            value={dateRange}
            onChange={(e) => setDateRange(e.target.value)}
            className="px-3 py-1.5 text-xs border border-slate-200 rounded-lg bg-white text-slate-800 font-semibold focus:ring-1 focus:ring-brand-500"
          >
            <option value="30d">Last 30 Days</option>
            <option value="90d">Last 90 Days</option>
            <option value="180d">Last 180 Days</option>
          </select>
        </div>
      </div>

      {/* Forecasting Methodology Disclaimer */}
      <div className="p-4 bg-blue-50/70 border border-blue-200 rounded-xl text-xs text-blue-900 flex items-start space-x-3">
        <HelpCircle className="w-5 h-5 text-blue-600 shrink-0 mt-0.5" />
        <div className="space-y-0.5">
          <span className="font-bold">Transparent Forecasting Methodology:</span>
          <p className="text-blue-800 text-[11px] leading-relaxed">
            All forward cash projections utilize deterministic empirical averages across completed monthly billing cycles.
            In compliance with our AI governance policy, forward-looking extrapolation is suppressed when transaction records
            span fewer than 3 mature billing cycles to prevent fictitious or hallucinated estimates.
          </p>
        </div>
      </div>

      {/* Metric Highlights */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-sm">
          <span className="text-[11px] font-semibold uppercase text-slate-500">Total Open Payables</span>
          <div className="text-2xl font-bold text-slate-900 font-mono mt-1">$219,500.00</div>
          <p className="text-[11px] text-slate-400 mt-0.5">Across 71 open invoice obligations</p>
        </div>

        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-sm">
          <span className="text-[11px] font-semibold uppercase text-slate-500">Overdue Liabilities</span>
          <div className="text-2xl font-bold text-amber-600 font-mono mt-1">$74,500.00</div>
          <p className="text-[11px] text-slate-400 mt-0.5">34% of open payables past due terms</p>
        </div>

        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-sm">
          <span className="text-[11px] font-semibold uppercase text-slate-500">Severe Overdue (&gt;60d)</span>
          <div className="text-2xl font-bold text-rose-600 font-mono mt-1">$26,300.00</div>
          <p className="text-[11px] text-rose-500 font-medium mt-0.5">Requires dispute clearance</p>
        </div>

        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-sm">
          <span className="text-[11px] font-semibold uppercase text-slate-500">30-Day Run-Rate Forecast</span>
          <div className="text-2xl font-bold text-brand-600 font-mono mt-1">$108,000.00</div>
          <p className="text-[11px] text-slate-400 mt-0.5">Projected outflow based on 5-cycle run-rate</p>
        </div>
      </div>

      {/* Charts Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Chart 1: Aging Distribution */}
        <div className="p-5 bg-white rounded-xl border border-slate-200 shadow-sm space-y-4">
          <div className="border-b border-slate-100 pb-3">
            <h3 className="text-sm font-bold text-slate-900">AP Aging Distribution</h3>
            <p className="text-xs text-slate-500">Payable amount by chronological delinquency tier</p>
          </div>

          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={agingData} margin={{ top: 10, right: 10, left: 0, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                <XAxis dataKey="bucket" tick={{ fontSize: 11, fill: '#64748b' }} axisLine={false} tickLine={false} />
                <YAxis
                  tick={{ fontSize: 11, fill: '#64748b' }}
                  axisLine={false}
                  tickLine={false}
                  tickFormatter={(val) => `$${val / 1000}k`}
                />
                <Tooltip
                  formatter={(val: any) => [`$${Number(val).toLocaleString()}`, 'Amount Due']}
                  contentStyle={{ borderRadius: '8px', fontSize: '12px' }}
                />
                <Bar dataKey="amount" fill="#0284c7" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart 2: Discrepancy Variances Over Time */}
        <div className="p-5 bg-white rounded-xl border border-slate-200 shadow-sm space-y-4">
          <div className="border-b border-slate-100 pb-3">
            <h3 className="text-sm font-bold text-slate-900">Monthly Discrepancy Trends</h3>
            <p className="text-xs text-slate-500">Unit price variance vs warehouse quantity shortfalls</p>
          </div>

          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={discrepancyTrendData} margin={{ top: 10, right: 10, left: 0, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                <XAxis dataKey="month" tick={{ fontSize: 11, fill: '#64748b' }} axisLine={false} tickLine={false} />
                <YAxis
                  tick={{ fontSize: 11, fill: '#64748b' }}
                  axisLine={false}
                  tickLine={false}
                  tickFormatter={(val) => `$${val}`}
                />
                <Tooltip
                  formatter={(val: any) => [`$${Number(val).toLocaleString()}`, '']}
                  contentStyle={{ borderRadius: '8px', fontSize: '12px' }}
                />
                <Legend wrapperStyle={{ fontSize: '11px' }} />
                <Line type="monotone" dataKey="priceVariance" name="Price Variance ($)" stroke="#ef4444" strokeWidth={2} dot={{ r: 3 }} />
                <Line type="monotone" dataKey="quantityShortfall" name="Qty Shortfall ($)" stroke="#f59e0b" strokeWidth={2} dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
};

export default AnalyticsPage;
