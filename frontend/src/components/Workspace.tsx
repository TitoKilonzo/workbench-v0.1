"use client";

import { useCallback, useEffect, useState } from "react";
import { api, errorText, Issue, Project, Version } from "@/lib/api";
import { newStepId } from "@/lib/steps";
import ChartsTab from "./ChartsTab";
import CleanTab, { History, push } from "./CleanTab";
import DashboardTab from "./DashboardTab";
import ExportTab from "./ExportTab";
import ProfileTab from "./ProfileTab";
import SqlTab from "./SqlTab";

const TABS = ["Profile", "Clean", "Charts", "Dashboard", "SQL", "Export", "Members"] as const;
type Tab = (typeof TABS)[number];
const EMPTY: History = { past: [], steps: [], future: [] };

function Members({ project }: { project: Project }) {
  const [members, setMembers] = useState<{ email: string; role: string }[]>([]);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("viewer");
  const [error, setError] = useState("");
  const load = useCallback(() => {
    api<{ email: string; role: string }[]>(`/projects/${project.id}/members`)
      .then(setMembers).catch((e) => setError(errorText(e)));
  }, [project.id]);
  useEffect(load, [load]);

  return (
    <div className="stack">
      <ul className="list">{members.map((m) => <li key={m.email}>{m.email}: {m.role}</li>)}</ul>
      {project.role === "owner" && (
        <form className="row" onSubmit={(e) => {
          e.preventDefault();
          setError("");
          api(`/projects/${project.id}/members`, "PUT", { email, role })
            .then(() => { setEmail(""); load(); })
            .catch((err) => setError(errorText(err)));
        }}>
          <input type="email" required placeholder="Email of an existing account"
            aria-label="Member email" value={email} onChange={(e) => setEmail(e.target.value)} />
          <select value={role} aria-label="Role" onChange={(e) => setRole(e.target.value)}>
            <option>viewer</option><option>editor</option><option>owner</option>
          </select>
          <button type="submit">Set role</button>
        </form>
      )}
      {error && <p className="error">{error}</p>}
    </div>
  );
}

export default function Workspace({ project }: { project: Project }) {
  const [datasets, setDatasets] = useState<Version[]>([]);
  const [selected, setSelected] = useState("");
  const [tab, setTab] = useState<Tab>("Profile");
  const [history, setHistory] = useState<History>(EMPTY);
  const [message, setMessage] = useState("");
  const canEdit = project.role !== "viewer";

  const load = useCallback(async (select?: string) => {
    const rows = await api<Version[]>(`/projects/${project.id}/datasets?size=200`);
    setDatasets(rows);
    setSelected((old) => select ?? (old || rows[0]?.id || ""));
  }, [project.id]);
  useEffect(() => { load().catch((e) => setMessage(errorText(e))); }, [load]);

  async function upload(file: File) {
    setMessage(`Uploading ${file.name}...`);
    const form = new FormData();
    form.append("file", file);
    try {
      const version = await api<Version>(`/projects/${project.id}/datasets`, "POST", form);
      setHistory(EMPTY);
      await load(version.id);
      setTab("Profile");
      setMessage("");
    } catch (e) {
      setMessage(errorText(e));
    }
  }

  const version = datasets.find((d) => d.id === selected);

  return (
    <div className="stack">
      <div className="panel stack">
        {canEdit && (
          <label className="dropzone" onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              const file = e.dataTransfer.files[0];
              if (file) void upload(file);
            }}>
            Drop a CSV, Excel, JSON or Parquet file here, or choose one
            <input type="file" accept=".csv,.tsv,.xlsx,.xls,.json,.ndjson,.parquet"
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = "";
                if (file) void upload(file);
              }} />
          </label>
        )}
        {datasets.length > 0 && (
          <label>Dataset version
            <select value={selected} onChange={(e) => setSelected(e.target.value)}>
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name} v{d.number} ({d.rows.toLocaleString()} rows)
                </option>
              ))}
            </select>
          </label>
        )}
        {message && <p role="status">{message}</p>}
      </div>

      <nav className="tabs" aria-label="Workspace">
        {TABS.map((t) => (
          <button key={t} aria-current={t === tab ? "page" : undefined}
            onClick={() => setTab(t)}>{t}</button>
        ))}
      </nav>

      <div className="panel">
        {tab === "Members" ? <Members project={project} />
          : !version ? <p className="muted">Upload a dataset to begin.</p>
          : tab === "Profile" ? (
            <ProfileTab version={version} onFix={(fix: NonNullable<Issue["fix"]>) => {
              setHistory((h) => push(h, [...h.steps, { ...fix, id: newStepId() }]));
              setTab("Clean");
            }} />
          ) : tab === "Clean" ? (
            <CleanTab projectId={project.id} version={version} datasets={datasets}
              history={history} setHistory={setHistory} canEdit={canEdit}
              onCreated={async (id) => {
                setHistory(EMPTY);
                await load(id);
              }} />
          ) : tab === "Charts" ? (
            <ChartsTab key={version.id} projectId={project.id} version={version}
              canEdit={canEdit} />
          ) : tab === "Dashboard" ? (
            <DashboardTab projectId={project.id} datasets={datasets} canEdit={canEdit} />
          ) : tab === "SQL" ? (
            canEdit ? <SqlTab key={version.id} projectId={project.id} datasets={datasets}
              version={version} /> : <p className="muted">SQL needs the editor role.</p>
          ) : <ExportTab key={version.id} version={version} />}
      </div>
    </div>
  );
}
