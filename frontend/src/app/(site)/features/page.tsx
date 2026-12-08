import type { Metadata } from "next";
import Link from "next/link";
import Icon, { IconName } from "@/components/Icon";

export const metadata: Metadata = { title: "Features" };

const GROUPS: { icon: IconName; title: string; lead: string; points: string[] }[] = [
  { icon: "plug", title: "Ingest", lead: "Files and databases, with limits that protect your network.",
    points: ["CSV, TSV, Excel, JSON, NDJSON and Parquet", "Read-only PostgreSQL and MySQL connectors",
      "Private and internal hosts are blocked by default", "Encrypted credentials"] },
  { icon: "scan", title: "Profile", lead: "Know the state of the data before you use it.",
    points: ["Types, nulls, uniques and outliers", "Distributions and a correlation matrix",
      "Issue list with one-click fixes", "Duplicate row detection"] },
  { icon: "sliders", title: "Clean", lead: "A pipeline you can read, reorder and rerun.",
    points: ["Fill, drop, cast, deduplicate, regex, split, merge, outliers, filter, sort and more",
      "Sample preview, full background run", "Undo and redo", "Save and reuse pipelines"] },
  { icon: "chart", title: "Explore", lead: "Charts and SQL that never ship raw rows to the browser.",
    points: ["Five chart types with filters and aggregation", "Dashboards from saved charts",
      "DuckDB SQL editor, SELECT only, time limited", "Query results capped and paged"] },
  { icon: "spark", title: "Model", lead: "Compare algorithms and keep a record of every run.",
    points: ["Regression and classification leaderboard", "Feature importance and SHAP",
      "Forecasts compared with a seasonal baseline", "Model registry with dataset lineage"] },
  { icon: "clock", title: "Operate", lead: "Keep outputs fresh without manual reruns.",
    points: ["Scheduled pipeline runs", "Background jobs with progress",
      "Lineage graph across versions, pipelines and models", "Audit log of sensitive actions"] },
  { icon: "download", title: "Deliver", lead: "Formats that fit how your readers work.",
    points: ["PDF, Word and PowerPoint reports", "Excel, CSV and Parquet exports",
      "Power BI project export", "Python script of any pipeline"] },
  { icon: "users", title: "Collaborate", lead: "Shared projects without shared confusion.",
    points: ["Viewer, editor and owner roles", "Comments on projects and dataset versions",
      "Invite teammates by email", "Everything scoped to the project"] },
];

export default function Features() {
  return (
    <>
      <section className="page-head on-cobalt">
        <div className="wrap">
          <h1>Everything between a raw file and a finished report</h1>
          <p>One workbench covers ingestion, cleaning, exploration, modeling and delivery, with a
            single record of how each result was produced.</p>
        </div>
      </section>
      <section className="section">
        <div className="wrap cols-2">
          {GROUPS.map((g) => (
            <article key={g.title} className="feature">
              <span className="glyph"><Icon name={g.icon} /></span>
              <h3>{g.title}</h3>
              <p>{g.lead}</p>
              <ul className="ticks">
                {g.points.map((p) => <li key={p}><Icon name="check" size={16} /><span>{p}</span></li>)}
              </ul>
            </article>
          ))}
        </div>
      </section>
      <section className="cta-band on-cobalt">
        <div className="wrap">
          <h2>See it on your own data.</h2>
          <Link className="btn btn-lime btn-lg" href="/signup">Create an account</Link>
        </div>
      </section>
    </>
  );
}
