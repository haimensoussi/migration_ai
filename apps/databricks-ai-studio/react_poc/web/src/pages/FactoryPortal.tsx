import type { EChartsOption } from "echarts";
import { Bot, CheckCircle2, Layers, LayoutGrid, Plus, Puzzle, Users, Wrench } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { EChart } from "@/components/charts/EChart";
import { ACCENTS, Tile } from "@/components/charts/KpiCard";
import { ActionBar } from "@/components/shell/ActionBar";
import { Breadcrumb } from "@/components/shell/Breadcrumb";
import { Badge, statusDot } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Textarea } from "@/components/ui/input";
import { api, type Enterprise, type Factory } from "@/lib/api";
import { usePageContext, useStore } from "@/lib/store";
import { FactoryCompletion } from "@/pages/CompletionPanels";

const KPI_ICONS = [LayoutGrid, Layers, Puzzle, CheckCircle2];
const RESOURCE_ROUTES: Record<string, string> = { Agents: "/resources/agents", Équipes: "/resources/teams", Outils: "/resources/tools" };
const RESOURCE_ICONS: Record<string, typeof Bot> = { Agents: Bot, Équipes: Users, Outils: Wrench, Workspaces: LayoutGrid };

/** Création via la Workspace Factory : proposition, puis exécution après validation humaine (Gouvernance). */
function CreateWorkspace({ onCreated }: { onCreated: () => void }) {
  const [form, setForm] = useState({ nom: "", domaine: "", objectifs: "", sources: "" });
  const [result, setResult] = useState<{ proposition: string; statut: string; blocages: string[] } | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });
  return (
    <Card accent="green" className="mb-4">
      <CardHeader>
        <CardTitle>Nouveau Workspace</CardTitle>
        <span className="text-xxs text-muted">La création est proposée, puis exécutée après validation humaine.</span>
      </CardHeader>
      <CardContent>
        <form
          className="grid gap-2 md:grid-cols-2"
          onSubmit={(e) => {
            e.preventDefault();
            setBusy(true);
            setError("");
            api
              .createWorkspace(form)
              .then((r) => {
                setResult(r);
                onCreated();
              })
              .catch((err: Error) => setError(err.message))
              .finally(() => setBusy(false));
          }}
        >
          <label className="text-xs">
            Nom du Workspace
            <Input required value={form.nom} onChange={set("nom")} />
          </label>
          <label className="text-xs">
            Domaine
            <Input value={form.domaine} onChange={set("domaine")} />
          </label>
          <label className="text-xs">
            Objectifs (un par ligne)
            <Textarea value={form.objectifs} onChange={set("objectifs")} />
          </label>
          <label className="text-xs">
            Sources (catalogue.schéma.table, une par ligne)
            <Textarea value={form.sources} onChange={set("sources")} />
          </label>
          <div className="flex items-center gap-3 md:col-span-2">
            <Button type="submit" disabled={busy || !form.nom.trim()}>
              <Plus /> Proposer la création
            </Button>
            {error && <span className="border-l-2 border-brand-orange pl-2 text-xs">{error}</span>}
            {result && (
              <span className="text-xs">
                Proposition {result.proposition} : {result.statut}
                {result.blocages.length > 0 ? ` — bloquée : ${result.blocages.join(" ; ")}` : ""} ·{" "}
                <Link to="/governance" className="underline">
                  Valider dans Gouvernance
                </Link>
              </span>
            )}
          </div>
        </form>
      </CardContent>
    </Card>
  );
}

export function EnterpriseSummary({ ent }: { ent: Enterprise }) {
  const option = useMemo<EChartsOption>(() => {
    const rows = ent.workspaces.filter((r) => r["Statut"] !== "archive");
    return {
      grid: { left: 36, right: 12, top: 28, bottom: 28 },
      legend: { top: 0, textStyle: { fontSize: 11 } },
      tooltip: { trigger: "axis" },
      xAxis: { type: "category", data: rows.map((r) => String(r["Workspace"])), axisLabel: { fontSize: 11 } },
      yAxis: { type: "value", minInterval: 1, axisLabel: { fontSize: 11 } },
      series: [
        { name: "Agents", type: "bar", data: rows.map((r) => Number(r["Agents"]) || 0), barMaxWidth: 22 },
        { name: "KPI candidats", type: "bar", data: rows.map((r) => Number(r["KPI candidats"]) || 0), barMaxWidth: 22 },
        { name: "Propositions en attente", type: "bar", data: rows.map((r) => Number(r["Propositions en attente"]) || 0), barMaxWidth: 22 },
      ],
    };
  }, [ent]);
  return (
    <>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {ent.totaux.map((t, i) => (
          <Tile key={t.libelle} label={t.libelle} value={t.valeur} accent={ACCENTS[i % ACCENTS.length]} />
        ))}
      </div>
      {ent.workspaces.length > 0 && (
        <Card className="mt-3">
          <CardContent>
            <EChart option={option} height={220} />
          </CardContent>
        </Card>
      )}
    </>
  );
}

export default function FactoryPortal() {
  usePageContext({ page: "Factory Portal" }, ["Créer un Workspace", "Quels Workspaces ne sont pas conformes ?", "Résumer l'activité récente"]);
  const { reloadShell } = useStore();
  const nav = useNavigate();
  const [data, setData] = useState<Factory | null>(null);
  const [ent, setEnt] = useState<Enterprise | null>(null);
  const [error, setError] = useState("");
  const [params] = useSearchParams();
  const [creating, setCreating] = useState(params.get("creer") === "1");
  useEffect(() => {
    if (params.get("creer") === "1") setCreating(true); // bouton global « Créer un nouveau Workspace »
  }, [params]);

  const load = useCallback(() => {
    api.factory().then(setData).catch((e: Error) => setError(e.message));
    api.enterprise().then(setEnt).catch((e: Error) => setError(e.message));
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  return (
    <div>
      <Breadcrumb items={[{ label: "Accueil", to: "/" }, { label: "TRANSFORM" }, { label: "Factory Portal" }]} />
      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-0 flex-1">
          <h1>Factory Portal</h1>
          <p className="text-xs text-muted">Concevez, déployez et pilotez vos Workspaces, équipes d'agents et jumeaux numériques.</p>
        </div>
        <Button variant="outline" onClick={() => setCreating(!creating)}>
          <Plus /> Nouveau Workspace
        </Button>
      </div>
      <ActionBar />
      {error && <p className="mb-3 border-l-2 border-brand-orange pl-2 text-xs">{error}</p>}
      {creating && (
        <CreateWorkspace
          onCreated={() => {
            load();
            reloadShell();
          }}
        />
      )}

      {data && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {data.kpis.map((k, i) => (
            <Tile key={k.libelle} label={k.libelle} value={k.valeur} icon={KPI_ICONS[i]} accent={ACCENTS[i % ACCENTS.length]} />
          ))}
        </div>
      )}

      <section className="mt-5">
        <div className="mb-2 flex items-baseline gap-2">
          <h2>Enterprise Cockpit</h2>
          <Link to="/cockpit" className="text-xs underline">
            Détail
          </Link>
        </div>
        {ent ? <EnterpriseSummary ent={ent} /> : <p className="text-xs text-muted">Chargement…</p>}
      </section>

      <section className="mt-5">
        <h2 className="mb-2">Workspaces de l'entreprise</h2>
        {data && data.cartes.length === 0 && <p className="text-xs text-muted">Aucun Workspace pour l'instant : proposez-en un avec « Nouveau Workspace ».</p>}
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {data?.cartes.map((c) => (
            <Card
              key={c.workspace_id}
              accent={c.statut === "archive" ? "ink" : "green"}
              className="cursor-pointer hover:border-ink"
              onClick={() => nav(`/workspaces/${encodeURIComponent(c.workspace_id)}`)}
            >
              <CardContent className="pt-2.5">
                <div className="flex items-center gap-2">
                  <LayoutGrid className="size-4" strokeWidth={1.75} />
                  <p className="min-w-0 flex-1 truncate font-semibold">{c.nom}</p>
                  <Badge dot={statusDot(c.statut)}>{c.statut}</Badge>
                </div>
                <p className="mt-1 text-xs">
                  {c.domaine || "Domaine non renseigné"} · révision {c.revision}
                </p>
                <p className="mt-1 text-xxs text-muted">
                  Conformité {c.conformite} · {c.capacites.length} capacité(s) · organisation {c.organisation ? "liée" : "non générée"}
                </p>
              </CardContent>
            </Card>
          ))}
        </div>
      </section>

      {data && (
        <div className="mt-5 grid gap-3 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Ressources partagées</CardTitle>
            </CardHeader>
            <CardContent className="divide-y divide-hair">
              {Object.entries(data.ressources).map(([label, n]) => {
                const Icon = RESOURCE_ICONS[label] ?? Bot;
                const to = RESOURCE_ROUTES[label];
                const row = (
                  <span className="flex items-center gap-2 py-1.5">
                    <Icon className="size-4" strokeWidth={1.75} />
                    <span className="flex-1">{label}</span>
                    <b>{n}</b>
                  </span>
                );
                return to ? (
                  <Link key={label} to={to} className="block hover:underline">
                    {row}
                  </Link>
                ) : (
                  <div key={label}>{row}</div>
                );
              })}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Activités</CardTitle>
            </CardHeader>
            <CardContent>
              {data.activites.length === 0 && <p className="text-xs text-muted">Aucune activité.</p>}
              <ul className="space-y-1">
                {data.activites.map((a, i) => (
                  <li key={i} className="text-xs">
                    <span className="text-muted">{a.date}</span> · <b>{a.workspace}</b> · {a.action}
                    {a.detail ? <span className="text-muted"> — {a.detail}</span> : null}
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        </div>
      )}
      <div className="mt-4"><FactoryCompletion /></div>
    </div>
  );
}
