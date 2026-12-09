/** Cockpit KPI du domaine (backend/cockpit.py) : dernière valeur, variation, tendance, prévision et alertes.
 *  Lecture seule, avec les droits de l'utilisateur ; seuils et prévisions gardent leur statut (« à valider »). */
import type { EChartsOption } from "echarts";
import { RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { EChart } from "@/components/charts/EChart";
import { ACCENTS, Tile } from "@/components/charts/KpiCard";
import { Note, PageHeader, Section, Status } from "@/components/common/kit";
import { Button } from "@/components/ui/button";
import { api, type DomainCard, type DomainCockpit as Data } from "@/lib/api";
import { usePageContext } from "@/lib/store";
import { fmt } from "@/lib/utils";

/** Même lecture des points de prévision que la page d'origine : period/value (ou forecast), sinon 1re et 2e colonnes. */
function forecastPoints(points: Record<string, unknown>[]): [string, number][] {
  if (!points.length) return [];
  const cols = Object.keys(points[0]);
  const col = cols.includes("period") ? "period" : cols[0];
  const val = cols.includes("value") ? "value" : cols.includes("forecast") ? "forecast" : cols[1];
  return points.map((p) => [String(p[col]), Number(p[val])]);
}

function chart(card: DomainCard): EChartsOption | null {
  const serie = card.serie ?? [];
  if (!serie.length) return null;
  const fc = forecastPoints(card.prevision?.points ?? []);
  const periods = Array.from(new Set([...serie.map((s) => s.periode), ...fc.map(([p]) => p)])).sort();
  const real = new Map(serie.map((s) => [s.periode, s.valeur]));
  const prev = new Map(fc);
  return {
    grid: { left: 44, right: 12, top: 24, bottom: 24 },
    legend: { top: 0, textStyle: { fontSize: 11 } },
    tooltip: { trigger: "axis" },
    xAxis: { type: "category", data: periods, axisLabel: { fontSize: 10 } },
    yAxis: { type: "value", scale: true, axisLabel: { fontSize: 10 } },
    series: [
      { name: card.libelle, type: "line", data: periods.map((p) => real.get(p) ?? null), color: "#76B900", showSymbol: false },
      ...(fc.length ? [{ name: "prévision", type: "line" as const, data: periods.map((p) => prev.get(p) ?? null), color: "#764BA2", lineStyle: { type: "dashed" as const }, showSymbol: false }] : []),
    ],
  };
}

function Card({ card }: { card: DomainCard }) {
  const opt = chart(card);
  const pv = card.prevision;
  return (
    <Section title={`${card.libelle} (${card.unite || "—"})`} accent="green">
      <div className="grid gap-3 md:grid-cols-[2fr_3fr]">
        <div className="text-xs">
          {card.valeur !== undefined && (
            <>
              <p className="text-xxs text-muted">{card.periode}</p>
              <p className="text-lg font-semibold">
                {fmt(card.valeur)}
                {card.variation_mensuelle_pct != null && (
                  <span className="ml-2 text-xs font-normal">{card.variation_mensuelle_pct > 0 ? "+" : ""}{card.variation_mensuelle_pct.toFixed(1)} %</span>
                )}
              </p>
              <p className="text-muted">Tendance : {card.tendance} · source : {card.source || "—"}</p>
            </>
          )}
          {card.erreurs.map((e) => <p key={e} className="mt-1 border-l-2 border-brand-orange pl-2">{e}</p>)}
        </div>
        <div>
          {opt && <EChart option={opt} height={180} />}
          {pv?.indisponible && <p className="text-xxs text-muted">Prévision indisponible : {pv.indisponible}</p>}
          {pv && !pv.indisponible && pv.methode && (
            <p className="text-xxs text-muted">Prévision {pv.methode} · {pv.fiable ? "fiable" : "à interpréter avec prudence"}{pv.note ? ` · ${pv.note}` : ""}</p>
          )}
        </div>
      </div>
      {(card.alertes ?? []).map((a, i) => (
        <p key={i} className={`mt-1 border-l-2 pl-2 text-xs ${a.severite === "info" ? "border-brand-purple" : "border-brand-orange"}`}>
          <b>{a.severite === "critique" ? "Critique" : a.severite === "attention" ? "Attention" : "Information"}</b> · {a.titre} — {a.message}
        </p>
      ))}
    </Section>
  );
}

export function DomainCockpit() {
  usePageContext({ page: "Cockpit de domaine" }, ["Quels KPI de mon domaine sont en alerte ?", "Expliquer la prévision de ce KPI"]);
  const [team, setTeam] = useState("");
  const [horizon, setHorizon] = useState(3);
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const load = useCallback(
    (refresh: boolean) => {
      setLoading(true);
      setError("");
      api.domainCockpit(team, horizon, refresh).then(setData).catch((e: Error) => setError(e.message)).finally(() => setLoading(false));
    },
    [team, horizon],
  );
  useEffect(() => load(false), [load]);
  return (
    <div>
      <PageHeader
        crumbs={[{ label: "Accueil", to: "/" }, { label: "RUN" }, { label: "Cockpit de domaine" }]}
        title="Cockpit de domaine"
        subtitle="KPI de votre domaine : dernière valeur, variations, tendance, prévision et alertes. Lecture seule, avec vos droits."
        actions={
          <Button variant="outline" size="sm" disabled={loading} onClick={() => load(true)} title="Vide le cache des résultats (5 minutes)">
            <RefreshCw className={loading ? "animate-spin" : ""} /> Rafraîchir
          </Button>
        }
      />
      <div className="mb-3 flex flex-wrap items-center gap-4 text-xs">
        {data && data.equipes.length > 1 && (
          <label className="flex items-center gap-2">
            Équipe
            <select className="rounded-md border border-hair px-2 py-1" value={team || data.equipe} onChange={(e) => setTeam(e.target.value)}>
              {data.equipes.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          </label>
        )}
        <label className="flex items-center gap-2">
          Horizon de prévision : <b>{horizon} mois</b>
          <input type="range" min={1} max={6} value={horizon} onChange={(e) => setHorizon(Number(e.target.value))} className="accent-brand-green" />
        </label>
      </div>
      <Status loading={loading && !data} error={error} />
      {data && (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {[["KPI", data.kpis.length], ["Alertes", data.alertes], ["Critiques", data.critiques], ["Seuils", data.statut_seuils]].map(([l, v], i) => (
              <Tile key={String(l)} label={String(l)} value={v as string | number} accent={ACCENTS[i % ACCENTS.length]} />
            ))}
          </div>
          <p className="mt-1 text-xxs text-muted">
            {data.nom} · cache des résultats : {data.cache.reutilises} réutilisé(s), {data.cache.lus} lu(s)
          </p>
          {data.kpis.length === 0 && <Note>Aucun KPI configuré pour cette équipe.</Note>}
          <div className="mt-3">{data.kpis.map((c) => <Card key={c.kpi} card={c} />)}</div>
        </>
      )}
    </div>
  );
}
