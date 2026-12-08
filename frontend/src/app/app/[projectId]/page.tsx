"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useProject } from "@/components/portal/ProjectContext";
import { api, errorText, Overview, timeAgo } from "@/lib/api";

const STATS: [keyof Overview["counts"], string, string][] = [
  ["datasets", "Datasets", "datasets"], ["versions", "Versions", "datasets"],
  ["pipelines", "Pipelines", "clean"], ["charts", "Charts", "charts"],
  ["models", "Models", "model"], ["schedules", "Schedules", "schedules"],
  ["connections", "Connections", "connect"],
];

const ACTION_LABELS: Record<string, string> = {
  dataset_upload: "Uploaded a dataset", pipeline_run: "Ran a pipeline", export: "Exported data",
  sql_query: "Ran a SQL query", project_create: "Created the project", report: "Built a report",
  connection_create: "Added a connection", connection_delete: "Removed a connection",
  schedule_create: "Created a schedule", schedule_delete: "Deleted a schedule",
  member_set: "Changed a member's role", member_remove: "Removed a member",
  model_stage: "Changed a model stage", comment_delete: "Deleted a comment",
};
const label = (a: string) => ACTION_LABELS[a] ?? a.replaceAll("_", " ");

export default function ProjectOverview() {
  const { project, canEdit } = useProject();
  const [data, setData] = useState<Overview>();
  const [error, setError] = useState("");
  useEffect(() => {
    api<Overview>(`/projects/${project.id}/overview`).then(setData).catch((e) => setError(errorText(e)));
  }, [project.id]);

  const base = `/app/${project.id}`;
  const empty = data && data.counts.datasets === 0;

  return (
    <div className="stack">
      <div className="page-title">
        <div><h1>{project.name}</h1><p>You are {project.role === "owner" ? "an owner" : `a ${project.role}`} of this project.</p></div>
        {canEdit && <Link className="btn btn-lime" href={`${base}/datasets`}>Upload a dataset</Link>}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {data && (
        <div className="stat-grid">
          {STATS.map(([key, name, slug]) => (
            <Link key={key} className="stat" href={`${base}/${slug}`}><b>{data.counts[key]}</b><span>{name}</span></Link>
          ))}
        </div>
      )}
      {empty && (
        <div className="panel empty">
          <h2>Start with a dataset</h2>
          <p>Upload a CSV, Excel, JSON or Parquet file, or connect a database. The workbench will profile it and suggest fixes.</p>
          <div className="row">
            {canEdit && <Link className="btn btn-lime" href={`${base}/datasets`}>Upload a file</Link>}
            {canEdit && <Link className="btn btn-line" href={`${base}/connect`}>Connect a database</Link>}
          </div>
        </div>
      )}
      {data && !empty && (
        <div className="two-col">
          <section className="panel stack" aria-labelledby="recent">
            <h2 id="recent" style={{ fontSize: "1.2rem" }}>Recent dataset versions</h2>
            <div className="scroll">
              <table>
                <thead><tr><th>Dataset</th><th>Version</th><th>Rows</th><th>Source</th><th>Created</th></tr></thead>
                <tbody>
                  {data.recent_versions.map((v) => (
                    <tr key={v.id}><td>{v.name}</td><td>v{v.number}</td><td>{v.rows.toLocaleString()}</td>
                      <td>{v.source ?? "-"}</td><td>{timeAgo(v.created_at)}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="row">
              <Link className="btn btn-line" href={`${base}/profile`}>Profile data</Link>
              <Link className="btn btn-line" href={`${base}/clean`}>Clean data</Link>
              <Link className="btn btn-line" href={`${base}/charts`}>Build a chart</Link>
            </div>
          </section>
          <section className="panel stack" aria-labelledby="act">
            <h2 id="act" style={{ fontSize: "1.2rem" }}>Activity</h2>
            {data.activity.length === 0 && <p className="muted">No activity yet.</p>}
            <ul className="timeline">
              {data.activity.map((a, i) => (
                <li key={i}><div><b>{label(a.action)}</b>
                  <div className="muted">{a.email ?? "system"}, {timeAgo(a.created_at)}</div></div></li>
              ))}
            </ul>
          </section>
        </div>
      )}
    </div>
  );
}
