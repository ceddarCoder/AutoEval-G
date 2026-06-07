"use client";
import { Wrench, FileText, Brain } from "lucide-react";
import clsx from "clsx";

interface Score {
  run_id: string;
  test_case_id: string;
  llm_judge_score: number;
  llm_judge_reasoning: string;
  tool_call_accuracy: number;
  trajectory_completeness: number;
  overall_score: number;
  passed: boolean;
}

interface TestCase {
  id: string;
  input: string;
  expected_tools: string[];
  expected_output_contains: string[];
}

interface Props {
  score: Score;
  testCase: TestCase;
}

export default function RunScoreDetails({ score, testCase }: Props) {
  const toolAccuracy = score.tool_call_accuracy * 100;
  const outputScore = score.trajectory_completeness * 100;
  const judgeScore = score.llm_judge_score * 100;
  const overall = score.overall_score * 100;

  return (
    <div className="border border-gray-200 rounded-xl bg-white p-4 space-y-4">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-gray-800">Evaluation Results</h3>
        <div className={clsx(
          "text-xs font-bold px-2 py-0.5 rounded-full",
          score.passed ? "bg-green-100 text-green-700" : "bg-red-100 text-red-700"
        )}>
          {score.passed ? "PASSED" : "FAILED"} · {overall.toFixed(0)}%
        </div>
      </div>

      <div className="space-y-1">
        <div className="flex justify-between text-xs text-gray-500">
          <span>Overall score</span>
          <span>{overall.toFixed(0)}%</span>
        </div>
        <div className="h-2 bg-gray-100 rounded-full overflow-hidden">
          <div className="h-full bg-purple-600 rounded-full" style={{ width: `${overall}%` }} />
        </div>
      </div>

      <div className="grid grid-cols-3 gap-3 pt-2">
        <div className="text-center space-y-1">
          <div className="flex justify-center"><Wrench className="w-4 h-4 text-blue-500" /></div>
          <div className="text-lg font-bold">{toolAccuracy.toFixed(0)}%</div>
          <div className="text-xs text-gray-500">Tool accuracy</div>
          <div className="text-xs text-gray-400">Expected: {testCase.expected_tools.join(", ") || "none"}</div>
        </div>
        <div className="text-center space-y-1">
          <div className="flex justify-center"><FileText className="w-4 h-4 text-green-500" /></div>
          <div className="text-lg font-bold">{outputScore.toFixed(0)}%</div>
          <div className="text-xs text-gray-500">Keyword match</div>
          <div className="text-xs text-gray-400">Expected: {testCase.expected_output_contains.join(", ") || "none"}</div>
        </div>
        <div className="text-center space-y-1">
          <div className="flex justify-center"><Brain className="w-4 h-4 text-purple-500" /></div>
          <div className="text-lg font-bold">{judgeScore.toFixed(0)}%</div>
          <div className="text-xs text-gray-500">LLM judge</div>
        </div>
      </div>

      {score.llm_judge_reasoning && (
        <div className="bg-gray-50 rounded-lg p-3 text-xs text-gray-600">
          <span className="font-semibold">Judge reasoning:</span> {score.llm_judge_reasoning}
        </div>
      )}

      <details className="text-xs text-gray-500">
        <summary className="cursor-pointer">View details</summary>
        <div className="mt-2 pl-2 border-l-2 border-gray-200">
          <p>Tool accuracy: {score.tool_call_accuracy.toFixed(2)} (expected: {testCase.expected_tools.join(", ")})</p>
          <p>Keyword score: {score.trajectory_completeness.toFixed(2)} (expected: {testCase.expected_output_contains.join(", ")})</p>
          <p>LLM judge: {score.llm_judge_score.toFixed(2)}</p>
          <p>Overall formula: 0.5*LLM + 0.3*tools + 0.2*keywords</p>
        </div>
      </details>
    </div>
  );
}