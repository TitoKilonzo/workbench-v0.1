"use client";

import * as echarts from "echarts";
import { useEffect, useRef } from "react";
import type { ChartData, ChartSpec, Point, Scalar } from "@/lib/api";

const PALETTE = ["#0047ab", "#0b1b33", "#6f93d6", "#7a8f00", "#a9b8d0", "#3a66c4"];

function option(spec: ChartSpec, points: Point[]): echarts.EChartsOption {
  const base: echarts.EChartsOption = {
    color: PALETTE,
    animation: false,
    tooltip: { trigger: spec.type === "pie" || spec.type === "scatter" ? "item" : "axis" },
    grid: { left: 56, right: 16, top: 32, bottom: 56 },
  };
  if (spec.type === "pie") {
    return { ...base, series: [{ type: "pie", radius: ["40%", "70%"],
      data: points.map((p) => ({ name: String(p.x), value: p.y ?? 0 })) }] };
  }
  if (spec.type === "scatter") {
    // Binned server-side: symbol size shows how many rows fall in each cell.
    return { ...base, xAxis: { type: "value", name: spec.x, scale: true },
      yAxis: { type: "value", name: spec.y ?? "", scale: true },
      series: [{ type: "scatter",
        data: points.map((p) => [Number(p.x), p.y ?? 0, p.count ?? 1]),
        symbolSize: (value: unknown) => 4 + Math.sqrt((value as number[])[2] ?? 1) * 2 }] };
  }
  const labels = [...new Set(points.map((p) => String(p.x)))];
  const groups = [...new Set(points.map((p) => p.series ?? ""))];
  const type = spec.type === "line" ? "line" : "bar";
  return {
    ...base,
    legend: spec.series ? { type: "scroll", top: 0 } : undefined,
    xAxis: { type: "category", data: labels, axisLabel: { hideOverlap: true } },
    yAxis: { type: "value" },
    series: groups.map((group) => {
      const values = new Map(
        points.filter((p) => (p.series ?? "") === group).map((p) => [String(p.x), p.y]));
      return { type, name: group || (spec.y ?? "count"),
        barCategoryGap: spec.type === "histogram" ? "2%" : "30%",
        data: labels.map((label) => values.get(label) ?? null) };
    }),
  };
}

export default function Chart({ spec, result, onSelect, height = 320 }: {
  spec: ChartSpec; result: ChartData; onSelect?: (value: Scalar) => void; height?: number;
}) {
  const element = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!element.current) return;
    const chart = echarts.init(element.current);
    chart.setOption(option(spec, result.data));
    chart.on("click", (event) => {
      if (spec.type !== "bar" && spec.type !== "pie" && spec.type !== "line") return;
      const point = result.data.find((p) => String(p.x) === event.name);
      if (point?.x !== null && point?.x !== undefined) onSelect?.(point.x);
    });
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(element.current);
    return () => { observer.disconnect(); chart.dispose(); };
  }, [spec, result, onSelect]);

  if (!result.data.length) return <p className="muted">No data for this chart.</p>;
  return (
    <>
      <div ref={element} style={{ height }} />
      {result.truncated && <p className="muted">Showing the first categories only.</p>}
    </>
  );
}
