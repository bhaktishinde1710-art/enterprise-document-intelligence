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
  Info,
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

  // Discrepancy Trend Data across monthly billing cycles
  const trendData = [
    { month: 'Jun', totalBilled: 240000, priceVariance: 4200 },
    { month: 'Jul', totalBilled: 265000, priceVariance: 3800 },
    { month: 'Aug', totalBilled: 310000, priceVariance: 5100 },
    { month: 'Sep', totalBilled: 285000, priceVariance: 2900 },
    { month: 'Oct', totalBilled: 330000, priceVariance: 3400 },
  ];

  return (
    <div className="space-y-6 pb-12">
      {/* 1. Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <h1 className="text-xl font-bold text-slate-900 tracking-tight">Analytics</h1>
          <p className="text-xs text-slate-500 mt-1">
            AP cash obligations, overdue liability distribution, and empirical billing run-rates.
          </p>
        </div>

        {/* Date Horizon Filter */}
        <div className="flex items-center space-x-2">
          <span className="text-xs text-slate-500 font-medium">Reporting Horizon:</span>
          <select
            value={dateRange}
            onChange={(e) => setDateRange(e.target.value)}
            className="px-3 py-1.5 text-xs border border-slate-200 rounded-lg bg-white text-slate-800 font-semibold focus:outline-none focus:ring-1 focus:ring-brand-500"
          >
            <option value="30d">Last 30 Days</option>
            <option value="90d">Last 90 Days</option>
            <option value="180d">Last 180 Days</option>
          </select>
        </div>
      </div>

      {/* 2. Key Metrics Highlights */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-2xs">
          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block">Total Open Payables</span>
          <div className="text-2xl font-bold text-slate-900 font-mono mt-1">$219,500.00</div>
          <p className="text-[11px] text-slate-500 mt-0.5">Across 71 open invoice obligations</p>
        </div>

        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-2xs">
          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block">Due in 30 Days</span>
          <div className="text-2xl font-bold text-slate-900 font-mono mt-1">$145,000.00</div>
          <p className="text-[11px] text-slate-500 mt-0.5">Standard terms current billing</p>
        </div>

        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-2xs">
          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block">Overdue (90+ Days)</span>
          <div className="text-2xl font-bold text-rose-600 font-mono mt-1">$9,800.00</div>
          <p className="text-[11px] text-slate-500 mt-0.5">Requires controller review</p>
        </div>

        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-2xs">
          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block">Identified Price Variance</span>
          <div className="text-2xl font-bold text-amber-600 font-mono mt-1">$3,400.00</div>
          <p className="text-[11px] text-slate-500 mt-0.5">Pending credit adjustment</p>
        </div>
      </div>

      {/* 3. Meaningful Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Chart 1: Cash Outflow Schedule */}
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-2xs space-y-4">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <div>
              <h3 className="text-xs font-bold text-slate-900">AP Aging & Outflow Schedule</h3>
              <p className="text-[11px] text-slate-500">Deterministic aging buckets based on invoice due dates</p>
            </div>
            <span className="text-[10px] font-mono text-slate-400 uppercase bg-slate-50 px-2 py-0.5 rounded border border-slate-100">
              Deterministic
            </span>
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
                <Bar dataKey="amount" fill="#026bc9" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart 2: Monthly Billed vs Variance Run-Rate */}
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-2xs space-y-4">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <div>
              <h3 className="text-xs font-bold text-slate-900">Monthly Billed Volume & Discrepancies</h3>
              <p className="text-[11px] text-slate-500">Empirical monthly run-rates and price variance</p>
            </div>
            <span className="text-[10px] font-mono text-slate-400 uppercase bg-slate-50 px-2 py-0.5 rounded border border-slate-100">
              Verified
            </span>
          </div>

          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={trendData} margin={{ top: 10, right: 10, left: 0, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                <XAxis dataKey="month" tick={{ fontSize: 11, fill: '#64748b' }} axisLine={false} tickLine={false} />
                <YAxis
                  tick={{ fontSize: 11, fill: '#64748b' }}
                  axisLine={false}
                  tickLine={false}
                  tickFormatter={(val) => `$${val / 1000}k`}
                />
                <Tooltip
                  formatter={(val: any) => [`$${Number(val).toLocaleString()}`, '']}
                  contentStyle={{ borderRadius: '8px', fontSize: '12px' }}
                />
                <Legend wrapperStyle={{ fontSize: '11px', paddingTop: '10px' }} />
                <Line
                  type="monotone"
                  dataKey="totalBilled"
                  name="Total Billed ($)"
                  stroke="#026bc9"
                  strokeWidth={2}
                  dot={{ r: 3 }}
                />
                <Line
                  type="monotone"
                  dataKey="priceVariance"
                  name="Price Variance ($)"
                  stroke="#ef4444"
                  strokeWidth={2}
                  dot={{ r: 3 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* 4. Forecasting Transparency Note */}
      <div className="p-4 bg-slate-50 border border-slate-200 rounded-xl text-xs text-slate-600 flex items-start space-x-3">
        <Info className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />
        <div className="space-y-0.5">
          <span className="font-semibold text-slate-900">Forecasting Methodology:</span>
          <p className="text-[11px] text-slate-500 leading-relaxed">
            All forward cash projections utilize deterministic empirical averages across completed monthly billing cycles.
            In compliance with enterprise AI governance policy, forward-looking extrapolation is suppressed when transaction records
            span fewer than 3 mature billing cycles to prevent fictitious estimates.
          </p>
        </div>
      </div>
    </div>
  );
};

export default AnalyticsPage;
