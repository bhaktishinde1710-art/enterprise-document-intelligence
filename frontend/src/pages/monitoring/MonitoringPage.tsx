import React from 'react';
import { Activity, Server, Clock, AlertTriangle, ShieldCheck, Database } from 'lucide-react';
import { Card } from '../../components/common/Card';
import { Badge } from '../../components/common/Badge';
import { useHealth } from '../../hooks/useHealth';

export const MonitoringPage: React.FC = () => {
  const { health, isLoading } = useHealth(15000);

  return (
    <div className="space-y-6">
      <div>
        <div className="flex items-center space-x-2">
          <h1 className="text-xl font-bold text-slate-900">System & Model Observability</h1>
          <Badge variant="role">AUDIT & ADMIN</Badge>
        </div>
        <p className="text-xs text-slate-500 mt-1">
          Prometheus metrics instrumentation, processing latency, and production service health.
        </p>
      </div>

      {/* Live Service Health Grid */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card title="Database Connectivity">
          <div className="space-y-2 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-slate-500 font-medium">Status</span>
              <Badge statusValue={health?.database === 'connected' ? 'HEALTHY' : 'DEGRADED'}>
                {health?.database || 'Probing...'}
              </Badge>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-500 font-medium">SQL Engine</span>
              <span className="font-semibold text-slate-800">{health?.engine || 'PostgreSQL'}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-500 font-medium">Ping Latency</span>
              <span className="font-semibold text-slate-800">
                {health?.latency_ms ? `${health.latency_ms} ms` : '—'}
              </span>
            </div>
          </div>
        </Card>

        <Card title="Prometheus Metrics Engine">
          <div className="space-y-2 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-slate-500 font-medium">Metrics Endpoint</span>
              <span className="font-mono text-[11px] text-brand-600">/metrics</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-500 font-medium">Scrape Target</span>
              <span className="font-semibold text-slate-800">Port 9090</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-500 font-medium">Instrumentation</span>
              <span className="font-semibold text-emerald-600">Active</span>
            </div>
          </div>
        </Card>

        <Card title="FastAPI Backend">
          <div className="space-y-2 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-slate-500 font-medium">Environment</span>
              <span className="font-semibold text-slate-800 capitalize">{health?.environment || 'development'}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-500 font-medium">Service Version</span>
              <span className="font-semibold text-slate-800">{health?.version || '1.0.0'}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-500 font-medium">CORS Policy</span>
              <span className="font-semibold text-slate-800">Enabled</span>
            </div>
          </div>
        </Card>
      </div>

      {/* Latency & Processing Metrics */}
      <Card title="Production Metrics Telemetry" subtitle="Instrumented via prometheus-client">
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-center py-4">
          <div className="p-3 bg-slate-50 rounded-lg border border-slate-100">
            <span className="text-[11px] text-slate-500 font-medium">Total Ingestion Requests</span>
            <p className="text-xl font-bold text-slate-900 mt-1">0</p>
          </div>
          <div className="p-3 bg-slate-50 rounded-lg border border-slate-100">
            <span className="text-[11px] text-slate-500 font-medium">OCR Inference Latency</span>
            <p className="text-xl font-bold text-slate-900 mt-1">0 ms</p>
          </div>
          <div className="p-3 bg-slate-50 rounded-lg border border-slate-100">
            <span className="text-[11px] text-slate-500 font-medium">Validation Failures</span>
            <p className="text-xl font-bold text-slate-900 mt-1">0</p>
          </div>
          <div className="p-3 bg-slate-50 rounded-lg border border-slate-100">
            <span className="text-[11px] text-slate-500 font-medium">Review Routing Rate</span>
            <p className="text-xl font-bold text-slate-900 mt-1">0.0%</p>
          </div>
        </div>
      </Card>
    </div>
  );
};
