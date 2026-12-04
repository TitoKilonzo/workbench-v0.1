"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  api, ChartData, ChartSpec, Condition, errorText, SavedChart, Scalar, Version,
} from "@/lib/api";
import Chart from "./Chart";

function Card({ chart, columns, filters, onFilter, onRemove }: {
  chart: SavedChart; columns: string[]; filters: Condition[];
  onFilter: (c: Condition) => void; onRemove?: () => void;
}) {
  const [result, setResult] = useState<{ spec: ChartSpec; data: ChartData }>();
  const [error, setError] = useState("");
  // A filter applies only to charts whose dataset has that column.
  const spec = useMemo<ChartSpec>(() => ({ ...chart.spec, filters: [
    ...chart.spec.filters, ...filters.filter((f) => columns.includes(f.column))] }),
  [chart, columns, filters]);

  useEffect(() => {
    let active = true;
    setError("");
    api<ChartData>(`/versions/${chart.version_id}/chart`, "POST", spec)
      .then((data) => active && setResult({ spec, data }))
      .catch((e) => active && setError(errorText(e)));
    return () => { active = false; };
  }, [chart.version_id, spec]);

  const select = useCallback((value: Scalar) =>
    onFilter({ column: chart.spec.x, operator: "eq", value }), [chart.spec.x, onFilter]);

  return (
    <article className="card">
      <div className="row between">
        <h3>{chart.name}</h3>
        {onRemove && <button onClick={onRemove}>Remove</button>}
      </div>
      {error ? <p className="error">{error}</p>
        : result && <Chart spec={result.spec} result={result.data} onSelect={select} />}
    </article>
  );
}

export default function DashboardTab({ projectId, datasets, canEdit }: {
  projectId: string; datasets: Version[]; canEdit: boolean;
}) {
  const [charts, setCharts] = useState<SavedChart[]>([]);
  const [filters, setFilters] = useState<Condition[]>([]);
  const [column, setColumn] = useState("");
  const [value, setValue] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api<SavedChart[]>(`/projects/${projectId}/charts`).then(setCharts)
      .catch((e) => setError(errorText(e)));
  }, [projectId]);
  useEffect(load, [load]);

  const columnsOf = useMemo(() =>
    new Map(datasets.map((d) => [d.id, d.columns.map((c) => c.name)])), [datasets]);
  const names = [...new Set(charts.flatMap((c) => columnsOf.get(c.version_id) ?? []))];
  const apply = useCallback((next: Condition) =>
    setFilters((old) => [...old.filter((f) => f.column !== next.column), next]), []);

  return (
    <div className="stack">
      <form className="row" onSubmit={(e) => {
        e.preventDefault();
        if (!column) return;
        const type = datasets.flatMap((d) => d.columns).find((c) => c.name === column)?.type;
        apply({ column, operator: "eq",
          value: /^(U?Int|Float)/.test(type ?? "") ? Number(value)
            : type === "Boolean" ? value === "true" : value });
      }}>
        <select value={column} aria-label="Filter column"
          onChange={(e) => setColumn(e.target.value)}>
          <option value="">Global filter column</option>
          {names.map((n) => <option key={n}>{n}</option>)}
        </select>
        <input value={value} aria-label="Filter value" placeholder="equals"
          onChange={(e) => setValue(e.target.value)} />
        <button type="submit">Apply</button>
        {filters.map((f) => (
          <button type="button" className="chip" key={f.column} onClick={() =>
            setFilters(filters.filter((other) => other.column !== f.column))}>
            {f.column} = {String(f.value)} (remove)
          </button>
        ))}
      </form>
      {error && <p className="error">{error}</p>}
      {!charts.length && <p className="muted">Add charts from the Charts tab.</p>}
      <p className="muted">Select a bar or slice to filter the other charts.</p>
      <div className="grid">
        {charts.map((chart) => (
          <Card key={chart.id} chart={chart} filters={filters} onFilter={apply}
            columns={columnsOf.get(chart.version_id) ?? []}
            onRemove={canEdit ? () => {
              api(`/charts/${chart.id}`, "DELETE").then(load)
                .catch((e) => setError(errorText(e)));
            } : undefined} />
        ))}
      </div>
    </div>
  );
}
