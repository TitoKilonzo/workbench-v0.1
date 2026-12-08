"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import ChartsTab from "@/components/ChartsTab";
import CleanTab from "@/components/CleanTab";
import ConnectTab from "@/components/ConnectTab";
import DashboardTab from "@/components/DashboardTab";
import ExportTab from "@/components/ExportTab";
import LineageTab from "@/components/LineageTab";
import ModelTab from "@/components/ModelTab";
import DatasetsPage from "@/components/portal/DatasetsPage";
import { useProject } from "@/components/portal/ProjectContext";
import ProfileTab from "@/components/ProfileTab";
import ScheduleTab from "@/components/ScheduleTab";
import SqlTab from "@/components/SqlTab";
import TeamTab from "@/components/TeamTab";
import { Issue } from "@/lib/api";
import { push } from "@/lib/history";
import { sectionFor } from "@/lib/nav";
import { newStepId } from "@/lib/steps";
import { useRouter } from "next/navigation";

const NEEDS_DATASET = new Set(["profile", "clean", "charts", "sql", "model", "export"]);

export default function Section() {
  const { tab, projectId } = useParams<{ tab: string; projectId: string }>();
  const router = useRouter();
  const p = useProject();
  const section = sectionFor(tab);
  if (!section) {
    return <div className="panel empty"><h2>Page not found</h2>
      <Link className="btn btn-line" href={`/app/${projectId}`}>Back to overview</Link></div>;
  }
  const { project, version, datasets, canEdit } = p;

  let body;
  if (NEEDS_DATASET.has(tab) && !version) {
    body = (
      <div className="empty">
        <h2>This needs a dataset</h2>
        <p>Upload a file or import from a database to use {section.label.toLowerCase()}.</p>
        <Link className="btn btn-lime" href={`/app/${projectId}/datasets`}>Add a dataset</Link>
      </div>
    );
  } else if (tab === "datasets") body = <DatasetsPage />;
  else if (tab === "connect") {
    body = canEdit ? <ConnectTab project={project} onImported={p.created} />
      : <p className="muted">Connections need the editor role.</p>;
  } else if (tab === "team") body = <TeamTab project={project} version={version} datasets={datasets} />;
  else if (tab === "schedules") body = <ScheduleTab projectId={project.id} datasets={datasets} canEdit={canEdit} />;
  else if (tab === "lineage") body = <LineageTab projectId={project.id} />;
  else if (tab === "dashboard") body = <DashboardTab projectId={project.id} datasets={datasets} canEdit={canEdit} />;
  else if (version) {
    if (tab === "profile") {
      body = <ProfileTab version={version} onFix={(fix: NonNullable<Issue["fix"]>) => {
        p.setHistory((h) => push(h, [...h.steps, { ...fix, id: newStepId() }]));
        router.push(`/app/${projectId}/clean`);
      }} />;
    } else if (tab === "clean") {
      body = <CleanTab projectId={project.id} version={version} datasets={datasets}
        history={p.history} setHistory={p.setHistory} canEdit={canEdit} onCreated={p.created} />;
    } else if (tab === "charts") body = <ChartsTab key={version.id} projectId={project.id} version={version} canEdit={canEdit} />;
    else if (tab === "sql") {
      body = canEdit ? <SqlTab key={version.id} projectId={project.id} datasets={datasets} version={version} />
        : <p className="muted">SQL needs the editor role.</p>;
    } else if (tab === "model") {
      body = <ModelTab projectId={project.id} version={version} canEdit={canEdit}
        onDatasetsChanged={() => p.reload()} />;
    } else body = <ExportTab key={version.id} version={version} />;
  }

  const picker = version && tab !== "datasets" && ["profile", "clean", "charts", "sql", "model", "export"].includes(tab);
  return (
    <div className="stack">
      <div className="page-title"><div><h1>{section.label}</h1><p>{section.blurb}</p></div></div>
      {picker && (
        <div className="dataset-bar">
          <label>Dataset version
            <select value={p.selected} onChange={(e) => p.setSelected(e.target.value)}>
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>{d.name} v{d.number} ({d.rows.toLocaleString()} rows)</option>
              ))}
            </select>
          </label>
        </div>
      )}
      <div className="panel">{body}</div>
    </div>
  );
}
