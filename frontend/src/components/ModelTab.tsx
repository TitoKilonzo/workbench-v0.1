"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { api, ChartData, ChartSpec, errorText, Version, waitForJob } from "@/lib/api";
import Chart from "./Chart";
import DataTable from "./DataTable";

type Row = Record<string, string | number | null>;
interface Report {
  primary_metric: string; leaderboard: Row[];
  importance?: { feature: string; importance: number }[]; importance_method?: string;
  forecast?: { date: string; forecast: number; low_80: number; high_80: number }[];
  history?: { date: string; value: number }[];
  beats_baseline?: boolean; filled_gaps?: number; folds?: number;
}
interface Model {
  id: string; name: string; number: number; task: string; algorithm: string;
  target: string | null; stage: string; can_predict: boolean; report: Report;
}

const round = (v: string | number | null | undefined) =>
  typeof v === "number" ? Number(v.toPrecision(4)) : (v ?? null);

function ModelCard({ model, canEdit, onStage, onPredict }: {
  model: Model; canEdit: boolean; onStage: (stage: string) => void; onPredict: () => void;
}) {
  const report = model.report;
  // The database does not keep key order, so put the name first explicitly.
  const columns = ["algorithm", ...Object.keys(report.leaderboard[0] ?? {})
    .filter((k) => k !== "algorithm" && !k.endsWith("_std")).sort()];
  const chart = useMemo<{ spec: ChartSpec; data: ChartData } | null>(() => {
    if (report.forecast) {
      return {
        spec: { type: "line", x: "date", y: "value", series: "series", aggregation: "sum",
          filters: [] },
        data: { truncated: false, data: [
          ...(report.history ?? []).map((p) => ({ x: p.date, y: p.value, series: "actual" })),
          ...report.forecast.map((p) => ({ x: p.date, y: p.forecast, series: "forecast" })),
          ...report.forecast.map((p) => ({ x: p.date, y: p.low_80, series: "low 80%" })),
          ...report.forecast.map((p) => ({ x: p.date, y: p.high_80, series: "high 80%" })),
        ] },
      };
    }
    if (!report.importance?.length) return null;
    return {
      spec: { type: "bar", x: "feature", y: "importance", aggregation: "sum", filters: [] },
      data: { truncated: false, data: report.importance.slice(0, 20)
        .map((i) => ({ x: i.feature, y: i.importance })) },
    };
  }, [report]);

  return (
    <article className="card stack">
      <div className="row between">
        <h3>{model.name} v{model.number}: {model.task} ({model.algorithm})</h3>
        <span className="chip">{model.stage}</span>
      </div>
      {report.beats_baseline === false && (
        <p className="error">A seasonal naive forecast was more accurate. Treat with caution.</p>
      )}
      {model.algorithm === "baseline" && (
        <p className="error">
          No model beat the baseline. These features do not predict the target; do not rely on it.
        </p>
      )}
      {!!report.filled_gaps && <p className="muted">{report.filled_gaps} empty periods filled.</p>}
      <p className="muted">
        {report.folds ? `Cross-validated (${report.folds} folds). ` : ""}
        Selected on {report.primary_metric}.
      </p>
      <DataTable columns={columns}
        rows={report.leaderboard.map((row) => columns.map((c) => round(row[c])))} />
      {chart && (
        <>
          <p className="muted">
            {report.forecast ? "History and forecast"
              : `Feature importance: ${report.importance_method}`}
          </p>
          <Chart spec={chart.spec} result={chart.data} height={260} />
        </>
      )}
      {canEdit && (
        <div className="row">
          <label>Stage
            <select value={model.stage} onChange={(e) => onStage(e.target.value)}>
              <option>candidate</option><option>production</option><option>archived</option>
            </select>
          </label>
          {model.can_predict && <button onClick={onPredict}>Score the selected dataset</button>}
        </div>
      )}
    </article>
  );
}

export default function ModelTab({ projectId, version, canEdit, onDatasetsChanged }: {
  projectId: string; version: Version; canEdit: boolean;
  onDatasetsChanged: () => Promise<void>;
}) {
  const [models, setModels] = useState<Model[]>([]);
  const [task, setTask] = useState("regression");
  const [name, setName] = useState("");
  const [target, setTarget] = useState("");
  const [features, setFeatures] = useState<string[]>([]);
  const [algorithm, setAlgorithm] = useState("auto");
  const [date, setDate] = useState("");
  const [frequency, setFrequency] = useState("day");
  const [horizon, setHorizon] = useState(14);
  const [aggregation, setAggregation] = useState("sum");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const names = version.columns.map((c) => c.name);

  const load = useCallback(() => {
    api<Model[]>(`/projects/${projectId}/models?size=20`).then(setModels)
      .catch((e) => setMessage(errorText(e)));
  }, [projectId]);
  useEffect(load, [load]);

  async function job(path: string, body: unknown, done: string) {
    setBusy(true);
    setMessage("Working...");
    try {
      const result = await waitForJob(await api<{ job_id: string }>(path, "POST", body));
      setMessage(done);
      load();
      if (result.result_version_id) await onDatasetsChanged();
    } catch (e) {
      setMessage(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  const select = (label: string, value: string, change: (v: string) => void) => (
    <label>{label}
      <select required value={value} onChange={(e) => change(e.target.value)}>
        <option value="">Select a column</option>
        {names.map((n) => <option key={n}>{n}</option>)}
      </select>
    </label>
  );

  return (
    <div className="split">
      <aside>
        {!canEdit ? <p className="muted">Training needs the editor role.</p> : (
          <form className="stack" onSubmit={(e) => {
            e.preventDefault();
            if (task === "forecast") {
              void job(`/versions/${version.id}/forecast`,
                { name, date, value: target, frequency, horizon, aggregation },
                "Forecast saved. Its values are a new dataset in the list.");
            } else {
              void job(`/versions/${version.id}/train`, { name, task, features, algorithm,
                target: task === "clustering" ? null : target }, "Model registered.");
            }
          }}>
            <label>Task
              <select value={task}
                onChange={(e) => { setTask(e.target.value); setAlgorithm("auto"); }}>
                {["regression", "classification", "clustering", "forecast"].map((t) =>
                  <option key={t}>{t}</option>)}
              </select>
            </label>
            <label>Model name<input required value={name}
              onChange={(e) => setName(e.target.value)} /></label>
            {task === "forecast" ? (
              <>
                {select("Date column", date, setDate)}
                {select("Value column", target, setTarget)}
                <label>Period
                  <select value={frequency} onChange={(e) => setFrequency(e.target.value)}>
                    <option>day</option><option>week</option><option>month</option>
                  </select>
                </label>
                <label>Periods ahead<input type="number" min={1} max={366} value={horizon}
                  onChange={(e) => setHorizon(Number(e.target.value))} /></label>
                <label>Combine rows by
                  <select value={aggregation} onChange={(e) => setAggregation(e.target.value)}>
                    <option>sum</option><option>mean</option>
                  </select>
                </label>
              </>
            ) : (
              <>
                {task !== "clustering" && select("Target", target, setTarget)}
                <label>Features
                  <select multiple required size={Math.min(8, names.length)} value={features}
                    onChange={(e) =>
                      setFeatures([...e.target.selectedOptions].map((o) => o.value))}>
                    {names.filter((n) => task === "clustering" || n !== target).map((n) =>
                      <option key={n}>{n}</option>)}
                  </select>
                </label>
                {task !== "clustering" && (
                  <label>Mode
                    <select value={algorithm} onChange={(e) => setAlgorithm(e.target.value)}>
                      <option value="auto">Automatic: compare all with a baseline</option>
                      {["baseline", "linear", "random_forest", "lightgbm"].map((a) =>
                        <option key={a}>{a}</option>)}
                    </select>
                  </label>
                )}
              </>
            )}
            <button className="button-primary" type="submit" disabled={busy}>Train</button>
          </form>
        )}
      </aside>
      <section className="stack">
        {message && <p role="status">{message}</p>}
        <h3>Model registry</h3>
        {!models.length && <p className="muted">No models yet.</p>}
        {models.map((m) => (
          <ModelCard key={m.id} model={m} canEdit={canEdit}
            onStage={(stage) => {
              api(`/models/${m.id}/stage`, "POST", { stage }).then(load)
                .catch((e) => setMessage(errorText(e)));
            }}
            onPredict={() => job(`/models/${m.id}/predict`,
              { version_id: version.id, output_name: `${version.name}_scored` },
              "Scored. The result is a new dataset in the list.")} />
        ))}
      </section>
    </div>
  );
}
