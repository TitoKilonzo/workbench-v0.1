"use client";

import { Background, Controls, Edge, Node, ReactFlow } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useEffect, useState } from "react";
import { api, errorText } from "@/lib/api";

interface Graph {
  nodes: { id: string; kind: string; label: string; detail: string }[];
  edges: { source: string; target: string; label: string }[];
}

// Place each node one column to the right of its deepest source.
function layout(graph: Graph): { nodes: Node[]; edges: Edge[] } {
  const depth = new Map<string, number>(graph.nodes.map((n) => [n.id, 0]));
  for (let pass = 0; pass < graph.nodes.length; pass += 1) {
    let changed = false;
    for (const edge of graph.edges) {
      const next = (depth.get(edge.source) ?? 0) + 1;
      if (next > (depth.get(edge.target) ?? 0)) {
        depth.set(edge.target, next);
        changed = true;
      }
    }
    if (!changed) break;
  }
  const used = new Map<number, number>();
  return {
    nodes: graph.nodes.map((n) => {
      const column = depth.get(n.id) ?? 0;
      const row = used.get(column) ?? 0;
      used.set(column, row + 1);
      return {
        id: n.id, position: { x: column * 280, y: row * 100 },
        sourcePosition: "right" as Node["sourcePosition"],
        targetPosition: "left" as Node["targetPosition"],
        data: { label: <><strong>{n.label}</strong><br />{n.detail}</> },
        className: n.kind === "model" ? "node-model" : "node-dataset",
        style: { width: 200 },
      };
    }),
    edges: graph.edges.map((e, i) => ({ id: `e${i}`, ...e })),
  };
}

export default function LineageTab({ projectId }: { projectId: string }) {
  const [graph, setGraph] = useState<ReturnType<typeof layout>>();
  const [error, setError] = useState("");
  useEffect(() => {
    api<Graph>(`/projects/${projectId}/lineage`).then((g) => setGraph(layout(g)))
      .catch((e) => setError(errorText(e)));
  }, [projectId]);

  if (error) return <p className="error">{error}</p>;
  if (!graph) return <p className="muted">Loading...</p>;
  if (!graph.nodes.length) return <p className="muted">Nothing to show yet.</p>;
  return (
    <div className="flow">
      <ReactFlow nodes={graph.nodes} edges={graph.edges} fitView nodesConnectable={false}>
        <Background />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
