import { Background, Controls, Handle, Position, ReactFlow, type Edge, type Node, type NodeProps } from "@xyflow/react";
import { useMemo } from "react";
import type { Mesh, MeshNode } from "@/lib/api";
import { cn } from "@/lib/utils";

const W = 190;
const H = 62;
const GX = 22;
const GY = 70;
const BAR: Record<string, string> = { racine: "#76B900", manager: "#76B900", agent: "#764BA2", outil: "#20251C" };
const LABEL: Record<string, string> = { racine: "Manager principal", manager: "Manager", agent: "Agent", outil: "Outil" };

type MeshData = { node: MeshNode; selected: boolean };
type MeshFlowNode = Node<MeshData, "mesh">;

function MeshCard({ data }: NodeProps<MeshFlowNode>) {
  const n = data.node;
  return (
    <div
      className={cn("rounded-md border bg-white px-2.5 py-1.5 text-left", data.selected ? "border-ink" : "border-hair")}
      style={{ width: W, height: H, borderTop: `3px solid ${BAR[n.type] ?? "#20251C"}` }}
      title={n.mission || n.role}
    >
      <Handle type="target" position={Position.Top} style={{ opacity: 0 }} />
      <p className="text-xxs text-muted">{LABEL[n.type] ?? n.type}</p>
      <p className="truncate text-[12px] font-semibold">{n.name}</p>
      {n.role && <p className="truncate text-xxs">{n.role}</p>}
      <Handle type="source" position={Position.Bottom} style={{ opacity: 0 }} />
    </div>
  );
}

const nodeTypes = { mesh: MeshCard };

/** Disposition en peigne : feuilles alignees, parent centre au-dessus de ses enfants, liens orthogonaux. */
export function layout(mesh: Mesh, selected: string | null): { nodes: MeshFlowNode[]; edges: Edge[] } {
  const kids = new Map<string, string[]>();
  for (const [a, b] of mesh.edges) {
    if (!kids.has(a)) kids.set(a, []);
    kids.get(a)!.push(b);
  }
  const pos = new Map<string, { x: number; y: number }>();
  const seen = new Set<string>();
  let slot = 0;
  const place = (id: string, depth: number): number => {
    if (seen.has(id)) return pos.get(id)?.x ?? 0;
    seen.add(id);
    const children = (kids.get(id) ?? []).filter((c) => !seen.has(c));
    let x: number;
    if (children.length === 0) {
      x = slot * (W + GX);
      slot += 1;
    } else {
      const xs = children.map((c) => place(c, depth + 1));
      x = (Math.min(...xs) + Math.max(...xs)) / 2;
    }
    pos.set(id, { x, y: depth * (H + GY) });
    return x;
  };
  const incoming = new Set(mesh.edges.map((e) => e[1]));
  const roots = mesh.root ? [mesh.root] : [];
  for (const n of mesh.nodes) if (!incoming.has(n.id) && !roots.includes(n.id)) roots.push(n.id);
  roots.forEach((r) => place(r, 0));
  mesh.nodes.forEach((n) => {
    if (!seen.has(n.id)) place(n.id, n.level ?? 0);
  });
  const nodes: MeshFlowNode[] = mesh.nodes.map((n) => ({
    id: n.id,
    type: "mesh",
    position: pos.get(n.id) ?? { x: 0, y: 0 },
    data: { node: n, selected: n.id === selected },
    draggable: false,
    connectable: false,
  }));
  const edges: Edge[] = mesh.edges.map(([a, b], i) => ({ id: `e${i}-${a}-${b}`, source: a, target: b, type: "smoothstep" }));
  return { nodes, edges };
}

/** Agent Mesh dynamique (organisation AG10) et interactif : clic sur un noeud -> selection (contexte HAKIM). */
export function AgentMesh({ mesh, selected, onSelect }: { mesh: Mesh; selected: string | null; onSelect: (id: string | null) => void }) {
  const { nodes, edges } = useMemo(() => layout(mesh, selected), [mesh, selected]);
  return (
    <div className="h-[440px] rounded-lg border border-hair">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        fitView
        fitViewOptions={{ padding: 0.15 }}
        minZoom={0.2}
        nodesDraggable={false}
        nodesConnectable={false}
        onNodeClick={(_, n) => onSelect(n.id === selected ? null : n.id)}
        onPaneClick={() => onSelect(null)}
        proOptions={{ hideAttribution: true }}
      >
        <Background gap={18} size={0.8} color="#E3E5DF" />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
