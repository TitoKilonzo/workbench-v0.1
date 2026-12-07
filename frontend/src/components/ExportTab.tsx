"use client";

import { useState } from "react";
import { ChartSpec, download, errorText, Version } from "@/lib/api";

interface Section { heading: string; narrative: string; x: string }

export default function ExportTab({ version }: { version: Version }) {
  const [title, setTitle] = useState(`${version.name} report`);
  const [sections, setSections] = useState<Section[]>([
    { heading: "Summary", narrative: "", x: "" }]);
  const [message, setMessage] = useState("");

  async function attempt(action: () => Promise<void>) {
    setMessage("Preparing...");
    try {
      await action();
      setMessage("");
    } catch (e) {
      setMessage(errorText(e));
    }
  }

  const report = (format: string) => attempt(() => download(`/versions/${version.id}/report`, {
    title, format,
    sections: sections.map(({ heading, narrative, x }) => ({
      heading, narrative,
      chart: x ? ({ type: "bar", x, aggregation: "count", filters: [] } satisfies ChartSpec) : null,
    })),
  }));
  const edit = (i: number, patch: Partial<Section>) =>
    setSections(sections.map((s, j) => (i === j ? { ...s, ...patch } : s)));

  return (
    <div className="stack">
      <h3>Data</h3>
      <div className="row">
        {([["xlsx", "Excel"], ["csv", "CSV"], ["parquet", "Parquet"],
          ["powerbi", "Power BI bundle"],
          ["pbip", "Power BI project (PBIP)"]] as const).map(([kind, label]) => (
          <button key={kind} onClick={() => attempt(() =>
            download(`/versions/${version.id}/export/${kind}`))}>{label}</button>
        ))}
      </div>
      <h3>Report</h3>
      <label>Title<input value={title} onChange={(e) => setTitle(e.target.value)} /></label>
      {sections.map((section, i) => (
        <fieldset className="stack" key={i}>
          <label>Heading<input value={section.heading}
            onChange={(e) => edit(i, { heading: e.target.value })} /></label>
          <label>Narrative<textarea rows={4} value={section.narrative}
            onChange={(e) => edit(i, { narrative: e.target.value })} /></label>
          <label>Chart: row count by
            <select value={section.x} onChange={(e) => edit(i, { x: e.target.value })}>
              <option value="">No chart</option>
              {version.columns.map((c) => <option key={c.name}>{c.name}</option>)}
            </select>
          </label>
          <button onClick={() => setSections(sections.filter((_, j) => j !== i))}>
            Remove section
          </button>
        </fieldset>
      ))}
      <div className="row">
        <button onClick={() => setSections([...sections,
          { heading: "New section", narrative: "", x: "" }])}>Add section</button>
        {["pdf", "docx", "pptx"].map((format) => (
          <button className="button-primary" key={format} disabled={!title}
            onClick={() => report(format)}>Download {format.toUpperCase()}</button>
        ))}
      </div>
      {message && <p role="status">{message}</p>}
    </div>
  );
}
