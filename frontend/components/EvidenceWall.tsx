"use client";

import { Background, Controls, MarkerType, ReactFlow, type Edge, type Node } from "@xyflow/react";
import { scaleLinear } from "d3-scale";
import type { EvidenceWallGraph } from "@/lib/api";

interface EvidenceWallProps {
  graph: EvidenceWallGraph;
}

export default function EvidenceWall({ graph }: EvidenceWallProps) {
  const intensity = scaleLinear<string>().domain([0, 1]).range(["#1e293b", "#38bdf8"]);
  const claimNodes = graph.nodes.filter((node) => node.type === "claim");
  const sourceNodes = graph.nodes.filter((node) => node.type === "source");

  const nodes: Node[] = [
    ...claimNodes.map((node, index) => ({
      id: node.id,
      position: { x: 30, y: index * 145 },
      data: { label: node.label },
      style: {
        width: 280,
        borderRadius: 20,
        border: "1px solid rgba(148,163,184,0.25)",
        background: "rgba(15,23,42,0.92)",
        color: "#f8fafc",
        boxShadow: "0 0 25px rgba(14,165,233,0.08)",
      },
    })),
    ...sourceNodes.map((node, index) => ({
      id: node.id,
      position: { x: 390, y: (index % Math.max(claimNodes.length, 1)) * 145 + (index >= claimNodes.length ? 70 : 0) },
      data: { label: node.label },
      style: {
        width: 240,
        borderRadius: 18,
        border: "1px solid rgba(56,189,248,0.22)",
        background: intensity(node.stance === "supports" ? 1 : node.stance === "contradicts" ? 0.15 : 0.45),
        color: "#f8fafc",
      },
    })),
  ];

  const edges: Edge[] = graph.edges.map((edge) => ({
    id: edge.id,
    source: edge.source,
    target: edge.target,
    label: edge.label,
    markerEnd: { type: MarkerType.ArrowClosed, color: "#38bdf8" },
    style: { stroke: "#38bdf8", strokeOpacity: 0.55 },
    labelStyle: { fill: "#cbd5e1", fontSize: 11 },
  }));

  return (
    <div className="rounded-3xl border border-sky-400/15 bg-slate-950/85 p-5">
      <div className="mb-4">
        <p className="text-xs uppercase tracking-[0.3em] text-slate-500">Evidence Wall</p>
        <h3 className="text-lg font-semibold text-white">Claim-to-source network</h3>
      </div>

      <div className="h-[26rem] overflow-hidden rounded-3xl border border-slate-800 bg-[radial-gradient(circle_at_top,rgba(14,165,233,0.08),transparent_55%),#020617]">
        <ReactFlow nodes={nodes} edges={edges} fitView proOptions={{ hideAttribution: true }}>
          <Background color="#1e293b" gap={28} />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>
    </div>
  );
}
