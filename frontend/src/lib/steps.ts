// Form definitions for every pipeline operation. The server validates the result.
import type { Step } from "./api";

export type FieldKind =
  | "column" | "columns" | "text" | "number" | "select" | "check" | "list"
  | "dataset" | "conditions" | "measures";

export interface Field {
  key: string; label: string; kind: FieldKind;
  options?: string[]; initial?: unknown; optional?: boolean;
}

const AGGREGATIONS = ["sum", "mean", "median", "min", "max", "count", "n_unique", "first"];
export const OPERATORS = [
  "eq", "ne", "gt", "ge", "lt", "le", "in", "contains", "is_null", "not_null",
];
export { AGGREGATIONS };

const columns: Field = { key: "columns", label: "Columns", kind: "columns" };

export const OPERATIONS: Record<string, { label: string; fields: Field[] }> = {
  fill_nulls: { label: "Fill missing values", fields: [columns,
    { key: "strategy", label: "Strategy", kind: "select",
      options: ["value", "mean", "median", "mode", "forward", "backward"], initial: "median" },
    { key: "value", label: "Value (strategy 'value' only)", kind: "text", optional: true }] },
  drop_nulls: { label: "Drop rows with missing values", fields: [columns,
    { key: "how", label: "Drop when", kind: "select", options: ["any", "all"], initial: "any" }] },
  cast: { label: "Change type", fields: [columns,
    { key: "to", label: "New type", kind: "select", initial: "string",
      options: ["string", "integer", "float", "boolean", "date", "datetime"] },
    { key: "on_error", label: "Bad values", kind: "select", options: ["fail", "null"],
      initial: "fail" },
    { key: "format", label: "Date format, e.g. %d/%m/%Y", kind: "text", optional: true }] },
  deduplicate: { label: "Remove duplicates", fields: [
    { ...columns, label: "Columns (none selected = all)", optional: true },
    { key: "keep", label: "Keep", kind: "select", options: ["first", "last", "none"],
      initial: "first" }] },
  regex_replace: { label: "Regex replace", fields: [columns,
    { key: "pattern", label: "Pattern", kind: "text" },
    { key: "replacement", label: "Replacement", kind: "text", initial: "" }] },
  split_column: { label: "Split column", fields: [
    { key: "column", label: "Column", kind: "column" },
    { key: "delimiter", label: "Delimiter", kind: "text" },
    { key: "into", label: "New columns (comma separated)", kind: "list" },
    { key: "drop_source", label: "Drop original", kind: "check", initial: true }] },
  merge_columns: { label: "Merge columns", fields: [columns,
    { key: "into", label: "New column", kind: "text" },
    { key: "separator", label: "Separator", kind: "text", initial: " " },
    { key: "drop_sources", label: "Drop originals", kind: "check", initial: true }] },
  treat_outliers: { label: "Treat outliers", fields: [columns,
    { key: "action", label: "Action", kind: "select", options: ["clip", "null", "drop"],
      initial: "clip" },
    { key: "iqr_factor", label: "IQR factor", kind: "number", initial: 1.5 }] },
  filter: { label: "Filter rows", fields: [
    { key: "conditions", label: "Conditions", kind: "conditions" },
    { key: "combine", label: "Combine with", kind: "select", options: ["and", "or"],
      initial: "and" }] },
  join: { label: "Join dataset", fields: [
    { key: "dataset_version_id", label: "Dataset version", kind: "dataset" },
    { key: "left_on", label: "Keys in this data (comma separated)", kind: "list" },
    { key: "right_on", label: "Keys in the other data", kind: "list" },
    { key: "how", label: "Join type", kind: "select", initial: "left",
      options: ["inner", "left", "full", "semi", "anti"] }] },
  pivot: { label: "Pivot", fields: [
    { key: "index", label: "Row keys", kind: "columns" },
    { key: "on", label: "Column to spread", kind: "column" },
    { key: "on_values", label: "Values to make columns (comma separated)", kind: "list" },
    { key: "values", label: "Value column", kind: "column" },
    { key: "aggregation", label: "Aggregation", kind: "select", options: AGGREGATIONS,
      initial: "sum" }] },
  group_by: { label: "Group and aggregate", fields: [
    { key: "by", label: "Group by", kind: "columns" },
    { key: "measures", label: "Measures", kind: "measures" }] },
  drop_columns: { label: "Drop columns", fields: [columns] },
};

export function newStepId(): string {
  // crypto.randomUUID is unavailable on plain-HTTP origins other than localhost.
  return `s${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`;
}

export function describe(step: Step): string {
  const target = step.columns ?? step.column ?? step.by ?? step.index;
  const names = Array.isArray(target) ? target.join(", ") : String(target ?? "");
  const detail = step.strategy ?? step.to ?? step.action ?? step.how;
  return [names, detail].filter(Boolean).join(" - ");
}
