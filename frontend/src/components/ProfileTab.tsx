"use client";

import { useEffect, useState } from "react";
import { api, errorText, Issue, Profile, Version } from "@/lib/api";
import DataTable from "./DataTable";

const shade = (value: number | null) =>
  value === null ? "transparent" : `rgba(0, 71, 171, ${Math.abs(value) * 0.85})`;

export default function ProfileTab({ version, onFix }: {
  version: Version; onFix: (fix: NonNullable<Issue["fix"]>) => void;
}) {
  const [profile, setProfile] = useState<Profile>();
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setProfile(undefined);
    setError("");
    api<Profile>(`/versions/${version.id}/profile`)
      .then((p) => active && setProfile(p))
      .catch((e) => active && setError(errorText(e)));
    return () => { active = false; };
  }, [version.id]);

  if (error) return <p className="error" role="alert">{error}</p>;
  if (!profile) return <p className="muted">Profiling...</p>;
  const corr = profile.correlation;

  return (
    <div className="stack">
      <p>{profile.rows.toLocaleString()} rows, {profile.column_count} columns,{" "}
        {profile.duplicate_rows.toLocaleString()} duplicate rows</p>

      <h3>Issues</h3>
      {!profile.issues.length && <p className="muted">No issues detected.</p>}
      <ul className="list">
        {profile.issues.map((issue, i) => (
          <li className="row between" key={i}>
            <span><strong>{issue.column ?? "All columns"}</strong>: {issue.message}</span>
            {issue.fix && <button onClick={() => issue.fix && onFix(issue.fix)}>Fix</button>}
          </li>
        ))}
      </ul>

      <h3>Columns</h3>
      <DataTable
        columns={["Column", "Type", "Missing %", "Distinct", "Outliers", "Summary", "Distribution"]}
        rows={profile.columns.map((c) => {
          const top = Math.max(1, ...(c.distribution ?? []).map((d) => d.count));
          return [c.name, c.type, c.null_percent, c.unique, c.outliers ?? "-",
            Object.entries(c.stats ?? {}).map(([k, v]) =>
              `${k} ${typeof v === "number" ? Number(v.toPrecision(4)) : v}`).join(", "),
            <div className="spark" key={c.name}>
              {c.distribution?.map((d, i) => (
                <span key={i} title={`${d.label}: ${d.count}`}
                  style={{ height: `${(d.count / top) * 100}%` }} />
              ))}
            </div>];
        })}
      />

      <h3>Missing values</h3>
      <div className="stack tight">
        {profile.columns.map((c) => (
          <div className="meter" key={c.name}>
            <span>{c.name}</span>
            <progress max={100} value={c.null_percent} />
            <span>{c.null_percent}%</span>
          </div>
        ))}
      </div>

      {corr.columns.length > 1 && (
        <>
          <h3>Correlation (Pearson)</h3>
          <DataTable
            columns={["", ...corr.columns]}
            rows={corr.matrix.map((row, r) => [corr.columns[r], ...row.map((v, c) => (
              <span key={c} className="cell"
                style={{ background: shade(v), color: Math.abs(v ?? 0) > 0.5 ? "#fff" : "inherit" }}>
                {v === null ? "-" : v.toFixed(2)}
              </span>
            ))])}
          />
        </>
      )}
    </div>
  );
}
