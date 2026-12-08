"use client";

import { useMemo, useState } from "react";

type Row = { id: number; customer: string; country: string; revenue: number | null };

const RAW: Row[] = [
  { id: 1, customer: "  Amani Traders", country: "kenya", revenue: 1200 },
  { id: 2, customer: "Baraka Foods ", country: "Kenya", revenue: null },
  { id: 2, customer: "Baraka Foods ", country: "Kenya", revenue: null },
  { id: 3, customer: "Cobalt Logistics", country: "uganda", revenue: 860 },
  { id: 4, customer: " Dune Energy", country: "Tanzania", revenue: null },
  { id: 5, customer: "Eagle Telecom", country: "kenya", revenue: 2400 },
];

interface Op {
  key: string; label: string;
  json: Record<string, unknown>;
  apply: (rows: Row[]) => Row[];
  touches: (keyof Row)[];
}

const median = (v: number[]) => {
  const s = [...v].sort((a, b) => a - b);
  const m = s.length >> 1;
  return s.length % 2 ? s[m] ?? 0 : ((s[m - 1] ?? 0) + (s[m] ?? 0)) / 2;
};

const OPS: Op[] = [
  { key: "trim", label: "Trim spaces in customer names", touches: ["customer"],
    json: { op: "regex_replace", columns: ["customer"], pattern: "^\\s+|\\s+$", replacement: "" },
    apply: (rows) => rows.map((r) => ({ ...r, customer: r.customer.trim() })) },
  { key: "case", label: "Standardise \"kenya\" to \"Kenya\"", touches: ["country"],
    json: { op: "regex_replace", columns: ["country"], pattern: "^kenya$", replacement: "Kenya" },
    apply: (rows) => rows.map((r) => ({ ...r, country: r.country === "kenya" ? "Kenya" : r.country })) },
  { key: "dedupe", label: "Remove duplicate rows", touches: [],
    json: { op: "deduplicate", keep: "first" },
    apply: (rows) => {
      const seen = new Set<string>();
      return rows.filter((r) => {
        const k = JSON.stringify(r);
        if (seen.has(k)) return false;
        seen.add(k);
        return true;
      });
    } },
  { key: "fill", label: "Fill missing revenue with the median", touches: ["revenue"],
    json: { op: "fill_nulls", columns: ["revenue"], strategy: "median" },
    apply: (rows) => {
      const m = median(rows.flatMap((r) => (r.revenue === null ? [] : [r.revenue])));
      return rows.map((r) => ({ ...r, revenue: r.revenue ?? m }));
    } },
];

export default function PipelineDemo() {
  const [on, setOn] = useState<string[]>([]);
  // Steps run in the listed order, as in the real pipeline.
  const active = OPS.filter((o) => on.includes(o.key));
  const result = useMemo(() => active.reduce((rows, o) => o.apply(rows), RAW), [active]);
  const changed = (r: Row, c: keyof Row, i: number) => {
    if (!active.some((o) => o.touches.includes(c))) return false;
    const before = RAW.find((x) => x.id === r.id && i >= 0);
    return before ? before[c] !== r[c] : false;
  };
  const nulls = result.filter((r) => r.revenue === null).length;

  return (
    <section className="demo" aria-label="Interactive cleaning demo">
      <div className="demo-head"><span>Try a pipeline</span><span>sample customers</span></div>
      <div className="demo-steps" role="group" aria-label="Pipeline steps">
        <p className="muted" style={{ fontSize: ".85rem" }}>Switch steps on and watch the table change</p>
        {OPS.map((o) => (
          <label key={o.key}>
            <input type="checkbox" checked={on.includes(o.key)}
              onChange={(e) => setOn(e.target.checked ? [...on, o.key] : on.filter((k) => k !== o.key))} />
            {o.label}
          </label>
        ))}
      </div>
      <div className="demo-table">
        <table>
          <thead><tr><th>id</th><th>customer</th><th>country</th><th>revenue</th></tr></thead>
          <tbody>
            {result.map((r, i) => (
              <tr key={`${r.id}-${i}`}>
                <td>{r.id}</td>
                <td className={changed(r, "customer", i) ? "changed" : ""}>
                  <span style={{ whiteSpace: "pre" }}>{r.customer}</span></td>
                <td className={changed(r, "country", i) ? "changed" : ""}>{r.country}</td>
                <td className={r.revenue === null ? "null" : changed(r, "revenue", i) ? "changed" : ""}>
                  {r.revenue === null ? "missing" : r.revenue.toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="demo-foot" aria-live="polite">
        <span>{result.length} rows</span>
        <span>{nulls} missing values</span>
        <span>{active.length} {active.length === 1 ? "step" : "steps"} recorded</span>
      </div>
      <pre className="code" aria-label="Pipeline definition">
        {JSON.stringify({ steps: active.map((o) => o.json) }, null, 2)}
      </pre>
    </section>
  );
}
