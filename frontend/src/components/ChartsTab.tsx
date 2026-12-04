"use client";

import { useEffect, useMemo, useState } from "react";
import { api, ChartData, ChartSpec, errorText, Version } from "@/lib/api";
import { AGGREGATIONS } from "@/lib/steps";
import Chart from "./Chart";

type Slot = "x" | "y" | "series";
const isNumeric = (type: string) => /^(U?Int|Float|Decimal)/.test(type);

function suggest(version: Version): ChartSpec {
  const column = version.columns[0];
  const type = column && isNumeric(column.type) ? "histogram" : "bar";
  return { type, x: column?.name ?? "", aggregation: "count", filters: [] };
}

export default function ChartsTab({ projectId, version, canEdit }: {
  projectId: string; version: Version; canEdit: boolean;
}) {
  const [spec, setSpec] = useState<ChartSpec>(() => suggest(version));
  const [result, setResult] = useState<{ spec: ChartSpec; data: ChartData }>();
  const [message, setMessage] = useState("");
  const [name, setName] = useState("");
  const clean = useMemo<ChartSpec>(() => ({ ...spec, y: spec.y || null,
    series: spec.type === "bar" || spec.type === "line" ? spec.series || null : null }), [spec]);

  useEffect(() => {
    let active = true;
    setMessage("");
    api<ChartData>(`/versions/${version.id}/chart`, "POST", clean)
      .then((data) => active && setResult({ spec: clean, data }))
      .catch((e) => { if (active) { setResult(undefined); setMessage(errorText(e)); } });
    return () => { active = false; };
  }, [version.id, clean]);

  // Dropping a column also suggests a chart type that suits it.
  function assign(slot: Slot, column: string) {
    const type = version.columns.find((c) => c.name === column)?.type ?? "";
    setSpec((old) => {
      const next = { ...old, [slot]: column };
      if (slot === "x") {
        next.type = type.startsWith("Date") ? "line" : isNumeric(type) ? "histogram" : "bar";
      }
      if (slot === "y" && isNumeric(type)) {
        const xType = version.columns.find((c) => c.name === old.x)?.type ?? "";
        if (isNumeric(xType)) next.type = "scatter";
        else {
          next.aggregation = "sum";
          if (next.type === "histogram") next.type = "bar";
        }
      }
      return next;
    });
  }

  const save = async () => {
    try {
      await api(`/projects/${projectId}/charts`, "POST",
        { name, version_id: version.id, spec: clean });
      setName("");
      setMessage("Added to the dashboard.");
    } catch (e) {
      setMessage(errorText(e));
    }
  };

  return (
    <div className="split">
      <aside className="stack">
        <p className="muted">Drag a field onto X, Y or Series, or use the lists.</p>
        <div className="chips">
          {version.columns.map((c) => (
            <span className="chip" key={c.name} draggable title={c.type}
              onDragStart={(e) => e.dataTransfer.setData("text/plain", c.name)}>{c.name}</span>
          ))}
        </div>
        {(["x", "y", "series"] as Slot[]).map((slot) => (
          <label className="drop" key={slot} onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              const column = e.dataTransfer.getData("text/plain");
              if (column) assign(slot, column);
            }}>
            {slot.toUpperCase()}
            <select value={spec[slot] ?? ""} onChange={(e) => assign(slot, e.target.value)}>
              {slot !== "x" && <option value="">None</option>}
              {version.columns.map((c) => <option key={c.name}>{c.name}</option>)}
            </select>
          </label>
        ))}
        <label>Chart type
          <select value={spec.type}
            onChange={(e) => setSpec({ ...spec, type: e.target.value as ChartSpec["type"] })}>
            {["bar", "line", "pie", "histogram", "scatter"].map((t) =>
              <option key={t}>{t}</option>)}
          </select>
        </label>
        <label>Aggregation
          <select value={spec.aggregation}
            onChange={(e) => setSpec({ ...spec, aggregation: e.target.value })}>
            {AGGREGATIONS.map((a) => <option key={a}>{a}</option>)}
          </select>
        </label>
      </aside>
      <section className="stack">
        {result && <Chart spec={result.spec} result={result.data} height={420} />}
        <div className="row">
          <input placeholder="Chart name" aria-label="Chart name" value={name}
            onChange={(e) => setName(e.target.value)} />
          <button className="button-primary" disabled={!canEdit || !name || !result}
            onClick={save}>Add to dashboard</button>
        </div>
        {message && <p role="status">{message}</p>}
      </section>
    </div>
  );
}
