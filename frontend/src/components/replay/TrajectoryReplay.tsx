"use client";
import { useState, useEffect } from "react";
import { ChevronLeft, ChevronRight, Play, Clock, Zap, DollarSign } from "lucide-react";
import clsx from "clsx";

interface ToolCall { name: string; args: Record<string, any>; result: any; }
interface Step {
  step_index: number;
  node_name: string;
  status: string;
  latency_ms: number;
  tokens_used: number;
  cost_usd: number;
  tool_calls: ToolCall[];
  state_snapshot: Record<string, any>;
  state_diff: Record<string, any>;
  otel_trace_id: string;
  error?: string;
}

interface Props { steps: Step[]; jaegerUrl?: string; }

function latencyColor(ms: number) {
  if (ms < 100) return "bg-green-100 text-green-800";
  if (ms < 500) return "bg-yellow-100 text-yellow-800";
  return "bg-red-100 text-red-800";
}

function latencyBar(ms: number, max: number) {
  const pct = Math.min((ms / max) * 100, 100);
  const color = ms < 100 ? "#22c55e" : ms < 500 ? "#eab308" : "#ef4444";
  return { width: `${pct}%`, backgroundColor: color };
}

export default function TrajectoryReplay({ steps, jaegerUrl }: Props) {
  const [current, setCurrent] = useState(0);

  // Keep current index within bounds when steps change
  useEffect(() => {
    if (steps.length === 0) {
      setCurrent(0);
    } else if (current >= steps.length) {
      setCurrent(steps.length - 1);
    }
  }, [steps, current]);

  if (!steps.length) {
    return <div className="text-center py-12 text-gray-500 text-sm">No trajectory steps yet.</div>;
  }

  const step = steps[current];
  // Extra safety: if step is still undefined (shouldn't happen after useEffect), show loading
  if (!step) {
    return <div className="text-center py-12 text-gray-500 text-sm">Loading step details...</div>;
  }

  const maxLatency = Math.max(...steps.map((s) => s.latency_ms), 1);

  return (
    <div className="grid grid-cols-3 gap-4 h-full min-h-[500px]">
      {/* Left panel (same as before, no changes needed) */}
      <div className="col-span-1 flex flex-col gap-3">
        {/* Execution graph */}
        <div className="border border-gray-200 rounded-xl p-3 bg-white">
          <p className="text-xs font-medium text-gray-500 mb-2 uppercase tracking-wide">Execution graph</p>
          <div className="flex flex-col gap-1">
            {steps.map((s, i) => (
              <button
                key={i}
                onClick={() => setCurrent(i)}
                className={clsx(
                  "flex items-center gap-2 px-2 py-1.5 rounded-lg text-left transition-all text-xs",
                  i === current
                    ? "bg-purple-50 border border-purple-200 font-medium"
                    : "hover:bg-gray-50"
                )}
              >
                <span className={clsx(
                  "w-2 h-2 rounded-full flex-shrink-0",
                  s.status === "complete" ? "bg-green-400" :
                  s.status === "error" ? "bg-red-400" : "bg-yellow-400"
                )} />
                <span className="truncate text-gray-700">{s.node_name}</span>
                {s.tool_calls.length > 0 && (
                  <span className="ml-auto text-xs text-gray-400">{s.tool_calls.length} tools</span>
                )}
              </button>
            ))}
          </div>
        </div>

        {/* Timeline scrubber */}
        <div className="border border-gray-200 rounded-xl p-3 bg-white">
          <p className="text-xs font-medium text-gray-500 mb-2 uppercase tracking-wide">Latency timeline</p>
          <div className="flex flex-col gap-1">
            {steps.map((s, i) => (
              <button
                key={i}
                onClick={() => setCurrent(i)}
                className="flex items-center gap-2 w-full"
              >
                <span className="text-xs text-gray-400 w-4 text-right">{i + 1}</span>
                <div className="flex-1 h-4 bg-gray-100 rounded overflow-hidden">
                  <div
                    className="h-full rounded transition-all"
                    style={latencyBar(s.latency_ms, maxLatency)}
                  />
                </div>
                <span className="text-xs text-gray-500 w-12 text-right">
                  {s.latency_ms < 1000 ? `${Math.round(s.latency_ms)}ms` : `${(s.latency_ms / 1000).toFixed(1)}s`}
                </span>
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Right panel: step detail */}
      <div className="col-span-2 border border-gray-200 rounded-xl p-4 bg-white flex flex-col gap-4">
        {/* Header */}
        <div className="flex items-start justify-between">
          <div>
            <h3 className="font-semibold text-gray-900 text-sm">
              Step {step.step_index + 1} / {steps.length}: <span className="text-purple-700">{step.node_name}</span>
            </h3>
            {step.otel_trace_id && jaegerUrl && (
              <a
                href={`${jaegerUrl}/trace/${step.otel_trace_id}`}
                target="_blank"
                rel="noopener noreferrer"
                className="text-xs text-blue-500 hover:underline mt-0.5 block"
              >
                View in Jaeger →
              </a>
            )}
          </div>
          <span className={clsx("text-xs px-2 py-0.5 rounded-full font-medium", latencyColor(step.latency_ms))}>
            {Math.round(step.latency_ms)}ms
          </span>
        </div>

        {/* Stats row */}
        <div className="flex gap-4 text-xs text-gray-600">
          <span className="flex items-center gap-1">
            <Clock className="w-3 h-3" />{Math.round(step.latency_ms)}ms
          </span>
          <span className="flex items-center gap-1">
            <Zap className="w-3 h-3" />{step.tokens_used} tokens
          </span>
          <span className="flex items-center gap-1">
            <DollarSign className="w-3 h-3" />${step.cost_usd.toFixed(4)}
          </span>
        </div>

        {/* Latency bar */}
        <div className="h-2 bg-gray-100 rounded-full overflow-hidden">
          <div className="h-full rounded-full transition-all" style={latencyBar(step.latency_ms, maxLatency)} />
        </div>

        {/* Error */}
        {step.error && (
          <div className="bg-red-50 border border-red-200 rounded-lg p-3 text-xs text-red-700">
            {step.error}
          </div>
        )}

        {/* Tool calls */}
        {step.tool_calls.length > 0 && (
          <div>
            <p className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-2">Tool calls</p>
            <div className="flex flex-col gap-2">
              {step.tool_calls.map((tc, i) => (
                <ToolCallCard key={i} tc={tc} />
              ))}
            </div>
          </div>
        )}

        {/* State diff */}
        {Object.keys(step.state_diff).length > 0 && (
          <div>
            <p className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-2">State changes</p>
            <div className="bg-gray-50 rounded-lg p-3 text-xs font-mono overflow-auto max-h-40">
              {Object.entries(step.state_diff).map(([key, diff]: [string, any]) => (
                <div key={key} className="mb-1">
                  <span className="text-purple-600 font-semibold">{key}</span>
                  <span className="text-red-500 line-through ml-2">{JSON.stringify(diff.before)?.slice(0, 60)}</span>
                  <span className="text-green-600 ml-2">{JSON.stringify(diff.after)?.slice(0, 60)}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* State snapshot */}
        <div>
          <p className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-2">State snapshot</p>
          <pre className="bg-gray-50 rounded-lg p-3 text-xs overflow-auto max-h-32 text-gray-700">
            {JSON.stringify(step.state_snapshot, null, 2).slice(0, 800)}
          </pre>
        </div>

        {/* Navigation */}
        <div className="flex gap-2 mt-auto pt-2 border-t border-gray-100">
          <button
            onClick={() => setCurrent(Math.max(0, current - 1))}
            disabled={current === 0}
            className="flex items-center gap-1 px-3 py-1.5 text-xs border border-gray-200 rounded-lg hover:bg-gray-50 disabled:opacity-40"
          >
            <ChevronLeft className="w-3 h-3" /> Prev
          </button>
          <button
            onClick={() => setCurrent(Math.min(steps.length - 1, current + 1))}
            disabled={current === steps.length - 1}
            className="flex items-center gap-1 px-3 py-1.5 text-xs border border-gray-200 rounded-lg hover:bg-gray-50 disabled:opacity-40"
          >
            Next <ChevronRight className="w-3 h-3" />
          </button>
          <button
            onClick={async () => {
              for (let i = 0; i < steps.length; i++) {
                setCurrent(i);
                await new Promise((r) => setTimeout(r, 600));
              }
            }}
            className="flex items-center gap-1 px-3 py-1.5 text-xs bg-purple-600 text-white rounded-lg hover:bg-purple-700"
          >
            <Play className="w-3 h-3" /> Play
          </button>
        </div>
      </div>
    </div>
  );
}

function ToolCallCard({ tc }: { tc: ToolCall }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="border border-gray-200 rounded-lg overflow-hidden">
      <button
        onClick={() => setOpen(!open)}
        className="w-full flex items-center justify-between px-3 py-2 text-xs bg-gray-50 hover:bg-gray-100 text-left"
      >
        <span className="font-mono font-semibold text-purple-700">{tc.name}</span>
        <span className="text-gray-400">{open ? "▲" : "▼"}</span>
      </button>
      {open && (
        <div className="p-3 text-xs font-mono">
          <p className="text-gray-500 mb-1">args:</p>
          <pre className="text-gray-700 bg-gray-50 rounded p-2 overflow-auto max-h-24">
            {JSON.stringify(tc.args, null, 2)}
          </pre>
          {tc.result !== null && tc.result !== undefined && (
            <>
              <p className="text-gray-500 mt-2 mb-1">result:</p>
              <pre className="text-green-700 bg-green-50 rounded p-2 overflow-auto max-h-24">
                {typeof tc.result === "string" ? tc.result : JSON.stringify(tc.result, null, 2)}
              </pre>
            </>
          )}
        </div>
      )}
    </div>
  );
}