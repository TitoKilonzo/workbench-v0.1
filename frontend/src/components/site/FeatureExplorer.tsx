"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import Icon, { IconName } from "../Icon";

const ITEMS: { id: string; icon: IconName; title: string; summary: string; points: string[] }[] = [
  { id: "connect", icon: "plug", title: "Connect", summary:
      "Bring data in from files or from the databases your teams already run.",
    points: ["CSV, Excel, JSON and Parquet uploads", "Read-only PostgreSQL and MySQL connections",
      "Credentials encrypted at rest", "Every import becomes an immutable dataset version"] },
  { id: "profile", icon: "scan", title: "Profile", summary:
      "See what is wrong with a dataset before anyone builds on it.",
    points: ["Types, missing values, outliers and duplicates per column",
      "Distributions and correlations", "Each issue offers a one-click fix",
      "Fixes become cleaning steps, not silent edits"] },
  { id: "clean", icon: "sliders", title: "Clean", summary:
      "Build a pipeline of steps that can be reordered, switched off and replayed.",
    points: ["Thirteen operations, from casting to outlier treatment",
      "Preview on a sample, run in full as a background job",
      "Undo, redo and drag to reorder", "Stored as JSON and compiled to Polars"] },
  { id: "analyse", icon: "chart", title: "Analyse", summary:
      "Explore with charts and SQL without pulling raw rows into the browser.",
    points: ["Bar, line, pie, scatter and histogram builder",
      "Dashboards from saved charts",
      "SQL editor on a sandboxed DuckDB: SELECT only, with a time limit",
      "The browser receives aggregates"] },
  { id: "model", icon: "spark", title: "Model", summary:
      "Train, compare and forecast with a registry that remembers every run.",
    points: ["Regression and classification with a leaderboard",
      "Feature importance and SHAP explanations",
      "Forecasts against a naive baseline", "Model artifacts stored with their dataset version"] },
  { id: "share", icon: "download", title: "Share", summary:
      "Hand results to people who will never open the workbench.",
    points: ["PDF, Word and PowerPoint reports", "Excel, CSV and Parquet exports",
      "Power BI project export", "A standalone Python script of the pipeline"] },
];

export default function FeatureExplorer() {
  const [active, setActive] = useState(0);
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const item = ITEMS[active] ?? ITEMS[0]!;

  function onKey(e: React.KeyboardEvent) {
    const step = e.key === "ArrowDown" || e.key === "ArrowRight" ? 1
      : e.key === "ArrowUp" || e.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const next = (active + step + ITEMS.length) % ITEMS.length;
    setActive(next);
    refs.current[next]?.focus();
  }

  return (
    <div className="explorer">
      <div className="explorer-tabs" role="tablist" aria-orientation="vertical" onKeyDown={onKey}>
        {ITEMS.map((it, i) => (
          <button key={it.id} role="tab" id={`tab-${it.id}`} aria-controls="explorer-panel"
            aria-selected={i === active} tabIndex={i === active ? 0 : -1}
            ref={(el) => { refs.current[i] = el; }} onClick={() => setActive(i)}>
            <Icon name={it.icon} />{it.title}
          </button>
        ))}
      </div>
      <div className="explorer-panel" role="tabpanel" id="explorer-panel"
        aria-labelledby={`tab-${item.id}`}>
        <h3>{item.title}</h3>
        <p>{item.summary}</p>
        <ul className="ticks">
          {item.points.map((p) => <li key={p}><Icon name="check" size={16} /><span>{p}</span></li>)}
        </ul>
        <div><Link className="btn btn-line" href="/features">All features</Link></div>
      </div>
    </div>
  );
}
