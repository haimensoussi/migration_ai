/** Visuels produits par HAKIM (creer_smartart, creer_visuel, creer_carte), equivalent de views/hakim.show_visual.
 *  SmartArt dessine avec React Flow a partir de sa structure (elements, liens) : pas de Graphviz dans le navigateur.
 *  Graphiques : ECharts (meme correspondance des types que tools/chart_tools.vega_spec).
 *  Carte (F12) : nuage de points longitude / latitude en ECharts, a l'echelle (sans fond de carte : aucun appel a un
 *  serveur de tuiles externe), infobulle des colonnes choisies, points aussi en tableau. */
import { Background, Handle, MarkerType, Position, ReactFlow, type Edge, type Node, type NodeProps } from "@xyflow/react";
import type { EChartsOption } from "echarts";
import { useEffect, useMemo, useState } from "react";
import { CHART_COLORS, EChart } from "@/components/charts/EChart";
import { api, type ChartVisual, type DashboardKpi, type DashboardVisual, type GanttLever, type HakimVisualData, type MapVisual, type SmartArt } from "@/lib/api";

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

const FMT = (v: unknown) => {
  if (v === null || v === undefined) return "";
  if (typeof v === "number" && Math.abs(v) >= 1000) return v.toLocaleString("fr-FR");
  return String(v);
};

function Rows({ rows, cols }: { rows: Record<string, unknown>[]; cols: string[] }) {
  const keys = cols.length ? cols : Object.keys(rows[0] ?? {});
  const [sort, setSort] = useState<{ col: string; desc: boolean } | null>(null);
  const [filter, setFilter] = useState("");
  const filtered = useMemo(() => {
    let r = rows;
    if (filter) { const q = filter.toLowerCase(); r = r.filter((row) => keys.some((k) => String(row[k] ?? "").toLowerCase().includes(q))); }
    if (sort) r = [...r].sort((a, b) => {
      const va = a[sort.col]; const vb = b[sort.col];
      const na = Number(va), nb = Number(vb);
      const cmp = Number.isFinite(na) && Number.isFinite(nb) ? na - nb : String(va ?? "").localeCompare(String(vb ?? ""));
      return sort.desc ? -cmp : cmp;
    });
    return r;
  }, [rows, sort, filter, keys]);
  const csv = () => {
    const esc = (v: unknown) => { const s = FMT(v); return /[,"\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
    const lines = [keys.join(","), ...filtered.map((r) => keys.map((k) => esc(r[k])).join(","))].join("\n");
    const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([lines], { type: "text/csv" }));
    a.download = "export.csv"; a.click(); URL.revokeObjectURL(a.href);
  };
  return (
    <div>
      <div className="mb-1 flex items-center gap-2">
        <input className="h-6 flex-1 rounded border border-hair px-1.5 text-xxs outline-none" placeholder="Filtrer…" value={filter} onChange={(e) => setFilter(e.target.value)} />
        <button className="rounded border border-hair px-1.5 py-0.5 text-xxs hover:bg-muted/10" onClick={csv}>↓ CSV</button>
      </div>
      <div className="max-h-72 overflow-auto rounded-md border border-hair">
        <table className="w-full text-xxs">
          <thead className="sticky top-0 bg-white"><tr>{keys.map((k) => (
            <th key={k} className="cursor-pointer select-none border-b border-hair px-1.5 py-1 text-left font-medium hover:bg-muted/10" onClick={() => setSort((s) => s?.col === k ? { col: k, desc: !s.desc } : { col: k, desc: false })}>
              {k}{sort?.col === k ? (sort.desc ? " ↓" : " ↑") : ""}
            </th>
          ))}</tr></thead>
          <tbody>{filtered.map((r, i) => <tr key={i}>{keys.map((k) => <td key={k} className="border-b border-hair px-1.5 py-0.5">{FMT(r[k])}</td>)}</tr>)}</tbody>
        </table>
      </div>
      {filter && <p className="mt-0.5 text-xxs text-muted">{filtered.length} / {rows.length} ligne{rows.length > 1 ? "s" : ""}</p>}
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

// --- Planning Gantt ---
const parseDate = (v: unknown) => { const d = new Date(String(v ?? "")); return Number.isFinite(d.getTime()) ? d : null; };
const fmtDate = (d: Date) => d.toISOString().slice(0, 10);

function GanttBlock({ v }: { v: ChartVisual }) {
  const tasks = useMemo(() => v.lignes
    .map((r) => ({ label: String(r[v.x] ?? ""), start: parseDate(r[v.y]), end: v.fin ? parseDate(r[v.fin]) : null }))
    .filter((t): t is { label: string; start: Date; end: Date } => t.start !== null && t.end !== null && t.end >= t.start), [v]);
  if (!tasks.length) return <p className="text-xxs text-muted">Aucune tâche datée.</p>;
  const t0 = Math.min(...tasks.map((t) => t.start.getTime()));
  const t1 = Math.max(...tasks.map((t) => t.end.getTime()));
  const span = t1 - t0 || 86400000;
  return (
    <div>
      <p className="mb-1 text-xs font-semibold">{v.titre}</p>
      <div className="overflow-x-auto rounded-md border border-hair p-2">
        <div style={{ minWidth: 400 }}>
          {tasks.map((t, i) => {
            const left = `${((t.start.getTime() - t0) / span) * 100}%`;
            const width = `${Math.max(((t.end.getTime() - t.start.getTime()) / span) * 100, 0.5)}%`;
            return (
              <div key={i} className="mb-1 flex items-center gap-2">
                <div className="w-32 shrink-0 truncate text-right text-xxs" title={t.label}>{t.label}</div>
                <div className="relative h-5 flex-1 rounded bg-muted/10">
                  <div className="absolute h-full rounded" style={{ left, width, background: i % 2 === 0 ? "#76B900" : "#764BA2" }}
                    title={`${fmtDate(t.start)} → ${fmtDate(t.end)}`} />
                </div>
                <div className="w-20 shrink-0 text-xxs text-muted">{fmtDate(t.start)}</div>
              </div>
            );
          })}
          <div className="ml-36 flex justify-between text-xxs text-muted">
            <span>{fmtDate(new Date(t0))}</span><span>{fmtDate(new Date(t1))}</span>
          </div>
        </div>
      </div>
    </div>
  );
}

// --- Simulateur de scénarios ---
const num = (v: unknown): number => (typeof v === "number" ? v : Number(v));
const applyLevers = (base: number, levers: GanttLever[], vals: Record<string, number>) =>
  levers.reduce((acc, lv) => acc * (1 + (vals[lv.nom] ?? lv.defaut) / 100), base);

function SimulateurBlock({ v }: { v: ChartVisual }) {
  const levers = v.leviers ?? [];
  const initVals = Object.fromEntries(levers.map((lv) => [lv.nom, lv.defaut]));
  const [vals, setVals] = useState<Record<string, number>>(initVals);
  const base = useMemo(() => v.lignes.reduce((s, r) => s + num(r[v.y] ?? 0), 0), [v]);
  const scenario = applyLevers(base, levers, vals);
  const pct = base ? ((scenario - base) / base) * 100 : 0;
  return (
    <div>
      <p className="mb-1.5 text-xs font-semibold">{v.titre} <span className="ml-1 rounded bg-brand-orange/15 px-1 py-0.5 text-xxs text-ink">simulation</span></p>
      {v.formule && <p className="mb-2 text-xxs text-muted italic">{v.formule}</p>}
      <div className="mb-3 grid grid-cols-2 gap-2">
        {levers.map((lv) => (
          <div key={lv.nom} className="rounded-md border border-hair p-2">
            <div className="flex items-center justify-between">
              <span className="text-xxs font-medium" title={lv.description}>{lv.nom}</span>
              <span className="text-xxs font-semibold text-brand-green">{vals[lv.nom] > 0 ? "+" : ""}{vals[lv.nom].toFixed(1)} %</span>
            </div>
            <input type="range" min={lv.min} max={lv.max} step={lv.pas} value={vals[lv.nom]}
              className="mt-1 w-full accent-brand-green"
              onChange={(e) => setVals((s) => ({ ...s, [lv.nom]: Number(e.target.value) }))} />
            <div className="flex justify-between text-xxs text-muted"><span>{lv.min > 0 ? "+" : ""}{lv.min} %</span><span>+{lv.max} %</span></div>
          </div>
        ))}
      </div>
      <div className="flex items-stretch gap-3 rounded-md border border-hair p-2">
        <div className="flex-1 text-center">
          <p className="text-xxs text-muted">Base (calculée)</p>
          <p className="text-sm font-semibold">{base.toLocaleString("fr-FR", { maximumFractionDigits: 0 })}</p>
        </div>
        <div className="w-px bg-hair" />
        <div className="flex-1 text-center">
          <p className="text-xxs text-muted">Scénario</p>
          <p className="text-sm font-semibold" style={{ color: pct > 0 ? "#76B900" : pct < 0 ? "#E9A23B" : undefined }}>
            {scenario.toLocaleString("fr-FR", { maximumFractionDigits: 0 })}
          </p>
          <p className="text-xxs" style={{ color: pct > 0 ? "#76B900" : "#E9A23B" }}>{pct > 0 ? "+" : ""}{pct.toFixed(1)} %</p>
        </div>
      </div>
      <Query id={v.id} sql={v.requete} n={v.lignes.length} tronque={v.tronque} />
    </div>
  );
}

// --- Barre d'outils graphique : changement de type, zoom ---
const CHART_TYPES = ["barres", "barres_horizontales", "courbe", "aire", "camembert"] as const;
type ChartType = typeof CHART_TYPES[number];
const TYPE_LABEL: Record<ChartType, string> = { barres: "Barres", barres_horizontales: "Horiz.", courbe: "Courbe", aire: "Aire", camembert: "Camembert" };

function ChartBlock({ v }: { v: ChartVisual }) {
  const [type, setType] = useState<string>(v.type);
  const [showData, setShowData] = useState(false);
  const patched = useMemo(() => ({ ...v, type }), [v, type]);
  const option = useMemo(() => chartOption(patched), [patched]);
  if (v.type === "tableau") return (
    <div>
      <p className="mb-1 text-xs font-semibold">{v.titre}</p>
      <Rows rows={v.lignes} cols={v.colonnes} />
      <Query id={v.id} sql={v.requete} n={v.lignes.length} tronque={v.tronque} />
    </div>
  );
  if (v.type === "gantt") return <GanttBlock v={v} />;
  if (v.type === "simulateur") return <SimulateurBlock v={v} />;
  return (
    <div>
      <div className="mb-1 flex flex-wrap items-center gap-1">
        {CHART_TYPES.map((t) => (
          <button key={t} onClick={() => setType(t)}
            className={`rounded border px-1.5 py-0.5 text-xxs transition-colors ${type === t ? "border-brand-green bg-brand-green/10 font-semibold text-brand-green" : "border-hair text-muted hover:bg-muted/10"}`}>
            {TYPE_LABEL[t]}
          </button>
        ))}
        <div className="ml-auto">
          <button className="rounded border border-hair px-1.5 py-0.5 text-xxs text-muted hover:bg-muted/10" onClick={() => setShowData((s) => !s)}>
            {showData ? "Graphique" : "Données"}
          </button>
        </div>
      </div>
      {showData ? <Rows rows={v.lignes} cols={v.colonnes} /> : <EChart option={option} height={340} />}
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

// --- Dashboard ---
function KpiGroup({ kpi }: { kpi: DashboardKpi }) {
  return (
    <div className="mb-2">
      {kpi.titre && <p className="mb-1 text-xs font-semibold">{kpi.titre}</p>}
      <div className="flex flex-wrap gap-2">
        {kpi.indicateurs.map((it, i) => (
          <div key={i} className="flex flex-col rounded-md border border-hair px-3 py-2 min-w-[100px]">
            <span className="text-xxs text-muted">{it.libelle}</span>
            <span className="text-sm font-semibold text-foreground">{String(it.valeur ?? "")}</span>
            {it.ecart && <span className="text-xxs" style={{ color: String(it.ecart).startsWith("+") ? "#76B900" : "#E9A23B" }}>{it.ecart}</span>}
          </div>
        ))}
      </div>
    </div>
  );
}

const DASH_FILTERS_MAX = 50;
function DashboardBlock({ v }: { v: DashboardVisual }) {
  const [filter, setFilter] = useState("");
  const q = filter.toLowerCase();
  const matches = (val: unknown) => !q || String(val ?? "").toLowerCase().includes(q);
  const filterRows = (rows: Record<string, unknown>[]) =>
    q ? rows.filter((r) => Object.values(r).some(matches)) : rows;
  const allVals = useMemo(() => {
    if (!filter) return [];
    const vals = new Set<string>();
    v.panneaux.forEach((p) => p.lignes.forEach((r) => Object.values(r).forEach((val) => {
      const s = String(val ?? ""); if (s && s.toLowerCase().includes(q)) vals.add(s);
    })));
    return [...vals].slice(0, DASH_FILTERS_MAX);
  }, [v.panneaux, q, filter]);
  return (
    <div>
      <p className="mb-1.5 text-xs font-semibold">{v.titre}</p>
      {v.description && <p className="mb-2 text-xxs text-muted">{v.description}</p>}
      <div className="mb-3 flex items-center gap-2">
        <input className="h-6 flex-1 max-w-xs rounded border border-hair px-1.5 text-xxs outline-none"
          placeholder="Filtrer tous les panneaux…" value={filter}
          onChange={(e) => setFilter(e.target.value)} />
        {filter && <span className="text-xxs text-muted">{allVals.length} valeur{allVals.length > 1 ? "s" : ""} correspondante{allVals.length > 1 ? "s" : ""}</span>}
      </div>
      {v.kpis.length > 0 && <div className="mb-3">{v.kpis.map((k, i) => <KpiGroup key={i} kpi={k} />)}</div>}
      <div className="grid gap-4" style={{ gridTemplateColumns: `repeat(${Math.min(v.panneaux.length, 2)}, 1fr)` }}>
        {v.panneaux.map((p, i) => {
          const fp = { ...p, lignes: filterRows(p.lignes) };
          return (
            <div key={i} className="rounded-md border border-hair p-2">
              <ChartBlock v={fp} />
            </div>
          );
        })}
      </div>
      {v.erreurs && v.erreurs.length > 0 && (
        <details className="mt-2 text-xxs text-muted">
          <summary className="cursor-pointer">{v.erreurs.length} panneau{v.erreurs.length > 1 ? "x" : ""} non affiché{v.erreurs.length > 1 ? "s" : ""}</summary>
          <ul className="mt-1 list-disc pl-4">{v.erreurs.map((e, i) => <li key={i}>{e}</li>)}</ul>
        </details>
      )}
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
      {v.type === "smartart" ? <SmartArtBlock sa={v as SmartArt} /> : v.type === "carte" ? <MapBlock v={v as MapVisual} />
        : v.type === "dashboard" ? <DashboardBlock v={v as DashboardVisual} />
        : <ChartBlock v={v as ChartVisual} />}
    </div>
  );
}
