"use client";

import { useCallback, useEffect, useState } from "react";
import { api, errorText, SavedPipeline, Version } from "@/lib/api";

interface Schedule {
  id: string; name: string; enabled: boolean; output_name: string; interval_minutes: number;
  last_status: string | null; next_run_at: string;
}

export default function ScheduleTab({ projectId, datasets, canEdit }: {
  projectId: string; datasets: Version[]; canEdit: boolean;
}) {
  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [pipelines, setPipelines] = useState<SavedPipeline[]>([]);
  const [connections, setConnections] = useState<{ id: string; name: string }[]>([]);
  const [name, setName] = useState("");
  const [source, setSource] = useState("");
  const [query, setQuery] = useState("");
  const [output, setOutput] = useState("");
  const [pipeline, setPipeline] = useState("");
  const [hours, setHours] = useState(24);
  const [message, setMessage] = useState("");

  const load = useCallback(() => {
    api<Schedule[]>(`/projects/${projectId}/schedules`).then(setSchedules)
      .catch((e) => setMessage(errorText(e)));
  }, [projectId]);
  useEffect(load, [load]);
  useEffect(() => {
    api<SavedPipeline[]>(`/projects/${projectId}/pipelines`).then(setPipelines)
      .catch((e) => setMessage(errorText(e)));
    if (canEdit) {
      api<{ id: string; name: string }[]>(`/projects/${projectId}/connections`)
        .then(setConnections).catch((e) => setMessage(errorText(e)));
    }
  }, [projectId, canEdit]);

  const change = (action: Promise<unknown>) => {
    setMessage("");
    action.then(load).catch((e) => setMessage(errorText(e)));
  };
  const [kind, id] = [source.slice(0, 1), source.slice(2)];

  return (
    <div className="split">
      <aside>
        {!canEdit ? <p className="muted">Scheduling needs the editor role.</p> : (
          <form className="stack" onSubmit={(e) => {
            e.preventDefault();
            change(api(`/projects/${projectId}/schedules`, "POST", {
              name, output_name: output, interval_minutes: Math.round(hours * 60),
              connection_id: kind === "c" ? id : null,
              query: kind === "c" ? query : null,
              source_name: kind === "d" ? id : null,
              pipeline: pipelines.find((p) => p.id === pipeline)?.definition ?? { steps: [] },
            }));
          }}>
            <label>Name<input required value={name}
              onChange={(e) => setName(e.target.value)} /></label>
            <label>Source
              <select required value={source} onChange={(e) => setSource(e.target.value)}>
                <option value="">Select</option>
                {[...new Set(datasets.map((d) => d.name))].map((n) =>
                  <option key={n} value={`d:${n}`}>Latest version of {n}</option>)}
                {connections.map((c) =>
                  <option key={c.id} value={`c:${c.id}`}>Query on {c.name}</option>)}
              </select>
            </label>
            {kind === "c" && (
              <label>SELECT query<textarea required rows={4} value={query}
                onChange={(e) => setQuery(e.target.value)} /></label>
            )}
            <label>Saved pipeline
              <select value={pipeline} onChange={(e) => setPipeline(e.target.value)}>
                <option value="">No cleaning steps</option>
                {pipelines.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            </label>
            <label>Output dataset name<input required value={output}
              onChange={(e) => setOutput(e.target.value)} /></label>
            <label>Every (hours)<input type="number" min={0.25} step={0.25} value={hours}
              onChange={(e) => setHours(Number(e.target.value))} /></label>
            <button className="button-primary" type="submit">Create schedule</button>
          </form>
        )}
      </aside>
      <section className="stack">
        {message && <p className="error" role="alert">{message}</p>}
        {!schedules.length && <p className="muted">No scheduled refreshes.</p>}
        {schedules.map((s) => (
          <article className="card stack" key={s.id}>
            <h3>{s.name} {s.enabled ? "" : "(paused)"}</h3>
            <p>Writes {s.output_name} every {s.interval_minutes / 60} hours.</p>
            <p className="muted">
              Next run: {s.enabled ? new Date(s.next_run_at).toLocaleString() : "-"}.
              Last result: {s.last_status ?? "not run yet"}
            </p>
            {canEdit && (
              <div className="row">
                <button onClick={() => change(
                  api(`/schedules/${s.id}`, "PATCH", { enabled: !s.enabled }))}>
                  {s.enabled ? "Pause" : "Resume"}
                </button>
                <button onClick={() => change(api(`/schedules/${s.id}`, "DELETE"))}>
                  Delete
                </button>
              </div>
            )}
          </article>
        ))}
      </section>
    </div>
  );
}
