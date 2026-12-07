"use client";

import { useCallback, useEffect, useState } from "react";
import { api, errorText, Issue, Project, Version } from "@/lib/api";
import { newStepId } from "@/lib/steps";
import ChartsTab from "./ChartsTab";
import ConnectTab from "./ConnectTab";
import CleanTab, { History, push } from "./CleanTab";
import DashboardTab from "./DashboardTab";
import ExportTab from "./ExportTab";
import LineageTab from "./LineageTab";
import ModelTab from "./ModelTab";
import ProfileTab from "./ProfileTab";
import ScheduleTab from "./ScheduleTab";
import SqlTab from "./SqlTab";
import TeamTab from "./TeamTab";

const TABS = ["Connect", "Profile", "Clean", "Charts", "Dashboard", "SQL", "Model", "Schedules",
  "Lineage", "Export", "Team"] as const;
type Tab = (typeof TABS)[number];
const EMPTY: History = { past: [], steps: [], future: [] };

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
  const created = async (id: string) => {
    setHistory(EMPTY);
    await load(id);
  };
  // Tabs that work before any dataset exists.
  const standalone = tab === "Team" ? (
    <TeamTab project={project} version={version} datasets={datasets} />
  ) : tab === "Connect" ? (
    canEdit ? <ConnectTab project={project} onImported={created} />
      : <p className="muted">Connections need the editor role.</p>
  ) : tab === "Schedules" ? (
    <ScheduleTab projectId={project.id} datasets={datasets} canEdit={canEdit} />
  ) : tab === "Lineage" ? <LineageTab projectId={project.id} /> : null;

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
        {standalone ? standalone
          : !version ? <p className="muted">Upload a dataset to begin.</p>
          : tab === "Profile" ? (
            <ProfileTab version={version} onFix={(fix: NonNullable<Issue["fix"]>) => {
              setHistory((h) => push(h, [...h.steps, { ...fix, id: newStepId() }]));
              setTab("Clean");
            }} />
          ) : tab === "Clean" ? (
            <CleanTab projectId={project.id} version={version} datasets={datasets}
              history={history} setHistory={setHistory} canEdit={canEdit} onCreated={created} />
          ) : tab === "Charts" ? (
            <ChartsTab key={version.id} projectId={project.id} version={version}
              canEdit={canEdit} />
          ) : tab === "Dashboard" ? (
            <DashboardTab projectId={project.id} datasets={datasets} canEdit={canEdit} />
          ) : tab === "SQL" ? (
            canEdit ? <SqlTab key={version.id} projectId={project.id} datasets={datasets}
              version={version} /> : <p className="muted">SQL needs the editor role.</p>
          ) : tab === "Model" ? (
            <ModelTab projectId={project.id} version={version} canEdit={canEdit}
              onDatasetsChanged={() => load()} />
          ) : <ExportTab key={version.id} version={version} />}
      </div>
    </div>
  );
}
