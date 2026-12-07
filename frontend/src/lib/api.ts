export type Role = "viewer" | "editor" | "owner";
export interface User { id: string; email: string }
export interface Project { id: string; name: string; role: Role }
export interface Column { name: string; type: string }
export interface Version {
  id: string; name: string; number: number; rows: number;
  columns: Column[]; parent_id: string | null;
}
export type Scalar = string | number | boolean;
export type Step = { id: string; op: string; enabled?: boolean } & Record<string, unknown>;
export interface Pipeline { schema_version?: 1; steps: Step[] }
export interface Condition { column: string; operator: string; value?: Scalar | Scalar[] }
export interface ChartSpec {
  type: "bar" | "line" | "pie" | "scatter" | "histogram";
  x: string; y?: string | null; series?: string | null;
  aggregation: string; filters: Condition[];
}
export type Point = { x: Scalar | null; y: number | null; series?: string | null; count?: number };
export interface ChartData { data: Point[]; truncated: boolean }
export interface SavedChart { id: string; name: string; version_id: string; spec: ChartSpec }
export interface SavedPipeline { id: string; name: string; definition: Pipeline }
export interface Issue {
  kind: string; column: string | null; message: string;
  fix: (Record<string, unknown> & { op: string }) | null;
}
export interface ColumnProfile {
  name: string; type: string; kind: string; nulls: number; null_percent: number;
  unique: number; outliers?: number; stats?: Record<string, Scalar | null>;
  distribution?: { label: string; count: number }[];
}
export interface Profile {
  rows: number; column_count: number; duplicate_rows: number;
  columns: ColumnProfile[]; issues: Issue[];
  correlation: { columns: string[]; matrix: (number | null)[][] };
}
export interface Preview {
  columns: Column[]; rows: Record<string, Scalar | null>[];
  sample_rows: number; sampled: boolean;
}

export class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly stepId?: string) {
    super(message);
  }
}

async function failure(response: Response): Promise<ApiError> {
  let message = `request failed (${response.status})`;
  let stepId: string | undefined;
  try {
    const { detail } = (await response.json()) as { detail: unknown };
    if (typeof detail === "string") message = detail;
    else if (Array.isArray(detail)) {
      message = (detail as { msg: string; loc: (string | number)[] }[])
        .map((item) => `${item.loc.slice(1).join(".")}: ${item.msg}`)
        .join("; ");
    } else if (detail && typeof detail === "object") {
      const body = detail as { message: string; step_id?: string };
      message = body.message;
      stepId = body.step_id;
    }
  } catch {
    // The body was not JSON; keep the status message.
  }
  return new ApiError(message, response.status, stepId);
}

async function send(path: string, method: string, body?: unknown): Promise<Response> {
  const isForm = body instanceof FormData;
  const response = await fetch(`/api${path}`, {
    method,
    headers: body === undefined || isForm ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
  });
  if (!response.ok) throw await failure(response);
  return response;
}

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await send(path, method, body);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export async function download(path: string, body?: unknown): Promise<void> {
  const response = await send(path, body === undefined ? "GET" : "POST", body);
  const name = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition") ?? "");
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = name?.[1] ?? "download";
  link.click();
  URL.revokeObjectURL(url);
}

export const errorText = (error: unknown): string =>
  error instanceof Error ? error.message : "unexpected error";

export interface Job {
  status: string; error: string | null;
  result_version_id: string | null; result_model_id: string | null;
}

/** Poll a background job until it finishes; throws with the job's message. */
export async function waitForJob(started: { job_id: string }): Promise<Job> {
  for (;;) {
    const job = await api<Job>(`/jobs/${started.job_id}`);
    if (job.status === "failed") throw new Error(job.error ?? "the job failed");
    if (job.status === "done") return job;
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
}
