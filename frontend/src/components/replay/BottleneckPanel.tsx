"use client";
import { AlertTriangle, Cpu, Lightbulb } from "lucide-react";

interface Bottleneck {
  node: string;
  pct_latency: number;
  avg_ms: number;
  call_count: number;
  retry_count: number;
  suggestion: string;
}

export default function BottleneckPanel({ bottlenecks }: { bottlenecks: Bottleneck[] }) {
  if (!bottlenecks.length) return null;

  return (
    <div className="border border-orange-200 bg-orange-50 rounded-xl p-4">
      <div className="flex items-center gap-2 mb-3">
        <AlertTriangle className="w-4 h-4 text-orange-500" />
        <h3 className="text-sm font-semibold text-orange-900">Bottleneck detection</h3>
      </div>
      <div className="flex flex-col gap-2">
        {bottlenecks.map((b, i) => (
          <div key={i} className="bg-white rounded-lg border border-orange-100 p-3">
            <div className="flex items-center justify-between mb-1.5">
              <div className="flex items-center gap-2">
                <span className="text-xs font-mono font-semibold text-gray-800">{b.node}</span>
                {b.retry_count > 0 && (
                  <span className="text-xs bg-red-100 text-red-700 px-1.5 py-0.5 rounded-full">
                    {b.retry_count} retries
                  </span>
                )}
              </div>
              <span className="text-xs font-semibold text-orange-700">
                {(b.pct_latency * 100).toFixed(0)}% of latency
              </span>
            </div>
            {/* Bar */}
            <div className="h-1.5 bg-orange-100 rounded-full overflow-hidden mb-2">
              <div
                className="h-full rounded-full bg-orange-400"
                style={{ width: `${Math.min(b.pct_latency * 100, 100)}%` }}
              />
            </div>
            <div className="flex items-start gap-1.5 text-xs text-gray-600">
              <Lightbulb className="w-3 h-3 mt-0.5 text-orange-400 flex-shrink-0" />
              <span>{b.suggestion}</span>
            </div>
            <p className="text-xs text-gray-400 mt-1">
              avg {Math.round(b.avg_ms)}ms · {b.call_count} calls
            </p>
          </div>
        ))}
      </div>
    </div>
  );
}
