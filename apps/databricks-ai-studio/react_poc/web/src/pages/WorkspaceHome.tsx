import { Bot, ChevronLeft, ChevronRight, Database, ExternalLink, Gauge, LayoutGrid, Puzzle, RefreshCw, Sparkles, Users } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ACCENTS, KpiCard, Tile } from "@/components/charts/KpiCard";
import { AgentMesh } from "@/components/mesh/AgentMesh";
import { ActionBar } from "@/components/shell/ActionBar";
import { Breadcrumb } from "@/components/shell/Breadcrumb";
import { Badge, statusDot } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api, type Cockpit, type Mesh, type WorkspaceHome as Home } from "@/lib/api";
import { usePageContext, useStore } from "@/lib/store";

const DIM_ICONS: Record<string, typeof Bot> = { Intelligence: Bot, "Données": Database, Performances: Gauge, Collaboration: Users };
const DIM_ACCENT = { Intelligence: "purple", "Données": "green", Performances: "green", Collaboration: "orange" } as const;

export default function WorkspaceHome() {
  const { id = "" } = useParams();
  const nav = useNavigate();
  const { shell, ask, setHakimOpen } = useStore();
  const [home, setHome] = useState<Home | null>(null);
  const [cockpit, setCockpit] = useState<Cockpit | null>(null);
  const [mesh, setMesh] = useState<Mesh | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [outils, setOutils] = useState(false);       // couches de l'organigramme : managers + agents (+ outils)
  const [error, setError] = useState("");
  const [computing, setComputing] = useState(false);

  const node = mesh?.nodes.find((n) => n.id === selected) ?? null;
  usePageContext(
    { page: "Accueil Workspace", workspace: id, workspace_nom: home?.bandeau.nom, ressource: node?.name },
    ["Résumer ce Workspace", "Quels KPI suivre ?", "Expliquer l'organisation des agents"],
  );

  const loadCockpit = useCallback(
    (refresh: boolean) => {
      setComputing(true);
      api
        .cockpit(id, refresh)
        .then(setCockpit)
        .catch((e: Error) => setCockpit({ workspace: "", kpis: [], info: `KPI indisponibles : ${e.message}` }))
        .finally(() => setComputing(false));
    },
    [id],
  );

  useEffect(() => {
    setHome(null);
    setCockpit(null);
    setMesh(null);
    setSelected(null);
    setError("");
    api.workspace(id).then(setHome).catch((e: Error) => setError(e.message));
    loadCockpit(false);
  }, [id, loadCockpit]);

  useEffect(() => {
    setMesh(null);
    setSelected(null);
    api
      .mesh(id, outils ? "agents,outils" : "agents")
      .then(setMesh)
      .catch((e: Error) => setMesh({ root: null, nodes: [], edges: [], info: e.message }));
  }, [id, outils]);

  const list = (shell?.workspaces ?? []).filter((w) => w.statut !== "archive");
  const idx = list.findIndex((w) => w.workspace_id === id);
  const prev = idx > 0 ? list[idx - 1] : null;
  const next = idx >= 0 && idx < list.length - 1 ? list[idx + 1] : null;
  const go = (wid: string) => nav(`/workspaces/${encodeURIComponent(wid)}`);

  if (error) {
    return (
      <div>
        <Breadcrumb items={[{ label: "Factory Portal", to: "/" }, { label: "Workspace" }]} />
        <p className="border-l-2 border-brand-orange pl-2 text-xs">{error}</p>
      </div>
    );
  }
  const b = home?.bandeau;
  const dims = home ? Object.entries(home.dimensions) : [];
  return (
    <div>
      <Breadcrumb items={[{ label: "Factory Portal", to: "/" }, { label: b?.nom ?? "Workspace" }]} />
      <Card accent="green">
        <CardContent className="flex flex-wrap items-center gap-3 pt-3">
          <span className="flex size-10 items-center justify-center rounded-full border border-hair">
            <LayoutGrid className="size-5" strokeWidth={1.75} />
          </span>
          <div className="min-w-0 flex-1">
            <h1 className="truncate">{b?.nom ?? "Chargement…"}</h1>
            <p className="text-xs">
              {b ? `${b.domaine || "Domaine non renseigné"} · révision ${b.revision}` : ""}
            </p>
            <p className="text-xxs text-muted">
              Dernière activité : {b?.derniere_activite ? `${b.derniere_activite.date} · ${b.derniere_activite.action}` : "aucune"}
            </p>
          </div>
          {b && <Badge dot={statusDot(b.statut)}>{b.statut}</Badge>}
          <div className="flex gap-1">
            <Button variant="outline" size="icon" disabled={!prev} onClick={() => prev && go(prev.workspace_id)} title={prev ? `Précédent : ${prev.nom}` : ""}>
              <ChevronLeft />
            </Button>
            <Button variant="outline" size="icon" disabled={!next} onClick={() => next && go(next.workspace_id)} title={next ? `Suivant : ${next.nom}` : ""}>
              <ChevronRight />
            </Button>
          </div>
        </CardContent>
      </Card>
      <ActionBar />

      <section className="mt-2">
        <div className="mb-2 flex items-center gap-2">
          <h2 className="flex-1">
            Business Cockpit <span className="text-xxs font-normal text-muted">KPI réels calculés avec vos droits · statut à valider</span>
          </h2>
          <Button variant="outline" size="sm" onClick={() => loadCockpit(true)} disabled={computing}>
            <RefreshCw className={computing ? "animate-spin" : ""} /> Recalculer
          </Button>
        </div>
        {!cockpit && <p className="text-xs text-muted">Calcul des KPI…</p>}
        {cockpit && cockpit.kpis.length === 0 && <p className="text-xs">{cockpit.info || "Aucun KPI disponible."}</p>}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {cockpit?.kpis.map((k, i) => <KpiCard key={k.kpi} kpi={k} accent={ACCENTS[i % ACCENTS.length]} />)}
        </div>
        {cockpit && cockpit.kpis.length > 0 && (
          <p className="mt-1 text-xxs text-muted">
            {cockpit.seuils}
            {cockpit.non_calcules ? ` · ${cockpit.non_calcules} autre(s) KPI non calculé(s)` : ""}
            {cockpit.en_erreur ? ` · ${cockpit.en_erreur} en erreur` : ""}
          </p>
        )}
      </section>

      <section className="mt-5">
        <h2 className="mb-2">Les 4 dimensions</h2>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {dims.map(([name, d]) => (
            <Tile key={name} label={name} value={d.valeur} icon={DIM_ICONS[name]} accent={DIM_ACCENT[name as keyof typeof DIM_ACCENT] ?? "green"} hint={`${d.libelle} · ${d.detail}`} />
          ))}
        </div>
      </section>

      <section className="mt-5">
        <h2 className="mb-2">
          Agent Mesh{" "}
          {home?.principal && <span className="text-xxs font-normal text-muted">Manager principal : {home.principal} · organisation conçue par AG10, à valider</span>}
        </h2>
        <div className="mb-2 flex flex-wrap items-center gap-4 text-xs">
          <label className="flex items-center gap-1.5">
            <input type="checkbox" checked={outils} onChange={(e) => setOutils(e.target.checked)} className="accent-brand-green" />
            Afficher les outils des agents
          </label>
          <Link to={`/workspaces/${encodeURIComponent(id)}/portal`} className="underline">
            Business Portal du Workspace : objectifs, alertes, KPI, agents et organisation
          </Link>
        </div>
        {mesh && mesh.nodes.length === 0 && (
          <p className="text-xs">{mesh.info || "Organisation non générée"} L'EIA Architect (AG10) la conçoit à partir des données, depuis la Workspace Factory.</p>
        )}
        {mesh && mesh.nodes.length > 0 && (
          <div className="grid gap-3 xl:grid-cols-[1fr_280px]">
            <AgentMesh mesh={mesh} selected={selected} onSelect={setSelected} />
            <Card accent={node ? "purple" : "none"}>
              <CardHeader>
                <CardTitle>{node ? node.name : "Sélectionnez un nœud"}</CardTitle>
              </CardHeader>
              <CardContent className="space-y-1.5 text-xs">
                {!node && <p className="text-muted">Cliquez sur un manager ou un agent : sa fiche s'affiche ici et elle est transmise à HAKIM comme contexte.</p>}
                {node && (
                  <>
                    <p>
                      <b>{node.role || node.type}</b>
                      {node.team ? ` · équipe ${node.team}` : ""}
                    </p>
                    {node.mission && <p>{node.mission}</p>}
                    {node.skills.length > 0 && <p>Skills : {node.skills.join(", ")}</p>}
                    {node.tools.length > 0 && <p>Outils : {node.tools.join(", ")}</p>}
                    {node.tables.length > 0 && <p className="break-all">Tables : {node.tables.join(", ")}</p>}
                    <p className="text-xxs text-muted">Contexte transmis à HAKIM.</p>
                    <div className="flex flex-wrap gap-2 pt-1">
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => {
                          setHakimOpen(true);
                          void ask(`Explique le rôle de « ${node.name} » dans l'organisation du Workspace ${b?.nom ?? ""}.`);
                        }}
                      >
                        <Sparkles /> Demander à HAKIM
                      </Button>
                      {node.route && (
                        <Button size="sm" variant="outline" asChild>
                          <Link to={node.route}>
                            <ExternalLink /> Ouvrir
                          </Link>
                        </Button>
                      )}
                    </div>
                  </>
                )}
              </CardContent>
            </Card>
          </div>
        )}
      </section>

      {home && (
        <div className="mt-5 grid gap-3 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Ressources</CardTitle>
            </CardHeader>
            <CardContent className="divide-y divide-hair">
              {[
                { label: "Sources de données", value: home.sources.length, icon: Database, to: null, title: home.sources.join("\n") },
                { label: "Agents", value: home.dimensions["Intelligence"]?.valeur, icon: Bot, to: "/resources/agents", title: "" },
                { label: "Équipes", value: home.dimensions["Collaboration"]?.valeur, icon: Users, to: "/resources/teams", title: "" },
                { label: "Capacités activées", value: home.capacites.length, icon: Puzzle, to: null, title: home.capacites.join("\n") },
              ].map((r) => {
                const Icon = r.icon;
                const row = (
                  <span className="flex items-center gap-2 py-1.5" title={r.title}>
                    <Icon className="size-4" strokeWidth={1.75} />
                    <span className="flex-1">{r.label}</span>
                    <b>{r.value ?? "—"}</b>
                  </span>
                );
                return r.to ? (
                  <Link key={r.label} to={r.to} className="block hover:underline">
                    {row}
                  </Link>
                ) : (
                  <div key={r.label}>{row}</div>
                );
              })}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Activités</CardTitle>
            </CardHeader>
            <CardContent>
              {home.travaux.length === 0 && <p className="text-xs text-muted">Aucune activité.</p>}
              <ul className="space-y-1">
                {home.travaux.map((a, i) => (
                  <li key={i} className="text-xs">
                    <span className="text-muted">{a.date}</span> · {a.action}
                    {a.detail ? <span className="text-muted"> — {a.detail}</span> : null}
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
