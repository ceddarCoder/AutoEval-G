const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const WS_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000";
const API_KEY = process.env.NEXT_PUBLIC_API_KEY || "dev-secret-key";

const headers = () => ({ "Content-Type": "application/json", "x-api-key": API_KEY });

export async function uploadAgentRepo(file: File, entryPoint: string = "agent.py"): Promise<{ repo_id: string; entry_point: string }> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("entry_point", entryPoint);
  
  const res = await fetch(`${API_URL}/upload-agent-repo`, {
    method: "POST",
    headers: { "x-api-key": API_KEY },
    body: formData,
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function submitJobWithRepo(repoId: string, nRuns: number, entryPoint: string = "agent.py") {
  const res = await fetch(`${API_URL}/jobs`, {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({ agent_repo_id: repoId, n_runs: nRuns, entry_point: entryPoint }),
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function submitJob(agentPath: string, nRuns: number) {
  const res = await fetch(`${API_URL}/jobs`, {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({ agent_path: agentPath, n_runs: nRuns }),
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function getJob(jobId: string) {
  const res = await fetch(`${API_URL}/jobs/${jobId}`, { headers: headers() });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function listJobs() {
  const res = await fetch(`${API_URL}/jobs`, { headers: headers() });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function getMetrics() {
  const res = await fetch(`${API_URL}/metrics`, { headers: headers() });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

// Add these delete functions
export async function deleteJob(jobId: string): Promise<void> {
  const res = await fetch(`${API_URL}/jobs/${jobId}`, {
    method: "DELETE",
    headers: headers(),
  });
  if (!res.ok) throw new Error(await res.text());
}

export async function deleteMultipleJobs(jobIds: string[]): Promise<{ deleted_count: number }> {
  const res = await fetch(`${API_URL}/jobs`, {
    method: "DELETE",
    headers: headers(),
    body: JSON.stringify(jobIds),
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function cleanupOldJobs(daysOld: number = 30): Promise<{ deleted_count: number }> {
  const res = await fetch(`${API_URL}/jobs/cleanup/old?days_old=${daysOld}`, {
    method: "DELETE",
    headers: headers(),
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export function createJobSocket(jobId: string, onMessage: (msg: any) => void): WebSocket {
  const ws = new WebSocket(`${WS_URL}/ws/${jobId}`);
  ws.onmessage = (e) => {
    try { onMessage(JSON.parse(e.data)); } catch {}
  };
  return ws;
}