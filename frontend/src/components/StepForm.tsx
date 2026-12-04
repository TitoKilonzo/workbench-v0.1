"use client";

import { useState } from "react";
import type { Condition, Scalar, Step, Version } from "@/lib/api";
import { AGGREGATIONS, Field, newStepId, OPERATIONS, OPERATORS } from "@/lib/steps";

interface Measure { column: string; aggregation: string; alias: string }

const split = (text: string) => text.split(",").map((s) => s.trim()).filter(Boolean);
const scalar = (text: string): Scalar => {
  if (text === "true") return true;
  if (text === "false") return false;
  // Keep text such as "007" intact.
  return text !== "" && String(Number(text)) === text ? Number(text) : text;
};

function initial(op: string): Record<string, unknown> {
  const values: Record<string, unknown> = {};
  for (const field of OPERATIONS[op]?.fields ?? []) {
    values[field.key] = field.initial ?? (field.kind === "columns" ? [] : "");
    if (field.kind === "conditions") values[field.key] = [{ column: "", operator: "eq", raw: "" }];
    if (field.kind === "measures") {
      values[field.key] = [{ column: "", aggregation: "sum", alias: "" }];
    }
  }
  return values;
}

type DraftCondition = { column: string; operator: string; raw: string };

function toCondition({ column, operator, raw }: DraftCondition, type?: string): Condition {
  if (operator === "is_null" || operator === "not_null") return { column, operator };
  const numeric = /^(U?Int|Float|Decimal)/.test(type ?? "");
  const parse = (v: string): Scalar =>
    type === "Boolean" ? v.toLowerCase() === "true"
      : numeric && v !== "" && !Number.isNaN(Number(v)) ? Number(v)
        : type ? v : scalar(v);
  if (operator === "in") return { column, operator, value: split(raw).map(parse) };
  return { column, operator, value: operator === "contains" ? raw : parse(raw) };
}

export default function StepForm({ columns, datasets, onAdd }: {
  columns: { name: string; type: string }[]; datasets: Version[]; onAdd: (step: Step) => void;
}) {
  const [op, setOp] = useState("fill_nulls");
  const [values, setValues] = useState<Record<string, unknown>>(() => initial("fill_nulls"));
  const set = (key: string, value: unknown) => setValues((old) => ({ ...old, [key]: value }));
  const names = columns.map((c) => c.name);

  const columnSelect = (value: string, change: (v: string) => void) => (
    <select value={value} onChange={(e) => change(e.target.value)} aria-label="Column" required>
      <option value="">Select a column</option>
      {names.map((n) => <option key={n}>{n}</option>)}
    </select>
  );

  function control(field: Field) {
    const value = values[field.key];
    switch (field.kind) {
      case "column":
        return columnSelect(value as string, (v) => set(field.key, v));
      case "columns":
        return (
          <select multiple size={Math.min(6, names.length || 1)} value={value as string[]}
            onChange={(e) =>
              set(field.key, [...e.target.selectedOptions].map((o) => o.value))}>
            {names.map((n) => <option key={n}>{n}</option>)}
          </select>
        );
      case "select":
        return (
          <select value={value as string} onChange={(e) => set(field.key, e.target.value)}>
            {field.options?.map((o) => <option key={o}>{o}</option>)}
          </select>
        );
      case "check":
        return <input type="checkbox" checked={value as boolean}
          onChange={(e) => set(field.key, e.target.checked)} />;
      case "dataset":
        return (
          <select value={value as string} onChange={(e) => set(field.key, e.target.value)}>
            <option value="">Select a dataset</option>
            {datasets.map((d) => <option key={d.id} value={d.id}>{d.name} v{d.number}</option>)}
          </select>
        );
      case "conditions":
      case "measures": {
        const items = value as (DraftCondition & Measure)[];
        const edit = (i: number, patch: Partial<DraftCondition & Measure>) =>
          set(field.key, items.map((item, j) => (i === j ? { ...item, ...patch } : item)));
        return (
          <div className="stack">
            {items.map((item, i) => (
              <div className="row" key={i}>
                {columnSelect(item.column, (column) => edit(i, { column }))}
                {field.kind === "conditions" ? (
                  <>
                    <select value={item.operator} aria-label="Operator"
                      onChange={(e) => edit(i, { operator: e.target.value })}>
                      {OPERATORS.map((o) => <option key={o}>{o}</option>)}
                    </select>
                    <input value={item.raw} placeholder="value" aria-label="Value"
                      onChange={(e) => edit(i, { raw: e.target.value })} />
                  </>
                ) : (
                  <>
                    <select value={item.aggregation} aria-label="Aggregation"
                      onChange={(e) => edit(i, { aggregation: e.target.value })}>
                      {AGGREGATIONS.map((o) => <option key={o}>{o}</option>)}
                    </select>
                    <input value={item.alias} placeholder="new name" aria-label="New name"
                      onChange={(e) => edit(i, { alias: e.target.value })} />
                  </>
                )}
              </div>
            ))}
            <button type="button" onClick={() => set(field.key, [...items,
              { column: "", operator: "eq", raw: "", aggregation: "sum", alias: "" }])}>
              Add another
            </button>
          </div>
        );
      }
      default:
        return <input type={field.kind === "number" ? "number" : "text"} step="any"
          value={value as string} onChange={(e) => set(field.key, e.target.value)} />;
    }
  }

  function submit(event: React.FormEvent) {
    event.preventDefault();
    const step: Step = { id: newStepId(), op };
    for (const field of OPERATIONS[op]?.fields ?? []) {
      const value = values[field.key];
      if (field.optional && (value === "" || (Array.isArray(value) && !value.length))) continue;
      if (field.kind === "list") step[field.key] = split(value as string);
      else if (field.kind === "number") step[field.key] = Number(value);
      else if (field.kind === "conditions") {
        step[field.key] = (value as DraftCondition[]).map((c) =>
          toCondition(c, columns.find((col) => col.name === c.column)?.type));
      } else if (field.kind === "measures") {
        step[field.key] = (value as Measure[]).map(({ column, aggregation, alias }) =>
          ({ column, aggregation, alias: alias || `${column}_${aggregation}` }));
      } else step[field.key] = value;
    }
    onAdd(step);
  }

  return (
    <form className="stack" onSubmit={submit}>
      <label>Operation
        <select value={op}
          onChange={(e) => { setOp(e.target.value); setValues(initial(e.target.value)); }}>
          {Object.entries(OPERATIONS).map(([key, v]) =>
            <option key={key} value={key}>{v.label}</option>)}
        </select>
      </label>
      {OPERATIONS[op]?.fields.map((field) => (
        <label key={`${op}-${field.key}`}>{field.label}{control(field)}</label>
      ))}
      <button className="button-primary" type="submit">Add step</button>
    </form>
  );
}
