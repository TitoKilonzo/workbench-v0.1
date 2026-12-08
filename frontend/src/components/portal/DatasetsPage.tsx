"use client";

import Link from "next/link";
import { useState } from "react";
import { useProject } from "./ProjectContext";
import { timeAgo } from "@/lib/api";

export default function DatasetsPage() {
  const { project, datasets, canEdit, upload, notice, selected, setSelected } = useProject();
  const [over, setOver] = useState(false);
  const base = `/app/${project.id}`;
  return (
    <div className="stack">
      {canEdit ? (
        <label className={`dropzone${over ? " over" : ""}`}
          onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
          onDrop={(e) => {
            e.preventDefault(); setOver(false);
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
      ) : <p className="muted">Uploading needs the editor role.</p>}
      {notice && <p role="status">{notice}</p>}
      {datasets.length === 0 ? (
        <div className="empty"><h2>No datasets yet</h2>
          <p>Files you upload or import from a database appear here as versions.</p></div>
      ) : (
        <div className="scroll">
          <table>
            <thead><tr><th>Dataset</th><th>Version</th><th>Rows</th><th>Columns</th><th>Source</th><th>Created</th><th></th></tr></thead>
            <tbody>
              {datasets.map((d) => (
                <tr key={d.id}>
                  <td>{d.name}{d.id === selected && <> <span className="tag">selected</span></>}</td>
                  <td>v{d.number}</td><td>{d.rows.toLocaleString()}</td><td>{d.columns.length}</td>
                  <td>{d.source ?? "-"}</td><td>{timeAgo(d.created_at)}</td>
                  <td><div className="row">
                    <button onClick={() => setSelected(d.id)}>Select</button>
                    <Link href={`${base}/profile`} onClick={() => setSelected(d.id)}>Profile</Link>
                  </div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
