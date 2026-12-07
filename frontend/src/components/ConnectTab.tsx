"use client";

import { useCallback, useEffect, useState } from "react";
import { api, errorText, Project, waitForJob } from "@/lib/api";

interface Connection {
  id: string; name: string; kind: string; host: string; port: number; database: string;
}
const EMPTY = {
  name: "", kind: "postgresql", host: "", port: 5432, database: "", username: "",
  password: "", use_tls: true,
};

export default function ConnectTab({ project, onImported }: {
  project: Project; onImported: (versionId: string) => Promise<void>;
}) {
  const [connections, setConnections] = useState<Connection[]>([]);
  const [form, setForm] = useState(EMPTY);
  const [selected, setSelected] = useState("");
  const [query, setQuery] = useState("SELECT * FROM ");
  const [name, setName] = useState("");
  const [message, setMessage] = useState("");

  const load = useCallback(() => {
    api<Connection[]>(`/projects/${project.id}/connections`).then(setConnections)
      .catch((e) => setMessage(errorText(e)));
  }, [project.id]);
  useEffect(load, [load]);

  async function attempt(action: () => Promise<void>) {
    setMessage("Working...");
    try {
      await action();
    } catch (e) {
      setMessage(errorText(e));
    }
  }

  const text = (key: "name" | "host" | "database" | "username" | "password", label: string) => (
    <label>{label}
      <input required value={form[key]} type={key === "password" ? "password" : "text"}
        autoComplete="off" onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
    </label>
  );

  return (
    <div className="split">
      <aside className="stack">
        <h3>Saved connections</h3>
        {!connections.length && <p className="muted">None yet.</p>}
        <ul className="list">
          {connections.map((c) => (
            <li key={c.id} className="row between">
              <span><strong>{c.name}</strong> ({c.kind}, {c.host}:{c.port}/{c.database})</span>
              {project.role === "owner" && (
                <button onClick={() => attempt(async () => {
                  await api(`/connections/${c.id}`, "DELETE");
                  setMessage("");
                  load();
                })}>Delete</button>
              )}
            </li>
          ))}
        </ul>
        {project.role === "owner" && (
          <form className="stack" onSubmit={(e) => {
            e.preventDefault();
            void attempt(async () => {
              await api(`/projects/${project.id}/connections`, "POST", form);
              setForm(EMPTY);
              setMessage("Connection saved. The password is stored encrypted.");
              load();
            });
          }}>
            <h3>New connection</h3>
            <p className="muted">Use a database account that has read-only access.</p>
            {text("name", "Name")}
            <label>Type
              <select value={form.kind} onChange={(e) => setForm({ ...form,
                kind: e.target.value, port: e.target.value === "mysql" ? 3306 : 5432 })}>
                <option value="postgresql">PostgreSQL</option>
                <option value="mysql">MySQL</option>
              </select>
            </label>
            {text("host", "Host")}
            <label>Port<input type="number" required value={form.port}
              onChange={(e) => setForm({ ...form, port: Number(e.target.value) })} /></label>
            {text("database", "Database")}
            {text("username", "User")}
            {text("password", "Password")}
            <label>Require TLS<input type="checkbox" checked={form.use_tls}
              onChange={(e) => setForm({ ...form, use_tls: e.target.checked })} /></label>
            <button type="submit">Save connection</button>
          </form>
        )}
      </aside>
      <form className="stack" onSubmit={(e) => {
        e.preventDefault();
        void attempt(async () => {
          const job = await waitForJob(await api<{ job_id: string }>(
            `/connections/${selected}/import`, "POST", { query, output_name: name }));
          setMessage("Imported.");
          if (job.result_version_id) await onImported(job.result_version_id);
        });
      }}>
        <h3>Import a query</h3>
        <label>Connection
          <select required value={selected} onChange={(e) => setSelected(e.target.value)}>
            <option value="">Select</option>
            {connections.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
        <label>SELECT query<textarea rows={6} value={query} spellCheck={false}
          onChange={(e) => setQuery(e.target.value)} /></label>
        <label>Dataset name<input required value={name}
          onChange={(e) => setName(e.target.value)} /></label>
        <div><button className="button-primary" type="submit">Import</button></div>
        {message && <p role="status">{message}</p>}
      </form>
    </div>
  );
}
