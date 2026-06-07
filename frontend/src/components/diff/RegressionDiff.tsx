"use client";
import { useState } from "react";
import { TrendingUp, TrendingDown, Minus } from "lucide-react";
import clsx from "clsx";

interface Run {
  run_id: string;
  test_case_id: string;
  steps: any[];
  final_output: string;
  total_latency_ms: number;
  error?: string;
}

interface Score {
  run_id: string;
  overall_score: number;
  passed: boolean;
  llm_judge_reasoning: string;
}

interface Props {
  jobA: { trajectories: Run[]; scores: Score[] };
  jobB: { trajectories: Run[]; scores: Score[] };
}

export default function RegressionDiff({ jobA, jobB }: Props) {
  const [selectedIndex, setSelectedIndex] = useState(0);

  const pairs = jobA.trajectories.map((trajA, i) => {
    const trajB = jobB.trajectories[i];
    const scoreA = jobA.scores.find((s) => s.run_id === trajA.run_id);
    const scoreB = jobB.scores.find((s) => s.run_id === trajB?.run_id);
    return { trajA, trajB, scoreA, scoreB };
  });

  const pair = pairs[selectedIndex];
  if (!pair) return null;

  const scoreDelta = (pair.scoreB?.overall_score || 0) - (pair.scoreA?.overall_score || 0);
  const latencyDelta = (pair.trajB?.total_latency_ms || 0) - pair.trajA.total_latency_ms;

  return (
    <div className="flex flex-col gap-4">
      {/* Run selector */}
      <div className="flex gap-2 overflow-x-auto pb-1">
        {pairs.map((p, i) => {
          const delta = (p.scoreB?.overall_score || 0) - (p.scoreA?.overall_score || 0);
          return (
            <button
              key={i}
              onClick={() => setSelectedIndex(i)}
              className={clsx(
                "flex-shrink-0 px-3 py-1.5 text-xs rounded-lg border transition-all",
                i === selectedIndex ? "bg-purple-50 border-purple-300 font-medium" : "border-gray-200 hover:bg-gray-50"
              )}
            >
              Run {i + 1}
              {delta > 0.05 ? <span className="ml-1 text-green-600">+</span> :
               delta < -0.05 ? <span className="ml-1 text-red-600">−</span> : null}
            </button>
          );
        })}
      </div>

      {/* Delta summary */}
      <div className="grid grid-cols-2 gap-3">
        <DeltaCard
          label="Score"
          a={pair.scoreA?.overall_score || 0}
          b={pair.scoreB?.overall_score || 0}
          format={(v) => `${(v * 100).toFixed(0)}%`}
          higherIsBetter
        />
        <DeltaCard
          label="Latency"
          a={pair.trajA.total_latency_ms}
          b={pair.trajB?.total_latency_ms || 0}
          format={(v) => `${Math.round(v)}ms`}
          higherIsBetter={false}
        />
      </div>

      {/* Step-by-step diff */}
      <div className="grid grid-cols-2 gap-3">
        <StepList label="Version A" steps={pair.trajA.steps} />
        <StepList label="Version B" steps={pair.trajB?.steps || []} />
      </div>
    </div>
  );
}

function DeltaCard({ label, a, b, format, higherIsBetter }: any) {
  const delta = b - a;
  const improved = higherIsBetter ? delta > 0.05 : delta < -50;
  const degraded = higherIsBetter ? delta < -0.05 : delta > 50;

  return (
    <div className={clsx(
      "border rounded-xl p-3",
      improved ? "border-green-200 bg-green-50" :
      degraded ? "border-red-200 bg-red-50" : "border-gray-200 bg-white"
    )}>
      <p className="text-xs text-gray-500 mb-1">{label}</p>
      <div className="flex items-center gap-2">
        <span className="text-sm font-semibold text-gray-600 line-through">{format(a)}</span>
        <span className="text-base font-bold text-gray-900">{format(b)}</span>
        {improved && <TrendingUp className="w-4 h-4 text-green-600" />}
        {degraded && <TrendingDown className="w-4 h-4 text-red-600" />}
        {!improved && !degraded && <Minus className="w-4 h-4 text-gray-400" />}
      </div>
    </div>
  );
}

function StepList({ label, steps }: { label: string; steps: any[] }) {
  return (
    <div className="border border-gray-200 rounded-xl p-3 bg-white">
      <p className="text-xs font-medium text-gray-500 mb-2">{label}</p>
      <div className="flex flex-col gap-1">
        {steps.map((s, i) => (
          <div key={i} className="flex items-center gap-2 text-xs py-1 border-b border-gray-50 last:border-0">
            <span className={clsx(
              "w-2 h-2 rounded-full flex-shrink-0",
              s.status === "complete" ? "bg-green-400" :
              s.status === "error" ? "bg-red-400" : "bg-gray-300"
            )} />
            <span className="flex-1 truncate text-gray-700">{s.node_name}</span>
            <span className={clsx(
              "font-mono",
              s.latency_ms > 1000 ? "text-red-500" : s.latency_ms > 500 ? "text-yellow-500" : "text-green-600"
            )}>
              {Math.round(s.latency_ms)}ms
            </span>
          </div>
        ))}
        {!steps.length && <p className="text-xs text-gray-400 italic">No steps</p>}
      </div>
    </div>
  );
}
