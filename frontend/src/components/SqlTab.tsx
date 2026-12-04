"use client";

import { useState } from "react";
import { api, errorText, Scalar, Version } from "@/lib/api";
import DataTable from "./DataTable";

interface Result { columns: string[]; rows: (Scalar | null)[][]; truncated: boolean }

const alias = (v: Version) =>
  `${v.name}_v${v.number}`.toLowerCase().replace(/[^a-z0-9_]/g, "_").replace(/^(\d)/, "t_$1");

export default function SqlTab({ projectId, datasets, version }: {
  projectId: string; datasets: Version[]; version: Version;
}) {
  const [query, setQuery] = useState(`SELECT * FROM ${alias(version)} LIMIT 20`);
  const [result, setResult] = useState<Result>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function run() {
    setBusy(true);
    setError("");
    // Only datasets named in the query are loaded (the server accepts ten).
    const used = datasets.filter((d) =>
      new RegExp(`\\b${alias(d)}\\b`, "i").test(query)).slice(0, 10);
    try {
      setResult(await api<Result>(`/projects/${projectId}/sql`, "POST",
        { query, tables: Object.fromEntries(used.map((d) => [alias(d), d.id])) }));
    } catch (e) {
      setResult(undefined);
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      <p className="muted">Tables: {datasets.map(alias).join(", ")}. SELECT only.</p>
      <textarea rows={8} value={query} spellCheck={false} aria-label="SQL query"
        onChange={(e) => setQuery(e.target.value)} />
      <div><button className="button-primary" onClick={run} disabled={busy}>Run query</button></div>
      {error && <p className="error" role="alert">{error}</p>}
      {result && (
        <>
          {result.truncated && <p className="muted">First 500 rows shown.</p>}
          <DataTable columns={result.columns}
            rows={result.rows.map((r) => r.map((v) => (v === null ? null : String(v))))} />
        </>
      )}
    </div>
  );
}
