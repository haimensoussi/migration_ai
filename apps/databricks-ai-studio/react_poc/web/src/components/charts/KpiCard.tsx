import type { EChartsOption } from "echarts";
import { ArrowDownRight, ArrowUpRight, type LucideIcon } from "lucide-react";
import { useMemo, type ReactNode } from "react";
import { EChart } from "@/components/charts/EChart";
import { Card, type Accent } from "@/components/ui/card";
import type { Kpi, Valeur } from "@/lib/api";
import { fmt } from "@/lib/utils";

export const ACCENTS: Accent[] = ["green", "purple", "orange", "green"];

/** Tuile d'indicateur : valeur reelle, libelle, une seule bordure coloree. */
export function Tile({ label, value, icon: Icon, accent = "green", hint, onClick }: { label: string; value: Valeur | ReactNode; icon?: LucideIcon; accent?: Accent; hint?: string; onClick?: () => void }) {
  return (
    <Card accent={accent} className={onClick ? "cursor-pointer hover:border-ink" : ""} onClick={onClick}>
      <div className="px-3 py-2.5">
        <p className="flex items-center gap-1.5 text-xs">
          {Icon && <Icon className="size-3.5" strokeWidth={1.75} />}
          {label}
        </p>
        <p className="mt-0.5 text-2xl font-semibold leading-tight">{typeof value === "number" || typeof value === "string" ? fmt(value) : value}</p>
        {hint && <p className="truncate text-xxs text-muted">{hint}</p>}
      </div>
    </Card>
  );
}

/** Tendance : seule la fleche est coloree (vert en hausse, orange en baisse), le texte reste noir. */
export function Trend({ pct }: { pct?: number }) {
  if (pct === undefined || pct === null || Number.isNaN(pct)) return null;
  const up = pct >= 0;
  const Arrow = up ? ArrowUpRight : ArrowDownRight;
  return (
    <span className="inline-flex items-center gap-0.5 text-xs">
      <Arrow className={up ? "size-3.5 text-brand-green" : "size-3.5 text-brand-orange"} />
      {pct > 0 ? "+" : ""}
      {pct.toLocaleString("fr-FR", { maximumFractionDigits: 1 })} % vs M-1
    </span>
  );
}

/** KPI du Business Cockpit : valeur du dernier mois, tendance, serie (ECharts), statut « a valider ». */
export function KpiCard({ kpi, accent }: { kpi: Kpi; accent: Accent }) {
  const serie = kpi.serie ?? [];
  const option = useMemo<EChartsOption>(
    () => ({
      grid: { left: 2, right: 2, top: 6, bottom: 2 },
      xAxis: { type: "category", show: false, data: serie.map((p) => p.periode) },
      yAxis: { type: "value", show: false, scale: true },
      tooltip: { trigger: "axis" },
      series: [{ type: "line", data: serie.map((p) => p.valeur), smooth: true, symbol: "none", lineStyle: { width: 1.5, color: "#20251C" } }],
    }),
    [serie],
  );
  return (
    <Card accent={accent}>
      <div className="px-3 py-2.5">
        <p className="truncate text-xs" title={kpi.formule || kpi.libelle}>
          {kpi.libelle}
        </p>
        <p className="mt-0.5 text-2xl font-semibold leading-tight">
          {fmt(kpi.valeur)} <span className="text-xs font-normal">{kpi.unite}</span>
        </p>
        <Trend pct={kpi.variation_mensuelle_pct} />
        {serie.length > 1 && <EChart option={option} height={44} />}
        <p className="truncate text-xxs text-muted">
          {kpi.periode ? `Période ${kpi.periode}` : "Période inconnue"} · {kpi.statut ?? "à valider"}
          {kpi.table ? ` · ${kpi.table}` : ""}
        </p>
        {kpi.erreurs.length > 0 && <p className="mt-1 border-l-2 border-brand-orange pl-2 text-xxs">{kpi.erreurs.join(" ; ")}</p>}
        {(kpi.alertes ?? []).slice(0, 2).map((a, i) => (
          <p key={i} className="mt-1 border-l-2 border-brand-orange pl-2 text-xxs">
            {a.titre} — {a.message}
          </p>
        ))}
      </div>
    </Card>
  );
}
