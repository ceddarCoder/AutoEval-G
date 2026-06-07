"use client";
import { useState, useEffect, useCallback } from "react";
import { submitJob, listJobs, getJob, getMetrics, createJobSocket, deleteJob, deleteMultipleJobs, uploadAgentRepo, submitJobWithRepo } from "@/lib/api";
import TrajectoryReplay from "@/components/replay/TrajectoryReplay";
import BottleneckPanel from "@/components/replay/BottleneckPanel";
import MetricsDashboard from "@/components/metrics/MetricsDashboard";
import RegressionDiff from "@/components/diff/RegressionDiff";
import RunScoreDetails from "@/components/replay/RunScoreDetails";
import { Play, RefreshCw, Activity, BarChart2, GitCompare, Loader2, Trash2, CheckSquare, Square, X } from "lucide-react";
import clsx from "clsx";

type Tab = "replay" | "metrics" | "diff";

export default function Dashboard() {
  const [tab, setTab] = useState<Tab>("replay");
  const [jobs, setJobs] = useState<any[]>([]);
  const [selectedJob, setSelectedJob] = useState<any>(null);
  const [metrics, setMetrics] = useState<any[]>([]);
  // Legacy mode
  const [agentPath, setAgentPath] = useState("react_agent.py");
  // New upload mode
  const [selectedZip, setSelectedZip] = useState<File | null>(null);
  const [entryPoint, setEntryPoint] = useState("agent.py");
  const [uploading, setUploading] = useState(false);
  const [nRuns, setNRuns] = useState(5);
  const [submitting, setSubmitting] = useState(false);
  const [liveSteps, setLiveSteps] = useState<any[]>([]);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [selectedRunIdx, setSelectedRunIdx] = useState(0);
  const [diffJobA, setDiffJobA] = useState<any>(null);
  const [diffJobB, setDiffJobB] = useState<any>(null);

  // Delete-related state
  const [selectedJobs, setSelectedJobs] = useState<Set<string>>(new Set());
  const [isDeleting, setIsDeleting] = useState(false);
  const [showConfirmDialog, setShowConfirmDialog] = useState(false);

  const loadJobs = useCallback(async () => {
    try { setJobs(await listJobs()); } catch {}
  }, []);

  const loadMetrics = useCallback(async () => {
    try { setMetrics(await getMetrics()); } catch {}
  }, []);

  useEffect(() => { loadJobs(); loadMetrics(); }, []);

  // Selection handlers
  const toggleJobSelection = (jobId: string) => {
    const newSelection = new Set(selectedJobs);
    if (newSelection.has(jobId)) {
      newSelection.delete(jobId);
    } else {
      newSelection.add(jobId);
    }
    setSelectedJobs(newSelection);
  };

  const toggleSelectAll = () => {
    if (selectedJobs.size === jobs.length) {
      setSelectedJobs(new Set());
    } else {
      setSelectedJobs(new Set(jobs.map(j => j.id)));
    }
  };

  const handleDeleteSelected = async () => {
    setIsDeleting(true);
    try {
      await deleteMultipleJobs(Array.from(selectedJobs));
      await loadJobs();
      setSelectedJobs(new Set());
      if (selectedJob && selectedJobs.has(selectedJob.id)) {
        setSelectedJob(null);
      }
    } catch (error) {
      console.error("Failed to delete jobs:", error);
    } finally {
      setIsDeleting(false);
      setShowConfirmDialog(false);
    }
  };

  const handleDeleteSingleJob = async (jobId: string, event: React.MouseEvent) => {
    event.stopPropagation();
    if (confirm("Delete this job? This action cannot be undone.")) {
      try {
        await deleteJob(jobId);
        await loadJobs();
        if (selectedJob?.id === jobId) {
          setSelectedJob(null);
        }
      } catch (error) {
        console.error("Failed to delete job:", error);
      }
    }
  };

  async function handleSubmit() {
    if (!selectedZip && !agentPath) {
      alert("Please either select a ZIP file or enter an agent path.");
      return;
    }
    setSubmitting(true);
    setLiveSteps([]);

    try {
      let job_id: string;
      if (selectedZip) {
        setUploading(true);
        const { repo_id } = await uploadAgentRepo(selectedZip, entryPoint);
        setUploading(false);
        const result = await submitJobWithRepo(repo_id, nRuns, entryPoint);
        job_id = result.job_id;
      } else {
        const result = await submitJob(agentPath, nRuns);
        job_id = result.job_id;
      }
      await loadJobs();

      // WebSocket connection for live updates
      const ws = createJobSocket(job_id, (msg) => {
        if (msg.type === "step_complete") {
          setLiveSteps((prev) => [...prev, msg.data.step]);
          setActiveRunId(msg.data.run_id);
        }
        if (msg.type === "job_complete") {
          ws.close();
          getJob(job_id).then((job) => {
            setSelectedJob(job);
            loadJobs();
            loadMetrics();
            setSubmitting(false);
          });
        }
      });
    } catch (e) {
      console.error(e);
      setSubmitting(false);
      setUploading(false);
    }
  }

  const currentRun = selectedJob?.trajectories?.[selectedRunIdx];
  const currentSteps = currentRun?.steps || liveSteps;
  const bottlenecks = selectedJob?.bottlenecks || [];
  const failureClusters = selectedJob?.failure_clusters || [];

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Header (unchanged) */}
      <header className="bg-white border-b border-gray-200 px-6 py-3 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Activity className="w-5 h-5 text-purple-600" />
          <span className="font-semibold text-gray-900">AutoEval-G</span>
          {selectedJob && (
            <span className="text-xs text-gray-500 font-mono">
              {selectedJob.agent_path} · {selectedJob.status}
            </span>
          )}
        </div>
        {selectedJob && (
          <div className="flex items-center gap-3">
            <span className={clsx(
              "text-xs px-2 py-1 rounded-full font-medium",
              selectedJob.status === "complete" ? "bg-green-100 text-green-700" :
              selectedJob.status === "failed" ? "bg-red-100 text-red-700" :
              "bg-yellow-100 text-yellow-700"
            )}>
              {selectedJob.status}
            </span>
            <span className="text-sm text-gray-600">
              {Math.round(selectedJob.pass_rate * 100)}% pass rate
            </span>
          </div>
        )}
      </header>

      <div className="flex h-[calc(100vh-57px)]">
        {/* Sidebar */}
        <aside className="w-64 bg-white border-r border-gray-200 flex flex-col p-3 gap-3 overflow-hidden">
          {/* New eval run section with file upload and legacy fallback */}
          <div className="border border-gray-200 rounded-xl p-3 flex flex-col gap-2">
            <p className="text-xs font-medium text-gray-600">New eval run</p>
            
            {/* ZIP file upload (optional) */}
            <div className="flex flex-col gap-1">
              <label className="text-xs text-gray-500">Upload agent (ZIP) – optional</label>
              <input
                type="file"
                accept=".zip"
                onChange={(e) => setSelectedZip(e.target.files?.[0] || null)}
                className="text-xs border border-gray-200 rounded-lg px-2 py-1.5"
              />
              {selectedZip && (
                <p className="text-xs text-green-600 truncate">Selected: {selectedZip.name}</p>
              )}
            </div>
            
            {/* Entry point (only for ZIP upload) */}
            <div className="flex flex-col gap-1">
              <label className="text-xs text-gray-500">Entry file (inside ZIP)</label>
              <input
                type="text"
                value={entryPoint}
                onChange={(e) => setEntryPoint(e.target.value)}
                placeholder="agent.py"
                className="text-xs border border-gray-200 rounded-lg px-2 py-1.5 font-mono"
              />
            </div>
            
            <div className="border-t border-gray-100 my-1"></div>
            
            {/* Legacy agent path (fallback) */}
            <div className="flex flex-col gap-1">
              <label className="text-xs text-gray-500">Or provide agent path (legacy)</label>
              <input
                value={agentPath}
                onChange={(e) => setAgentPath(e.target.value)}
                placeholder="agents/react_agent.py"
                className="text-xs border border-gray-200 rounded-lg px-2 py-1.5 font-mono"
              />
            </div>
            
            {/* Number of runs */}
            <div className="flex items-center gap-2">
              <label className="text-xs text-gray-500">Runs</label>
              <input
                type="number"
                value={nRuns}
                onChange={(e) => setNRuns(Number(e.target.value))}
                min={1} max={50}
                className="w-14 text-xs border border-gray-200 rounded-lg px-2 py-1 text-center focus:outline-none focus:ring-1 focus:ring-purple-300"
              />
            </div>
            
            <button
              onClick={handleSubmit}
              disabled={submitting || (!selectedZip && !agentPath)}
              className="flex items-center justify-center gap-1.5 bg-purple-600 text-white text-xs py-1.5 rounded-lg hover:bg-purple-700 disabled:opacity-60 transition-all"
            >
              {submitting ? (uploading ? "Uploading..." : <Loader2 className="w-3 h-3 animate-spin" />) : <Play className="w-3 h-3" />}
              {submitting ? (uploading ? "Uploading..." : "Running...") : "Run eval"}
            </button>
          </div>

          {/* Job list with delete functionality (unchanged) */}
          <div className="flex-1 overflow-y-auto">
            <div className="flex items-center justify-between mb-1.5">
              <p className="text-xs font-medium text-gray-500">Recent jobs</p>
              <div className="flex gap-1">
                {selectedJobs.size > 0 && (
                  <button
                    onClick={() => setShowConfirmDialog(true)}
                    disabled={isDeleting}
                    className="text-red-500 hover:text-red-700 transition-colors"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}
                <button onClick={loadJobs} className="text-gray-400 hover:text-gray-600">
                  <RefreshCw className="w-3 h-3" />
                </button>
              </div>
            </div>
            
            {/* Select all checkbox */}
            {jobs.length > 0 && (
              <button
                onClick={toggleSelectAll}
                className="flex items-center gap-1.5 px-2 py-1 mb-1 text-xs text-gray-500 hover:text-gray-700 w-full"
              >
                {selectedJobs.size === jobs.length ? (
                  <CheckSquare className="w-3 h-3" />
                ) : (
                  <Square className="w-3 h-3" />
                )}
                {selectedJobs.size === jobs.length ? "Deselect all" : "Select all"}
              </button>
            )}
            
            <div className="flex flex-col gap-1">
              {jobs.map((j) => (
                <div key={j.id} className="relative group">
                  <button
                    onClick={() => { 
                      getJob(j.id).then(setSelectedJob); 
                      setSelectedRunIdx(0); 
                      setLiveSteps([]); 
                    }}
                    className={clsx(
                      "text-left px-2 py-1.5 rounded-lg text-xs transition-all w-full",
                      selectedJob?.id === j.id ? "bg-purple-50 border border-purple-200" : "hover:bg-gray-50"
                    )}
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            toggleJobSelection(j.id);
                          }}
                          className="text-gray-400 hover:text-purple-600"
                        >
                          {selectedJobs.has(j.id) ? (
                            <CheckSquare className="w-3 h-3 text-purple-600" />
                          ) : (
                            <Square className="w-3 h-3" />
                          )}
                        </button>
                        <p className="font-mono truncate text-gray-700">{j.agent_path}</p>
                      </div>
                      <button
                        onClick={(e) => handleDeleteSingleJob(j.id, e)}
                        className="opacity-0 group-hover:opacity-100 text-gray-400 hover:text-red-500 transition-all"
                      >
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </div>
                    <p className="text-gray-400 flex items-center gap-1 mt-0.5 ml-5">
                      <span className={clsx(
                        "inline-block w-1.5 h-1.5 rounded-full",
                        j.status === "complete" ? "bg-green-400" : j.status === "failed" ? "bg-red-400" : "bg-yellow-400"
                      )} />
                      {Math.round(j.pass_rate * 100)}% · {Math.round(j.avg_latency_ms)}ms
                      <span className="text-xs text-gray-300 ml-1">{new Date(j.created_at).toLocaleDateString()}</span>
                    </p>
                  </button>
                </div>
              ))}
            </div>
          </div>
        </aside>

        {/* Main content (unchanged) */}
        <main className="flex-1 overflow-y-auto p-4 flex flex-col gap-4">
          {/* Tabs (unchanged) */}
          <div className="flex gap-1 bg-white border border-gray-200 rounded-xl p-1 w-fit">
            {([
              { id: "replay", icon: Activity, label: "Replay" },
              { id: "metrics", icon: BarChart2, label: "Metrics" },
              { id: "diff", icon: GitCompare, label: "Regression diff" },
            ] as const).map(({ id, icon: Icon, label }) => (
              <button
                key={id}
                onClick={() => setTab(id)}
                className={clsx(
                  "flex items-center gap-1.5 px-3 py-1.5 text-xs rounded-lg transition-all",
                  tab === id ? "bg-purple-600 text-white" : "text-gray-600 hover:bg-gray-50"
                )}
              >
                <Icon className="w-3.5 h-3.5" />
                {label}
              </button>
            ))}
          </div>

          {tab === "replay" && (
            <>
              {/* Run selector (unchanged) */}
              {selectedJob?.trajectories?.length > 0 && (
                <div className="flex gap-2 items-center flex-wrap">
                  <span className="text-xs text-gray-500">Run:</span>
                  {selectedJob.trajectories.map((_: any, i: number) => {
                    const score = selectedJob.scores?.[i];
                    return (
                      <button
                        key={i}
                        onClick={() => { setSelectedRunIdx(i); setLiveSteps([]); }}
                        className={clsx(
                          "text-xs px-2 py-1 rounded-lg border transition-all",
                          i === selectedRunIdx ? "bg-purple-50 border-purple-300 font-medium" : "border-gray-200 hover:bg-gray-50"
                        )}
                      >
                        {i + 1} {score ? (score.passed ? "✓" : "✗") : ""}
                      </button>
                    );
                  })}
                </div>
              )}

              {/* Live indicator (unchanged) */}
              {submitting && liveSteps.length > 0 && (
                <div className="flex items-center gap-2 text-xs text-purple-600 bg-purple-50 border border-purple-200 rounded-lg px-3 py-2">
                  <span className="w-2 h-2 rounded-full bg-purple-500 animate-pulse" />
                  Live trace · {liveSteps.length} steps captured
                </div>
              )}

              {currentSteps.length > 0 ? (
                <>
                  <TrajectoryReplay steps={currentSteps} jaegerUrl="http://localhost:16686" />
                  {currentRun && selectedJob?.scores && selectedJob.test_cases && (
                    <RunScoreDetails
                      score={selectedJob.scores[selectedRunIdx]}
                      testCase={selectedJob.test_cases.find((tc: any) => tc.id === currentRun.test_case_id)}
                    />
                  )}
                  {bottlenecks.length > 0 && <BottleneckPanel bottlenecks={bottlenecks} />}
                  {failureClusters.length > 0 && (
                    <div className="border border-gray-200 rounded-xl p-4 bg-white">
                      <h3 className="text-sm font-semibold text-gray-800 mb-3">Failure clusters</h3>
                      <div className="flex flex-col gap-2">
                        {failureClusters.map((c: any) => (
                          <div key={c.cluster_id} className="flex items-center gap-3 text-xs">
                            <span className="bg-red-100 text-red-700 px-2 py-0.5 rounded-full font-semibold">
                              {c.size}
                            </span>
                            <span className="font-medium text-gray-700">{c.label}</span>
                            <span className="text-gray-400 truncate">{c.representative_error?.slice(0, 80)}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </>
              ) : (
                <div className="flex-1 flex items-center justify-center text-gray-400 text-sm">
                  {submitting ? "Waiting for first step..." : "Submit a job or select one from the sidebar."}
                </div>
              )}
            </>
          )}

          {tab === "metrics" && <MetricsDashboard metrics={metrics} />}

          {tab === "diff" && (
            <div className="flex flex-col gap-3">
              <div className="flex gap-3">
                <select
                  onChange={(e) => getJob(e.target.value).then(setDiffJobA)}
                  className="text-xs border border-gray-200 rounded-lg px-2 py-1.5 flex-1"
                >
                  <option value="">Select job A</option>
                  {jobs.filter(j => j.status === "complete").map((j) => (
                    <option key={j.id} value={j.id}>{j.agent_path} ({j.id.slice(0,8)})</option>
                  ))}
                </select>
                <select
                  onChange={(e) => getJob(e.target.value).then(setDiffJobB)}
                  className="text-xs border border-gray-200 rounded-lg px-2 py-1.5 flex-1"
                >
                  <option value="">Select job B</option>
                  {jobs.filter(j => j.status === "complete").map((j) => (
                    <option key={j.id} value={j.id}>{j.agent_path} ({j.id.slice(0,8)})</option>
                  ))}
                </select>
              </div>
              {diffJobA && diffJobB ? (
                <RegressionDiff jobA={diffJobA} jobB={diffJobB} />
              ) : (
                <p className="text-sm text-gray-400 text-center py-8">Select two completed jobs to compare.</p>
              )}
            </div>
          )}
        </main>
      </div>

      {/* Confirmation Dialog (unchanged) */}
      {showConfirmDialog && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-xl p-6 max-w-md w-full mx-4">
            <div className="flex justify-between items-center mb-4">
              <h3 className="text-lg font-semibold text-gray-900">Delete Jobs</h3>
              <button onClick={() => setShowConfirmDialog(false)} className="text-gray-400 hover:text-gray-600">
                <X className="w-5 h-5" />
              </button>
            </div>
            <p className="text-gray-600 mb-6">
              Are you sure you want to delete {selectedJobs.size} job{selectedJobs.size !== 1 ? 's' : ''}? 
              This action cannot be undone.
            </p>
            <div className="flex gap-3 justify-end">
              <button
                onClick={() => setShowConfirmDialog(false)}
                className="px-4 py-2 text-sm border border-gray-200 rounded-lg hover:bg-gray-50"
              >
                Cancel
              </button>
              <button
                onClick={handleDeleteSelected}
                disabled={isDeleting}
                className="px-4 py-2 text-sm bg-red-600 text-white rounded-lg hover:bg-red-700 disabled:opacity-50"
              >
                {isDeleting ? "Deleting..." : `Delete ${selectedJobs.size} Job${selectedJobs.size !== 1 ? 's' : ''}`}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}