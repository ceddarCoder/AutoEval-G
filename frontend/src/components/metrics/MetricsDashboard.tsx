"use client";
import {
  LineChart, Line, BarChart, Bar, XAxis, YAxis,
  CartesianGrid, Tooltip, ResponsiveContainer, Cell
} from "recharts";

interface MetricPoint {
  job_id: string;
  agent_path: string;
  pass_rate: number;
  avg_latency_ms: number;
  n_runs: number;
  created_at: string;
  bottlenecks: any[];
  failure_clusters: any[];
}

export default function MetricsDashboard({ metrics }: { metrics: MetricPoint[] }) {
  const chartData = metrics.slice().reverse().map((m, i) => ({
    name: `Run ${i + 1}`,
    pass_rate: Math.round(m.pass_rate * 100),
    latency: Math.round(m.avg_latency_ms),
    agent: m.agent_path.split("/").pop(),
  }));

  return (
    <div className="flex flex-col gap-6">
      {/* Summary cards */}
      <div className="grid grid-cols-3 gap-4">
        <SummaryCard
          label="Latest pass rate"
          value={`${Math.round((metrics[0]?.pass_rate || 0) * 100)}%`}
          sub={`${metrics.length} jobs total`}
          color="text-green-700"
        />
        <SummaryCard
          label="Avg latency"
          value={`${Math.round(metrics[0]?.avg_latency_ms || 0)}ms`}
          sub="last run"
          color="text-blue-700"
        />
        <SummaryCard
          label="Failure clusters"
          value={String(metrics[0]?.failure_clusters?.length || 0)}
          sub="last run"
          color="text-orange-700"
        />
      </div>

      {/* Pass rate over time */}
      <div className="border border-gray-200 rounded-xl p-4 bg-white">
        <h3 className="text-sm font-medium text-gray-700 mb-3">Pass rate over time</h3>
        <ResponsiveContainer width="100%" height={180}>
          <LineChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
            <XAxis dataKey="name" tick={{ fontSize: 11 }} />
            <YAxis domain={[0, 100]} tickFormatter={(v) => `${v}%`} tick={{ fontSize: 11 }} />
            <Tooltip formatter={(v) => [`${v}%`, "Pass rate"]} />
            <Line
              type="monotone"
              dataKey="pass_rate"
              stroke="#7c3aed"
              strokeWidth={2}
              dot={{ r: 3, fill: "#7c3aed" }}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>

      {/* Latency distribution */}
      <div className="border border-gray-200 rounded-xl p-4 bg-white">
        <h3 className="text-sm font-medium text-gray-700 mb-3">Avg latency per run</h3>
        <ResponsiveContainer width="100%" height={160}>
          <BarChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
            <XAxis dataKey="name" tick={{ fontSize: 11 }} />
            <YAxis tickFormatter={(v) => `${v}ms`} tick={{ fontSize: 11 }} />
            <Tooltip formatter={(v) => [`${v}ms`, "Avg latency"]} />
            <Bar dataKey="latency" radius={[4, 4, 0, 0]}>
              {chartData.map((entry, i) => (
                <Cell
                  key={i}
                  fill={entry.latency < 1000 ? "#22c55e" : entry.latency < 3000 ? "#eab308" : "#ef4444"}
                />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

function SummaryCard({ label, value, sub, color }: any) {
  return (
    <div className="border border-gray-200 rounded-xl p-4 bg-white">
      <p className="text-xs text-gray-500 mb-1">{label}</p>
      <p className={`text-2xl font-semibold ${color}`}>{value}</p>
      <p className="text-xs text-gray-400 mt-0.5">{sub}</p>
    </div>
  );
}
