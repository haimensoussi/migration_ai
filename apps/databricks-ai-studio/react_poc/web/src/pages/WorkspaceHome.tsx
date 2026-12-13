import { Bot, ChevronLeft, ChevronRight, Database, ExternalLink, Gauge, LayoutGrid, Puzzle, RefreshCw, Sparkles, Users } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { WorkspaceFactory } from "@/components/workspace/WorkspaceFactory";
import { ACCENTS, KpiCard, Tile } from "@/components/charts/KpiCard";
import { AgentMesh } from "@/components/mesh/AgentMesh";
import { ActionBar } from "@/components/shell/ActionBar";
import { Breadcrumb } from "@/components/shell/Breadcrumb";
import { Badge, statusDot } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DataTable } from "@/components/common/kit";
import { api, type Cockpit, type Mesh, type WorkspaceHome as Home, type WsDimensions, type WsModule, type WsRow, type WsViews } from "@/lib/api";
import { usePageContext, useStore } from "@/lib/store";
import { MissionsPage } from "@/pages/OpsPages";
import { ActionCenter, DecisionCenter } from "@/pages/RunPages";

const DIM_ICONS: Record<string, typeof Bot> = { Intelligence: Bot, "Données": Database, Performances: Gauge, Collaboration: Users };
const DIM_ACCENT = { Intelligence: "purple", "Données": "green", Performances: "green", Collaboration: "orange" } as const;

// Workspace Integration : exactement 4 onglets ; chaque module renvoie vers l'écran existant qui le porte.
const WS_TABS = ["BUILD", "WORK", "MANAGE", "GROW"] as const;
type WsTab = (typeof WS_TABS)[number];
const ETAT: Record<WsModule["etat"], { label: string; dot: string }> = {
  disponible: { label: "disponible", dot: "actif" },
  partiel: { label: "partiel", dot: "partiel" },
  a_configurer: { label: "à configurer", dot: "brouillon" },
};

// A3 : modules affichés DANS l'onglet (composants existants filtrés côté serveur) ; les autres gardent le contexte.
const IN_TAB: Record<string, string> = {
  WORK03: "Missions", WORK04: "Business Deliverables", WORK05: "Activity Center", WORK07: "Actions",
  MANAGE01: "Business Cockpit", MANAGE04: "Décisions", MANAGE05: "Workforce Performance",
};
// Recette UX : les pages complètes restent ouvrables depuis la carte (contexte Workspace conservé).
const FULL_PAGE: Record<string, string> = { WORK03: "/run/missions", WORK07: "/run/actions", MANAGE04: "/run/decisions" };
const inWorkspace = (route: string, wid: string, tab: WsTab, name: string) =>
  route.startsWith("/workspaces/")
    ? route
    : `${route}${route.includes("?") ? "&" : "?"}workspace=${encodeURIComponent(wid)}&from=${tab}&wsn=${encodeURIComponent(name)}`;

function DimensionPanel({ data, tab, wid, name }: { data: WsDimensions | null; tab: WsTab; wid: string; name: string }) {
  if (!data) return <p className="text-xs text-muted">Chargement des modules…</p>;
  const d = data.dimensions[tab];
  return (
    <section className="mt-2">
      <h2 className="mb-1">
        {tab} · {d.titre}{" "}
        <span className="text-xxs font-normal text-muted">
          {d.prets}/{d.total} modules disponibles · N4 {data.autonomie.n4 ? "préautorisé (liste fermée)" : "fermé"} · N5 désactivé
        </span>
      </h2>
      {data.avertissements.map((a) => (
        <p key={a} className="mb-1 border-l-2 border-brand-orange pl-2 text-xxs">{a}</p>
      ))}
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-3">
        {d.modules.map((m) => {
          const body = (
            <Card accent={m.etat === "disponible" ? "green" : m.etat === "partiel" ? "orange" : "none"} className="h-full">
              <CardContent className="space-y-1 pt-3 text-xs">
                <div className="flex items-center gap-2">
                  <b className="flex-1">{m.id} · {m.titre}</b>
                  <Badge dot={statusDot(ETAT[m.etat].dot)}>{ETAT[m.etat].label}</Badge>
                </div>
                <p>{m.detail}</p>
                <p className="text-xxs text-muted">Réutilise : {m.reutilise}</p>
                {IN_TAB[m.id] && <p className="text-xxs">Affiché dans cet onglet : {IN_TAB[m.id]}</p>}
                {FULL_PAGE[m.id] && (
                  <Link to={inWorkspace(FULL_PAGE[m.id], wid, tab, name)} className="text-xxs underline">Ouvrir la page complète</Link>
                )}
              </CardContent>
            </Card>
          );
          return m.route && !IN_TAB[m.id] ? (
            <Link key={m.id} to={inWorkspace(m.route, wid, tab, name)} className="block hover:opacity-90">{body}</Link>
          ) : (
            <div key={m.id}>{body}</div>
          );
        })}
      </div>
    </section>
  );
}

// WS02 : vues WORK04 (livrables), WORK05 (activité), MANAGE05 (performance) ; colonnes fournies par l'API.
const rowCols = (rows: WsRow[]) => (rows.length ? Object.keys(rows[0]).filter((k) => k !== "ref").map((k) => ({ key: k, label: k })) : []);

function WorkspaceViewsPanel({ workspaceId, tab }: { workspaceId: string; tab: WsTab }) {
  const [views, setViews] = useState<WsViews | null>(null);
  const [viewsError, setViewsError] = useState("");
  const [eventType, setEventType] = useState("");
  const [since, setSince] = useState("");
  useEffect(() => {
    setViewsError("");
    api.workspaceViews(workspaceId, eventType, since).then(setViews).catch((e: Error) => setViewsError(e.message));
  }, [workspaceId, eventType, since]);
  if (tab !== "WORK" && tab !== "MANAGE") return null;
  if (viewsError) return <p className="mt-3 border-l-2 border-brand-orange pl-2 text-xs">Vues indisponibles : {viewsError}</p>;
  if (!views) return <p className="mt-3 text-xs text-muted">Chargement des vues…</p>;
  const warn = views.avertissements.map((a) => <p key={a} className="mb-1 border-l-2 border-brand-orange pl-2 text-xxs">{a}</p>);
  if (tab === "MANAGE") {
    const p = views.performance;
    return (
      <section className="mt-5">
        <h2 className="mb-1">MANAGE05 · Workforce Performance</h2>
        {warn}
        {!p ? <p className="text-xs text-muted">Aucune WorkforceSpec rattachée à ce Workspace.</p> : (
          <>
            <p className="mb-2 text-xxs text-muted">{p.mesure} Fenêtre : {p.fenetre_jours} jours. {p.non_mesure}</p>
            <div className="grid gap-3 xl:grid-cols-2">
              <Card>
                <CardHeader><CardTitle>Performance métier (livrables, validations, preuves)</CardTitle></CardHeader>
                <CardContent><DataTable rows={p.metier ?? p.lignes} columns={rowCols(p.metier ?? p.lignes)} /></CardContent>
              </Card>
              <Card>
                <CardHeader><CardTitle>Performance technique (exécutions, outils, latence)</CardTitle></CardHeader>
                <CardContent><DataTable rows={p.technique ?? []} columns={rowCols(p.technique ?? [])} empty="Aucune exécution mesurée." /></CardContent>
              </Card>
            </div>
          </>
        )}
      </section>
    );
  }
  const l = views.livrables;
  const a = views.activite;
  return (
    <>
      <section className="mt-5">
        <h2 className="mb-1">
          WORK04 · Business Deliverables{" "}
          {l && <span className="text-xxs font-normal text-muted">{l.produits_distincts}/{l.possibles} livrables produits · {l.versions} version(s) · {l.valides} validée(s)</span>}
        </h2>
        {warn}
        {!l ? <p className="text-xs text-muted">Aucune WorkforceSpec rattachée à ce Workspace.</p> : (
          <div className="grid gap-3 xl:grid-cols-2">
            <Card>
              <CardHeader><CardTitle>Livrables réellement produits (registre)</CardTitle></CardHeader>
              <CardContent><DataTable rows={l.produits} columns={rowCols(l.produits)} empty="Aucun livrable produit pour l'instant : seuls les livrables publiés avec une preuve L1 ou plus apparaissent ici." /></CardContent>
            </Card>
            <Card>
              <CardHeader><CardTitle>Catalogue des livrables possibles (WorkforceSpec)</CardTitle></CardHeader>
              <CardContent><DataTable rows={l.catalogue} columns={rowCols(l.catalogue)} /></CardContent>
            </Card>
          </div>
        )}
      </section>
      <section className="mt-5">
        <h2 className="mb-1">WORK05 · Activity Center <span className="text-xxs font-normal text-muted">{a.total} événement(s)</span></h2>
        <div className="mb-2 flex flex-wrap items-center gap-3 text-xs">
          <label className="flex items-center gap-1">Type
            <select value={eventType} onChange={(e) => setEventType(e.target.value)} className="rounded border border-hair px-1 py-0.5">
              <option value="">tous</option>
              {a.types.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          </label>
          <label className="flex items-center gap-1">Depuis
            <input type="date" value={since} onChange={(e) => setSince(e.target.value)} className="rounded border border-hair px-1 py-0.5" />
          </label>
        </div>
        <DataTable rows={a.lignes} columns={rowCols(a.lignes)} empty="Aucune activité pour ces filtres." />
      </section>
    </>
  );
}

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
  const [params, setParams] = useSearchParams();
  const initial = params.get("tab");
  const [tab, setTabState] = useState<WsTab>((WS_TABS as readonly string[]).includes(initial ?? "") ? (initial as WsTab) : "WORK");
  // Recette UX : l'onglet suit ?tab= (liens internes, fil d'Ariane, retour arrière du navigateur).
  useEffect(() => {
    const t = params.get("tab");
    if (t && (WS_TABS as readonly string[]).includes(t)) setTabState(t as WsTab);
  }, [params]);
  const setTab = (t: WsTab) => {
    setTabState(t);
    setParams((p) => { const n = new URLSearchParams(p); n.set("tab", t); return n; });
  };
  const [wsDims, setDims] = useState<WsDimensions | null>(null);

  const node = mesh?.nodes.find((n) => n.id === selected) ?? null;
  usePageContext(
    { page: "Accueil Workspace", workspace: id, workspace_nom: home?.bandeau.nom, ressource: node?.name, onglet: tab },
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
    setDims(null);
    api
      .dimensions(id)
      .then(setDims)
      .catch((e: Error) =>
        setDims({ workspace_id: id, nom: "", domaine: "", plans: [], autonomie: { n4: false, n5: false }, avertissements: [`Dimensions indisponibles : ${e.message}`],
          dimensions: Object.fromEntries(WS_TABS.map((t) => [t, { titre: "", modules: [], prets: 0, total: 0 }])) as unknown as WsDimensions["dimensions"] }),
      );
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
        <Breadcrumb items={[{ label: "Accueil", to: "/" }, { label: "Workspace" }]} />
        <p className="border-l-2 border-brand-orange pl-2 text-xs">{error}</p>
      </div>
    );
  }
  const b = home?.bandeau;
  const dims = home ? Object.entries(home.dimensions) : [];
  return (
    <div>
      <Breadcrumb items={[{ label: "Accueil", to: "/" }, { label: "Mes Workspaces", to: "/" }, { label: b?.nom ?? "Workspace", to: `/workspaces/${encodeURIComponent(id)}` }, { label: tab }]} />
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

      <div className="mt-2 flex gap-1 border-b border-hair" role="tablist">
        {WS_TABS.map((t) => (
          <button key={t} type="button" role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
            className={`rounded-t-md px-4 py-1.5 text-xs tracking-wide ${tab === t ? "border border-b-0 border-hair bg-white font-semibold" : "text-muted"}`}>
            {t}
            {wsDims && <span className="ml-1 text-xxs font-normal text-muted">{wsDims.dimensions[t].prets}/{wsDims.dimensions[t].total}</span>}
          </button>
        ))}
      </div>
      <div className="mt-2"><WorkspaceFactory wid={id} tab={tab} /></div>
      <DimensionPanel data={wsDims} tab={tab} wid={id} name={b?.nom ?? ""} />
      <WorkspaceViewsPanel workspaceId={id} tab={tab} />
      {tab === "WORK" && (
        <section id="ws-missions" className="mt-5">
          <h2 className="mb-1">Mission Center <span className="text-xxs font-normal text-muted">missions des AI Teams de ce Workspace uniquement</span></h2>
          <MissionsPage workspaceId={id} />
        </section>
      )}
      {tab === "MANAGE" && (
        <div className="mt-5 grid gap-3 xl:grid-cols-2">
          <section>
            <h2 className="mb-1">Décisions <span className="text-xxs font-normal text-muted">demandées par les AI Employees de ce Workspace</span></h2>
            <DecisionCenter workspaceId={id} />
          </section>
          <section>
            <h2 className="mb-1">Actions <span className="text-xxs font-normal text-muted">issues des décisions de ce Workspace</span></h2>
            <ActionCenter workspaceId={id} />
          </section>
        </div>
      )}

      {tab === "MANAGE" && (
      <section className="mt-5">
        <div className="mb-2 flex items-center gap-2">
          <h2 className="flex-1">
            KPI de l'organisation liée <span className="text-xxs font-normal text-muted">KPI réels calculés avec vos droits · statut à valider</span>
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
      )}

      {tab === "MANAGE" && (
      <section className="mt-5">
        <h2 className="mb-2">Indicateurs du Workspace</h2>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {dims.map(([name, d]) => (
            <Tile key={name} label={name} value={d.valeur} icon={DIM_ICONS[name]} accent={DIM_ACCENT[name as keyof typeof DIM_ACCENT] ?? "green"} hint={`${d.libelle} · ${d.detail}`} />
          ))}
        </div>
      </section>
      )}

      {tab === "WORK" && (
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
      )}

      {home && (tab === "BUILD" || tab === "WORK") && (
        <div className="mt-5 grid gap-3 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Ressources</CardTitle>
            </CardHeader>
            <CardContent className="divide-y divide-hair">
              {[
                { label: "Sources de données", value: home.sources.length, icon: Database, to: null, title: home.sources.join("\n") },
                { label: "AI Employees", value: home.dimensions["Intelligence"]?.valeur, icon: Bot, to: inWorkspace("/resources/agents", id, tab, b?.nom ?? ""), title: "" },
                { label: "AI Teams", value: home.dimensions["Collaboration"]?.valeur, icon: Users, to: inWorkspace("/resources/teams", id, tab, b?.nom ?? ""), title: "" },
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
