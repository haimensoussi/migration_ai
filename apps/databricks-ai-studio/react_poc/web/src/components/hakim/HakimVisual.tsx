/** Visuels produits par HAKIM (creer_smartart, creer_visuel, creer_carte), equivalent de views/hakim.show_visual.
 *  SmartArt dessine avec React Flow a partir de sa structure (elements, liens) : pas de Graphviz dans le navigateur.
 *  Graphiques : ECharts (meme correspondance des types que tools/chart_tools.vega_spec).
 *  Carte (F12) : nuage de points longitude / latitude en ECharts, a l'echelle (sans fond de carte : aucun appel a un
 *  serveur de tuiles externe), infobulle des colonnes choisies, points aussi en tableau. */
import { Background, Handle, MarkerType, Position, ReactFlow, type Edge, type Node, type NodeProps } from "@xyflow/react";
import type { EChartsOption } from "echarts";
import { useEffect, useMemo, useState } from "react";
import { CHART_COLORS, EChart } from "@/components/charts/EChart";
import { api, type ChartVisual, type HakimVisualData, type MapVisual, type SmartArt } from "@/lib/api";

const W = 170;
const H = 58;
const GX = 28;
const GY = 64;
const KIND: Record<string, string> = { processus: "Processus", cycle: "Cycle", hierarchie: "Hiérarchie", relation: "Relations", matrice: "Matrice" };

type Dir = "TB" | "LR";
type SaData = { texte: string; detail: string; color: string; dir: Dir };
type SaNode = Node<SaData, "sa">;

function SaCard({ data }: NodeProps<SaNode>) {
  const tb = data.dir === "TB";
  return (
    <div className="rounded-md border border-hair bg-white px-2 py-1 text-left" style={{ width: W, height: H, borderTop: `3px solid ${data.color}` }} title={data.detail || data.texte}>
      <Handle type="target" position={tb ? Position.Top : Position.Left} style={{ opacity: 0 }} />
      <p className="line-clamp-2 text-[12px] font-semibold leading-tight">{data.texte}</p>
      {data.detail && <p className="truncate text-xxs text-muted">{data.detail}</p>}
      <Handle type="source" position={tb ? Position.Bottom : Position.Right} style={{ opacity: 0 }} />
    </div>
  );
}
const nodeTypes = { sa: SaCard };

/** Positions des elements selon la forme (memes regles que tools/smartart_tools.build_smartart). */
export function layout(sa: SmartArt): { pos: { x: number; y: number }[]; depth: number[]; edges: [number, number, string][]; dir: Dir } {
  const items = sa.elements;
  const n = items.length;
  const idx = new Map(items.map((it, i) => [it.texte.toLowerCase(), i]));
  if (sa.forme === "hierarchie") {
    const kids: number[][] = items.map(() => []);
    const roots: number[] = [];
    items.forEach((it, i) => {
      const p = it.parent ? idx.get(it.parent.toLowerCase()) : undefined;
      if (p === undefined || p === i) roots.push(i);
      else kids[p].push(i);
    });
    const x = new Array<number>(n).fill(0);
    const depth = new Array<number>(n).fill(0);
    let cursor = 0;
    const seen = new Set<number>();
    const place = (i: number, d: number): number => {
      if (seen.has(i)) return x[i];                 // garde-fou : boucle deja refusee cote Core
      seen.add(i);
      depth[i] = d;
      if (!kids[i].length) x[i] = cursor++;
      else {
        const xs = kids[i].map((k) => place(k, d + 1));
        x[i] = (Math.min(...xs) + Math.max(...xs)) / 2;
      }
      return x[i];
    };
    roots.forEach((r) => place(r, 0));
    const edges: [number, number, string][] = [];
    items.forEach((it, i) => {
      const p = it.parent ? idx.get(it.parent.toLowerCase()) : undefined;
      if (p !== undefined && p !== i) edges.push([p, i, ""]);
    });
    return { pos: x.map((v, i) => ({ x: v * (W + GX), y: depth[i] * (H + GY) })), depth, edges, dir: "TB" };
  }
  if (sa.forme === "cycle") {
    const r = Math.max(140, (n * (W + GX)) / (2 * Math.PI));
    const pos = items.map((_, i) => {
      const a = -Math.PI / 2 + (2 * Math.PI * i) / n;
      return { x: r + r * Math.cos(a), y: r + r * Math.sin(a) };
    });
    return { pos, depth: items.map((_, i) => i), edges: items.map((_, i) => [i, (i + 1) % n, ""] as [number, number, string]), dir: "LR" };
  }
  if (sa.forme === "relation") {
    const cols = Math.max(1, Math.ceil(Math.sqrt(n)));
    const pos = items.map((_, i) => ({ x: (i % cols) * (W + GX * 3), y: Math.floor(i / cols) * (H + GY) }));
    const edges = (sa.liens ?? [])
      .map((l) => [idx.get(l.de.toLowerCase()), idx.get(l.vers.toLowerCase()), l.libelle ?? ""] as const)
      .filter((e): e is readonly [number, number, string] => e[0] !== undefined && e[1] !== undefined)
      .map((e) => [e[0], e[1], e[2]] as [number, number, string]);
    return { pos, depth: items.map((_, i) => i), edges, dir: "LR" };
  }
  // processus : chaine de gauche a droite
  return {
    pos: items.map((_, i) => ({ x: i * (W + GX), y: 0 })),
    depth: items.map((_, i) => i),
    edges: items.slice(1).map((_, i) => [i, i + 1, ""] as [number, number, string]),
    dir: "LR",
  };
}

function Matrix({ sa }: { sa: SmartArt }) {
  return (
    <div>
      <div className="grid grid-cols-2 gap-1.5">
        {sa.elements.slice(0, 4).map((it, i) => (
          <div key={it.texte} className="rounded-md border border-hair px-2 py-1.5" style={{ borderTop: `3px solid ${CHART_COLORS[i % CHART_COLORS.length]}` }}>
            <p className="text-xs font-semibold">{it.texte}</p>
            {it.detail && <p className="text-xxs text-muted">{it.detail}</p>}
          </div>
        ))}
      </div>
      {(sa.axe_x || sa.axe_y) && <p className="mt-1 text-xxs text-muted">{[sa.axe_x && `Axe horizontal : ${sa.axe_x}`, sa.axe_y && `Axe vertical : ${sa.axe_y}`].filter(Boolean).join(" · ")}</p>}
    </div>
  );
}

function SmartArtView({ sa }: { sa: SmartArt }) {
  const { nodes, edges, height } = useMemo(() => {
    const l = layout(sa);
    const nodes: SaNode[] = sa.elements.map((it, i) => ({
      id: `n${i}`, type: "sa", position: l.pos[i], draggable: false,
      data: { texte: it.texte, detail: it.detail ?? "", color: CHART_COLORS[l.depth[i] % CHART_COLORS.length], dir: l.dir },
    }));
    const edges: Edge[] = l.edges.map(([a, b, lab], k) => ({
      id: `e${k}`, source: `n${a}`, target: `n${b}`, label: lab || undefined, type: l.dir === "TB" ? "smoothstep" : "default",
      markerEnd: { type: MarkerType.ArrowClosed, color: "#888888" }, style: { stroke: "#888888", strokeWidth: 1.4 },
    }));
    const maxY = Math.max(0, ...l.pos.map((p) => p.y));
    return { nodes, edges, height: Math.min(520, Math.max(160, maxY + H + 60)) };
  }, [sa]);
  return (
    <div className="rounded-md border border-hair" style={{ height }}>
      <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView fitViewOptions={{ padding: 0.12 }} nodesConnectable={false}
        elementsSelectable={false} proOptions={{ hideAttribution: true }} minZoom={0.2}>
        <Background gap={16} color="#EEEEEE" />
      </ReactFlow>
    </div>
  );
}

export function SmartArtBlock({ sa }: { sa: SmartArt }) {
  return (
    <div>
      <p className="mb-1 text-xs font-semibold">{sa.titre}</p>
      {sa.forme === "matrice" ? <Matrix sa={sa} /> : <SmartArtView sa={sa} />}
      <details className="mt-1 text-xxs">
        <summary className="cursor-pointer text-muted">{sa.id} · schéma {(KIND[sa.forme] ?? sa.forme).toLowerCase()} · {sa.elements.length} éléments</summary>
        <ul className="mt-1 list-disc pl-4">
          {sa.elements.map((it) => (
            <li key={it.texte}><b>{it.texte}</b>{it.detail ? ` — ${it.detail}` : ""}{it.parent ? ` (sous ${it.parent})` : ""}</li>
          ))}
          {(sa.liens ?? []).map((l, i) => <li key={`l${i}`}>{l.de} → {l.vers}{l.libelle ? ` : ${l.libelle}` : ""}</li>)}
        </ul>
      </details>
    </div>
  );
}

const num = (v: unknown) => (typeof v === "number" ? v : Number(v));

/** Option ECharts equivalente a la specification Vega-Lite de tools/chart_tools.vega_spec. */
export function chartOption(v: ChartVisual): EChartsOption {
  const rows = [...v.lignes];
  const color = v.couleur ?? "";
  const sorted = v.tri !== false && (v.type === "barres" || v.type === "barres_horizontales");
  if (sorted && !color) rows.sort((a, b) => num(b[v.y]) - num(a[v.y]));
  const base = { title: { text: v.titre, textStyle: { fontSize: 13 } }, tooltip: { trigger: v.type === "camembert" || v.type === "nuage" ? "item" : "axis" }, grid: { left: 48, right: 16, top: 44, bottom: 40, containLabel: true } } as EChartsOption;
  if (v.type === "camembert") {
    return { ...base, legend: { bottom: 0, type: "scroll" }, series: [{ type: "pie", radius: ["35%", "65%"], data: rows.map((r) => ({ name: String(r[v.x]), value: num(r[v.y]) })) }] };
  }
  if (v.type === "nuage") {
    return { ...base, xAxis: { type: "value", name: v.x }, yAxis: { type: "value", name: v.y }, series: [{ type: "scatter", data: rows.map((r) => [num(r[v.x]), num(r[v.y])]) }] };
  }
  const cats = [...new Set(rows.map((r) => String(r[v.x])))];
  const groups = color ? [...new Set(rows.map((r) => String(r[color])))] : [""];
  const kind = v.type === "courbe" || v.type === "aire" ? "line" : "bar";
  const series = groups.map((g) => ({
    name: g || v.y, type: kind, stack: v.type === "aire" && color ? "total" : undefined, areaStyle: v.type === "aire" ? {} : undefined,
    data: cats.map((c) => {
      const hit = rows.filter((r) => String(r[v.x]) === c && (!color || String(r[color]) === g));
      return hit.length ? hit.reduce((s, r) => s + num(r[v.y]), 0) : null;
    }),
  }));
  const cat = { type: "category" as const, data: cats, name: v.x };
  const val = { type: "value" as const, name: v.y };
  const horiz = v.type === "barres_horizontales";
  return { ...base, legend: color ? { bottom: 0, type: "scroll" } : undefined, xAxis: horiz ? val : cat, yAxis: horiz ? { ...cat, inverse: true } : val, series } as EChartsOption;
}

function Rows({ rows, cols }: { rows: Record<string, unknown>[]; cols: string[] }) {
  const keys = cols.length ? cols : Object.keys(rows[0] ?? {});
  return (
    <div className="max-h-72 overflow-auto rounded-md border border-hair">
      <table className="w-full text-xxs">
        <thead className="sticky top-0 bg-white"><tr>{keys.map((k) => <th key={k} className="border-b border-hair px-1.5 py-1 text-left font-medium">{k}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}>{keys.map((k) => <td key={k} className="border-b border-hair px-1.5 py-0.5">{r[k] === null || r[k] === undefined ? "" : String(r[k])}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

function Query({ id, sql, n, tronque }: { id: string; sql: string; n: number; tronque: boolean }) {
  if (!sql) return null;
  return (
    <details className="mt-1 text-xxs">
      <summary className="cursor-pointer text-muted">{id} · requête et données ({n} lignes{tronque ? ", tronqué" : ""})</summary>
      <pre className="mt-1 overflow-x-auto whitespace-pre-wrap rounded-md border border-hair p-1.5">{sql}</pre>
    </details>
  );
}

function ChartBlock({ v }: { v: ChartVisual }) {
  const option = useMemo(() => chartOption(v), [v]);
  return (
    <div>
      {v.type === "tableau" ? <><p className="mb-1 text-xs font-semibold">{v.titre}</p><Rows rows={v.lignes} cols={v.colonnes} /></> : <EChart option={option} height={340} />}
      <Query id={v.id} sql={v.requete} n={v.lignes.length} tronque={v.tronque} />
    </div>
  );
}

export function mapOption(v: MapVisual): EChartsOption {
  const tips = v.infobulle.filter((c) => c !== "_lat" && c !== "_lon");
  const pts = v.points
    .map((p) => ({ lon: Number(p._lon), lat: Number(p._lat), p }))
    .filter((x) => Number.isFinite(x.lon) && Number.isFinite(x.lat));
  const lons = pts.map((x) => x.lon);
  const lats = pts.map((x) => x.lat);
  const pad = (a: number[]) => {
    const lo = Math.min(...a), hi = Math.max(...a), m = Math.max((hi - lo) * 0.08, 0.05);
    return [lo - m, hi + m];
  };
  const [x0, x1] = pts.length ? pad(lons) : [-5, 10];
  const [y0, y1] = pts.length ? pad(lats) : [41, 51.5];
  return {
    title: { text: v.titre, left: "center", textStyle: { fontSize: 13 } },
    grid: { left: 48, right: 16, top: 36, bottom: 40 },
    tooltip: {
      trigger: "item",
      formatter: (o: unknown) => {
        const d = (o as { data?: { p?: Record<string, unknown> } }).data?.p ?? {};
        const head = `lat ${String(d._lat)} · lon ${String(d._lon)}`;
        return [head, ...tips.map((c) => `${c} : ${String(d[c] ?? "")}`)].join("<br/>");
      },
    },
    xAxis: { type: "value", name: "longitude", min: x0, max: x1, axisLabel: { formatter: (n: number) => n.toFixed(2) } },
    yAxis: { type: "value", name: "latitude", min: y0, max: y1, axisLabel: { formatter: (n: number) => n.toFixed(2) } },
    series: [{ type: "scatter", symbolSize: 7, itemStyle: { color: CHART_COLORS[0] }, data: pts.map((x) => ({ value: [x.lon, x.lat], p: x.p })) }],
  };
}

function MapBlock({ v }: { v: MapVisual }) {
  const cols = ["_lat", "_lon", ...v.infobulle.filter((c) => c !== "_lat" && c !== "_lon")];
  const option = useMemo(() => mapOption(v), [v]);
  return (
    <div>
      <p className="mb-1 text-xxs text-muted">Carte : {v.nombre_points} points (longitude / latitude, sans fond de carte).{v.message ? ` ${v.message}` : ""}</p>
      {v.points.length > 0 && <EChart option={option} height={380} />}
      {v.points.length > 0 && (
        <details className="mt-1 text-xxs">
          <summary className="cursor-pointer text-muted">Points en tableau</summary>
          <Rows rows={v.points} cols={cols} />
        </details>
      )}
      <Query id={v.id} sql={v.requete} n={v.points.length} tronque={v.tronque} />
    </div>
  );
}

export function HakimVisual({ id }: { id: string }) {
  const [v, setV] = useState<HakimVisualData | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    let alive = true;
    api.hakimVisual(id).then((x) => alive && setV(x)).catch((e: Error) => alive && setErr(e.message));
    return () => { alive = false; };
  }, [id]);
  if (err) return <p className="mt-1.5 text-xxs">Visuel {id} indisponible : {err}</p>;
  if (!v) return <p className="mt-1.5 text-xxs text-muted">Chargement du visuel {id}…</p>;
  return (
    <div className="mt-2">
      {v.type === "smartart" ? <SmartArtBlock sa={v as SmartArt} /> : v.type === "carte" ? <MapBlock v={v as MapVisual} /> : <ChartBlock v={v as ChartVisual} />}
    </div>
  );
}
