"use client";

import { useCallback, useEffect, useState } from "react";
import {
  api, ApiError, Column, download, errorText, Pipeline, Preview, SavedPipeline, Step, Version,
} from "@/lib/api";
import { describe, OPERATIONS } from "@/lib/steps";
import DataTable from "./DataTable";
import StepForm from "./StepForm";

export interface History { past: Step[][]; steps: Step[]; future: Step[][] }

export const push = (h: History, steps: Step[]): History =>
  ({ past: [...h.past.slice(-99), h.steps], steps, future: [] });

export default function CleanTab({ projectId, version, datasets, history, setHistory, canEdit,
  onCreated }: {
  projectId: string; version: Version; datasets: Version[]; history: History;
  setHistory: (h: History) => void; canEdit: boolean; onCreated: (id: string) => Promise<void>;
}) {
  const [preview, setPreview] = useState<Preview>();
  const [error, setError] = useState<{ message: string; stepId?: string }>();
  const [status, setStatus] = useState("");
  const [saved, setSaved] = useState<SavedPipeline[]>([]);
  const [name, setName] = useState("");
  const [dragged, setDragged] = useState<number>();
  const steps = history.steps;
  const pipeline: Pipeline = { steps };
  const commit = (next: Step[]) => setHistory(push(history, next));

  const loadSaved = useCallback(() => {
    api<SavedPipeline[]>(`/projects/${projectId}/pipelines`).then(setSaved)
      .catch((e) => setStatus(errorText(e)));
  }, [projectId]);
  useEffect(loadSaved, [loadSaved]);

  useEffect(() => {
    let active = true;
    setError(undefined);
    api<Preview>(`/versions/${version.id}/preview`, "POST", { pipeline: { steps } })
      .then((p) => active && setPreview(p))
      .catch((e) => {
        if (!active) return;
        setPreview(undefined);
        setError({ message: errorText(e), stepId: e instanceof ApiError ? e.stepId : undefined });
      });
    return () => { active = false; };
  }, [version.id, steps]);

  const move = (from: number, to: number) => {
    if (to < 0 || to >= steps.length || from === to) return;
    const next = [...steps];
    const [item] = next.splice(from, 1);
    if (item) next.splice(to, 0, item);
    commit(next);
  };

  async function attempt(action: () => Promise<void>) {
    try {
      await action();
    } catch (e) {
      setStatus(errorText(e));
    }
  }

  const run = () => attempt(async () => {
    setStatus("Running...");
    const { job_id } = await api<{ job_id: string }>(
      `/versions/${version.id}/run`, "POST", { pipeline, output_name: version.name });
    for (;;) {
      const job = await api<{ status: string; error: string | null;
        result_version_id: string | null }>(`/jobs/${job_id}`);
      if (job.status === "failed") throw new Error(job.error ?? "run failed");
      if (job.status === "done" && job.result_version_id) {
        setStatus("Done. Showing the new version.");
        await onCreated(job.result_version_id);
        return;
      }
      await new Promise((resolve) => setTimeout(resolve, 1000));
    }
  });

  const save = () => attempt(async () => {
    await api(`/projects/${projectId}/pipelines`, "POST", { name, definition: pipeline });
    setName("");
    setStatus("Pipeline saved.");
    loadSaved();
  });

  // The preview columns drive the form, so new columns can be used by later steps.
  const columns: Column[] = preview?.columns ?? version.columns;

  return (
    <div className="split">
      <aside className="stack">
        <div className="row">
          <button disabled={!history.past.length} onClick={() => setHistory({
            past: history.past.slice(0, -1), steps: history.past.at(-1) ?? [],
            future: [steps, ...history.future] })}>Undo</button>
          <button disabled={!history.future.length} onClick={() => setHistory({
            past: [...history.past, steps], steps: history.future[0] ?? [],
            future: history.future.slice(1) })}>Redo</button>
        </div>
        <ol className="list">
          {steps.map((step, i) => (
            <li key={step.id} draggable onDragStart={() => setDragged(i)}
              onDragOver={(e) => e.preventDefault()}
              onDrop={() => dragged !== undefined && move(dragged, i)}
              className={error?.stepId === step.id ? "step failed" : "step"}>
              <div className={step.enabled === false ? "muted" : ""}>
                <strong>{i + 1}. {OPERATIONS[step.op]?.label ?? step.op}</strong>
                <div>{describe(step)}</div>
              </div>
              <div className="row">
                <button aria-label="Move up" onClick={() => move(i, i - 1)}>Up</button>
                <button aria-label="Move down" onClick={() => move(i, i + 1)}>Down</button>
                <button onClick={() => commit(steps.map((s) =>
                  s.id === step.id ? { ...s, enabled: s.enabled === false } : s))}>
                  {step.enabled === false ? "Enable" : "Skip"}
                </button>
                <button onClick={() => commit(steps.filter((s) => s.id !== step.id))}>
                  Remove
                </button>
              </div>
            </li>
          ))}
        </ol>
        <StepForm columns={columns} datasets={datasets}
          onAdd={(step) => commit([...steps, step])} />
      </aside>

      <section className="stack">
        <div className="row">
          <button className="button-primary" disabled={!canEdit || !steps.length || !!error}
            onClick={run}>Run on all rows</button>
          <button disabled={!steps.length} onClick={() => attempt(() =>
            download(`/versions/${version.id}/python`, { pipeline }))}>Export Python</button>
          <input placeholder="Pipeline name" aria-label="Pipeline name" value={name}
            onChange={(e) => setName(e.target.value)} />
          <button disabled={!canEdit || !name || !steps.length} onClick={save}>Save</button>
          <select aria-label="Replay a saved pipeline" value=""
            onChange={(e) => {
              const found = saved.find((p) => p.id === e.target.value);
              if (found) commit(found.definition.steps);
            }}>
            <option value="">Load saved pipeline</option>
            {saved.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </div>
        {status && <p role="status">{status}</p>}
        {error && <p className="error" role="alert">{error.message}</p>}
        {preview && (
          <>
            <p className="muted">
              {preview.sampled
                ? "Sample preview (first 10,000 rows). Full results can differ."
                : "Preview of all rows."}{" "}
              {preview.sample_rows.toLocaleString()} result rows, first {preview.rows.length} shown.
            </p>
            <DataTable columns={preview.columns.map((c) => c.name)}
              rows={preview.rows.map((row) => preview.columns.map((c) => {
                const value = row[c.name];
                return value === null || value === undefined ? null : String(value);
              }))} />
          </>
        )}
      </section>
    </div>
  );
}
