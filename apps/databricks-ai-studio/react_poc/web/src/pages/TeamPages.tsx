/** EIA Factory / Team Builder migre : construction depuis la source (AG01, AG10, AG09, AG08), organigramme d'agents,
 *  equipes concues, et Team Designer (modes IA, manuel, modele) avec test multi-agents. Aucune mise en service tacite. */
import { ArrowDown, ArrowUp, Check, Play, Star, Trash2 } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { DataTable, Note, PageHeader, Section, StatutBadge, Status, useAction, useApi } from "@/components/common/kit";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/input";
import { api } from "@/lib/api";
import { usePageContext } from "@/lib/store";
import { TeamCompletion } from "@/pages/CompletionPanels";
import { MyTeamsPanel, TeamCreatePanel, TeamOrgPanel } from "@/pages/PartialPanels";

type Row = Record<string, unknown>;
const HOME = { label: "Accueil", to: "/" };
const TR = { label: "TRANSFORM" };
const str = (v: unknown) => (v === null || v === undefined ? "" : String(v));
const sel = "h-8 rounded-md border border-hair bg-white px-2 text-xs";

function Tabs({ tabs, value, onChange }: { tabs: string[]; value: string; onChange: (t: string) => void }) {
  return (
    <div className="mb-3 flex flex-wrap gap-1 border-b border-hair">
      {tabs.map((t) => (
        <button key={t} type="button" onClick={() => onChange(t)} className={`-mb-px border-b-2 px-3 py-1.5 text-xs ${value === t ? "border-brand-green font-medium" : "border-transparent text-muted"}`}>{t}</button>
      ))}
    </div>
  );
}

type Gate = { phase: string; reussi: boolean; bloquants: string[]; avertissements: string[] };
function Gates({ gates }: { gates: Gate[] }) {
  return (
    <div className="space-y-1">
      {gates.map((g, i) => (
        <div key={`${g.phase}-${i}`}>
          <Note tone={g.reussi ? "ok" : "warn"}>Contrôle AG08 · {g.phase} : {g.reussi ? "réussi" : "échec"}</Note>
          {g.bloquants.map((b) => <p key={b} className="ml-3 text-xs">Bloquant : {b}</p>)}
          {g.avertissements.map((a) => <p key={a} className="ml-3 text-xs text-muted">Avertissement : {a}</p>)}
        </div>
      ))}
    </div>
  );
}

// --- EIA Factory (views/team_builder.py, construction depuis la source) ------------------------------------------
type Factory = { plans: { plan_id: string; nom: string; decouverte: string; perimetre: string }[]; configurations: (Row & { manquants: string[] })[]; phases: string[]; max_kpis: number; filieres: string[] };
type Kpi = { id: string; label: string; formula: string; table: string; periode: string; historique_mois: number; previsible: boolean; statut: string };
type RunOut = { decouverte: Row; kpi_candidats: Kpi[]; controles: Gate[]; phase_atteinte: string; architecture?: Row & { ajustements?: Row[] }; recette?: Record<string, unknown> };
type OrgAgent = { nom: string; categorie: string; categorie_nom: string; handle: string; deployable: boolean; mission: string; tables: string[]; kpis: unknown[]; outils: string[]; statut_modele: string };
type Org = { agents: Record<string, OrgAgent>; equipes: Row[]; a_venir: Row[]; usine: Row[]; avertissements: string[] };

export function EiaFactory() {
  usePageContext({ page: "EIA Factory" }, ["Quels KPI candidats ressortent de la découverte ?", "Propose un organigramme d'agents"]);
  const f = useApi(() => api.get<Factory>("eia/factory"));
  const [sp] = useSearchParams();   // Recette UX : ?tab=Mes équipes ouvre directement l'onglet demandé
  const [tab, setTab] = useState(sp.get("tab") || "1. Découverte");
  const [plan, setPlan] = useState("");
  const [out, setOut] = useState<RunOut | null>(null);
  const [params, setParams] = useState({ team_id: "", nom: "", description: "", objectifs: "" });
  const [kpis, setKpis] = useState<string[]>([]);
  const [orgForm, setOrgForm] = useState({ domaine: "", filiere: "Transverse", equipe_eia: "" });
  const [org, setOrg] = useState<Org | null>(null);
  const [chosen, setChosen] = useState<string[]>([]);
  const [deployed, setDeployed] = useState<Row | null>(null);
  const act = useAction();
  const okDisc = !!out && out.controles[0]?.reussi;
  const okArch = !!out && out.controles.length > 1 && out.controles[1].reussi;
  const run = (phase: string) =>
    act.run(() => api.post<RunOut>("eia/factory/run", { plan_id: plan, phase, ...params, objectifs: params.objectifs.split("\n").map((x) => x.trim()).filter(Boolean), kpi_ids: phase === "decouverte" ? null : kpis }), (r) => {
      setOut(r);
      if (phase === "decouverte") setKpis(r.kpi_candidats.slice(0, f.data?.max_kpis ?? 5).map((k) => k.id));
      return `Phase atteinte : ${r.phase_atteinte}.`;
    });
  const config = (id: string, statut: string, label: string) => act.run(() => api.post(`eia/factory/configs/${encodeURIComponent(id)}`, { statut }), () => { f.reload(); return label; }, `${label} ?`);
  return (
    <div>
      <PageHeader crumbs={[HOME, TR, { label: "AI Workforce" }]} title="AI Workforce (assemblage des AI Teams)" subtitle="La méta-équipe EIA (AG01 découverte, AG10 architecture, AG09 déploiement, AG08 contrôles) projette une équipe sur vos données. KPI et paramètres restent « à valider » ; rien n'est mis en service sans votre décision." />
      <Status loading={f.loading} error={f.error} />
      {act.feedback}
      <Tabs tabs={["1. Découverte", "2. Architecture", "3. Déploiement", "4. Organigramme", "Équipes conçues", "Team Designer", "Organigramme des équipes", "Créer une équipe", "Mes équipes"]} value={tab} onChange={setTab} />
      {f.data && tab === "1. Découverte" && (
        <Section title="Source : plan du Transformation Center" accent="green">
          {f.data.plans.length === 0 ? <Note>Aucun plan avec découverte : lancez une découverte dans le Transformation Center.</Note> : (
            <div className="flex flex-wrap items-center gap-2">
              <select className={sel} value={plan} onChange={(e) => { setPlan(e.target.value); setOut(null); setOrg(null); }}>
                <option value="">Plan…</option>
                {f.data.plans.map((p) => <option key={p.plan_id} value={p.plan_id}>{p.nom} · {p.decouverte} · {p.perimetre}</option>)}
              </select>
              <Button disabled={!plan || act.busy} onClick={() => run("decouverte")}><Play /> Lancer la découverte (AG01)</Button>
            </div>
          )}
          {out && (
            <div className="mt-3">
              <Gates gates={out.controles.slice(0, 1)} />
              <p className="mb-1 mt-2 text-xs font-medium">KPI candidats (à valider)</p>
              <DataTable rows={out.kpi_candidats as unknown as Row[]} columns={[{ key: "label", label: "KPI" }, { key: "formula", label: "Formule" }, { key: "table", label: "Table" }, { key: "periode", label: "Période" }, { key: "historique_mois", label: "Historique (mois)" }, { key: "statut", label: "Statut", render: (r) => <StatutBadge statut={r.statut} /> }]} empty="Aucun KPI candidat." />
            </div>
          )}
        </Section>
      )}
      {f.data && tab === "2. Architecture" && (
        <Section title="Proposition d'architecture (AG10)" accent="purple">
          {!okDisc ? <Note>Terminez d'abord la découverte (contrôle AG08 réussi).</Note> : (
            <>
              <div className="grid gap-2 md:grid-cols-2">
                <Input placeholder="Identifiant d'équipe (ex. marketing_eia)" value={params.team_id} onChange={(e) => setParams({ ...params, team_id: e.target.value })} />
                <Input placeholder="Nom de l'équipe" value={params.nom} onChange={(e) => setParams({ ...params, nom: e.target.value })} />
                <div className="md:col-span-2"><Input placeholder="Description" value={params.description} onChange={(e) => setParams({ ...params, description: e.target.value })} /></div>
                <div className="md:col-span-2"><Textarea placeholder="Objectifs (un par ligne)" value={params.objectifs} onChange={(e) => setParams({ ...params, objectifs: e.target.value })} /></div>
              </div>
              <p className="mb-1 mt-2 text-xs">KPI retenus ({kpis.length}/{f.data.max_kpis} au plus)</p>
              <div className="grid gap-1 text-xs md:grid-cols-2">
                {out!.kpi_candidats.map((k) => (
                  <label key={k.id} className="flex items-center gap-1.5"><input type="checkbox" checked={kpis.includes(k.id)} disabled={!kpis.includes(k.id) && kpis.length >= f.data!.max_kpis} onChange={(e) => setKpis(e.target.checked ? [...kpis, k.id] : kpis.filter((x) => x !== k.id))} />{k.label}</label>
                ))}
              </div>
              <Button className="mt-2" disabled={act.busy || !params.team_id || !params.nom || kpis.length === 0} onClick={() => run("architecture")}>Proposer l'architecture</Button>
              {out!.controles.length > 1 && <div className="mt-2"><Gates gates={out!.controles.slice(1, 2)} /></div>}
            </>
          )}
        </Section>
      )}
      {f.data && tab === "3. Déploiement" && (
        <Section title="Recette et brouillon d'équipe (AG09)" accent="orange">
          {!okArch ? <Note>Validez d'abord l'architecture (contrôle AG08 réussi).</Note> : (
            <>
              <Button disabled={act.busy} onClick={() => run("deploiement")}><Play /> Lancer la recette (cycle complet en aperçu)</Button>
              {out?.recette && (
                <div className="mt-3 space-y-2">
                  <div className="grid gap-2 md:grid-cols-5">
                    {[["KPI exploitables", "kpi_exploitables"], ["Constats", "constats"], ["Prévisions fiables", "previsions_fiables"], ["Alertes", "alertes"], ["Requêtes KPI", "requetes_kpi"]].map(([l, k]) => (
                      <div key={k} className="rounded-md border border-hair p-2"><p className="text-[11px] text-muted">{l}</p><p className="text-lg font-semibold">{str(out.recette?.[k])}</p></div>
                    ))}
                  </div>
                  {(out.architecture?.ajustements ?? []).map((a, i) => <Note key={i} tone="warn">Ajustement AG09 : prévision retirée pour {((a.previsions_retirees as string[]) ?? []).join(", ")}</Note>)}
                  <Gates gates={out.controles.slice(2)} />
                  <Button variant="secondary" disabled={act.busy} onClick={() => act.run(() => api.post<{ configuration: string }>("eia/factory/draft"), (r) => { f.reload(); return `Brouillon enregistré : ${r.configuration}. Mise en service dans l'onglet Équipes conçues.`; }, "Enregistrer l'équipe en brouillon ?")}><Check /> Enregistrer l'équipe en brouillon</Button>
                </div>
              )}
            </>
          )}
        </Section>
      )}
      {f.data && tab === "4. Organigramme" && (
        <Section title="Organigramme d'agents IA" accent="purple">
          {!okDisc ? <Note>Terminez d'abord la découverte (contrôle AG08 réussi).</Note> : (
            <>
              <Note>HAKIM supervise, un chef Team Manager (AG06) par équipe, des agents IA par catégorie EIA. Aperçu sans écriture ; le déploiement crée agents et équipes en brouillon à votre nom.</Note>
              <div className="flex flex-wrap gap-2">
                <Input className="w-48" placeholder="Domaine de données" value={orgForm.domaine} onChange={(e) => setOrgForm({ ...orgForm, domaine: e.target.value })} />
                <select className={sel} value={orgForm.filiere} onChange={(e) => setOrgForm({ ...orgForm, filiere: e.target.value })}>{f.data.filieres.map((x) => <option key={x}>{x}</option>)}</select>
                <Input className="w-56" placeholder="Équipe EIA de référence (facultatif)" value={orgForm.equipe_eia} onChange={(e) => setOrgForm({ ...orgForm, equipe_eia: e.target.value })} />
                <Button disabled={act.busy || !orgForm.domaine.trim()} onClick={() => act.run(() => api.post<Org>("eia/factory/org", { plan_id: plan, ...orgForm }), (o) => { setOrg(o); setDeployed(null); setChosen(Object.entries(o.agents).filter(([, a]) => a.deployable).map(([k]) => k)); return "Organigramme proposé (aperçu)."; })}>Proposer l'organigramme</Button>
              </div>
              {org && (
                <div className="mt-3 space-y-2 text-xs">
                  {org.equipes.map((e) => <p key={str(e.handle)}><span className="font-medium">{str(e.nom)}</span> (@{str(e.handle)}) · chef @{str(e.chef_handle)} · {str(e.mission)}</p>)}
                  <DataTable rows={Object.entries(org.agents).map(([k, a]) => ({ k, ...a }) as unknown as Row)} columns={[{ key: "_s", label: "", render: (r) => <input type="checkbox" disabled={!r.deployable} checked={chosen.includes(str(r.k))} onChange={(e) => setChosen(e.target.checked ? [...chosen, str(r.k)] : chosen.filter((x) => x !== r.k))} /> }, { key: "nom", label: "Agent" }, { key: "categorie_nom", label: "Catégorie" }, { key: "handle", label: "Appel", render: (r) => `@${str(r.handle)}` }, { key: "statut_modele", label: "Modèle" }, { key: "mission", label: "Mission" }, { key: "outils", label: "Outils", render: (r) => ((r.outils as string[]) ?? []).join(", ") }]} />
                  {org.a_venir.map((a, i) => <p key={i} className="text-muted">À venir : {str(a.nom)} ({str(a.categorie_nom)}) — {str(a.raison)}</p>)}
                  {org.usine.map((u, i) => <p key={i} className="text-muted">EIA Factory : {str(u.categorie_nom)} ({str(u.statut_modele)}) — {str(u.role)}</p>)}
                  {org.avertissements.map((w) => <Note key={w} tone="warn">{w}</Note>)}
                  <Button disabled={act.busy || chosen.length === 0} onClick={() => act.run(() => api.post<Row>("eia/factory/org/deploy", { agents: chosen }), (r) => { setDeployed(r); return `Déploiement : ${str(r.statut)}${r.erreur ? ` — ${str(r.erreur)}` : ""}. ${str(r.suite)}`; }, `Créer ${chosen.length} agent(s) et leurs équipes en brouillon à votre nom ?`)}><Check /> Créer {chosen.length} agent(s) en brouillon</Button>
                  {deployed && <DataTable rows={(deployed.agents as Row[]) ?? []} columns={[{ key: "nom", label: "Agent", render: (r) => str(r.nom ?? r.name) }, { key: "agent_id", label: "Identifiant" }, { key: "statut", label: "Statut" }]} />}
                </div>
              )}
            </>
          )}
        </Section>
      )}
      {f.data && tab === "Équipes conçues" && (
        <Section title={`Équipes conçues (${f.data.configurations.length})`} accent="ink">
          <DataTable rows={f.data.configurations} empty="Aucune équipe conçue." columns={[{ key: "name", label: "Équipe" }, { key: "team_id", label: "Identifiant" }, { key: "version", label: "Version" }, { key: "status", label: "Statut", render: (r) => <StatutBadge statut={r.status} /> }, { key: "created_by", label: "Créée par" }, { key: "manquants", label: "Conditions", render: (r) => (r.manquants as string[]).join(" ; ") || "tous contrôles réussis" }, { key: "_", label: "", render: (r) => (
            <div className="flex gap-1">
              {r.status === "brouillon" && <Button size="sm" disabled={act.busy || (r.manquants as string[]).length > 0} onClick={() => config(str(r.config_id), "en_service", "Mettre en service")}>Mettre en service</Button>}
              {(r.status === "brouillon" || r.status === "en_service") && <Button size="sm" variant="danger" disabled={act.busy} onClick={() => config(str(r.config_id), "retiree", "Retirer l'équipe")}>Retirer</Button>}
            </div>) }]} />
        </Section>
      )}
      {tab === "Team Designer" && <TeamDesigner />}
      {tab === "Team Designer" && <TeamCompletion />}
      {tab === "Organigramme des équipes" && <TeamOrgPanel />}
      {tab === "Créer une équipe" && <TeamCreatePanel onCreated={() => setTab("Mes équipes")} />}
      {tab === "Mes équipes" && <MyTeamsPanel />}
    </div>
  );
}

// --- Team Designer (ui/team_builder_modes : modes IA, manuel, modele ; editeur ; test) -----------------------------
type Catalog = { modes: Record<string, string>; modeles: { id: string; nom: string; description: string; roles: Row[] }[]; filieres: string[]; limites: Record<string, number>; max_membres: number; agents: { agent_id: string; name: string; status: string; coordinateur: boolean }[] };
type Draft = { mode: string; mode_libelle: string; equipe: Row & { members: string[]; lead_agent_id: string | null; primary?: string[]; name?: string }; roles: Record<string, string>; roles_a_creer: string[]; team_id?: string };
type DraftView = { brouillon: Draft; organigramme: { noeuds: Row[] }; erreurs: string[]; ecarts: Row | null };
type Scenario = { question: string; attendus: string[]; membres: string[] };

export function TeamDesigner() {
  const cat = useApi(() => api.get<Catalog>("maker/teams/design"));
  const [mode, setMode] = useState("ia");
  const [form, setForm] = useState({ objectif: "", filiere: "Transverse", nom: "", mission: "", chef: "", modele: "", max_echanges: 6, max_secondes: 120 });
  const [membres, setMembres] = useState<string[]>([]);
  const [view, setView] = useState<DraftView | null>(null);
  const [add, setAdd] = useState("");
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [report, setReport] = useState<Row | null>(null);
  const [ready, setReady] = useState("");
  const act = useAction();
  const agents = cat.data?.agents ?? [];
  const name = (id: string | null | undefined) => agents.find((a) => a.agent_id === id)?.name ?? id ?? "—";
  const loadTest = (tid: string) => api.get<{ scenarios: Scenario[]; publiable: boolean; motif: string }>(`maker/teams/${encodeURIComponent(tid)}/test`).then((t) => { setScenarios(t.scenarios); setReady(t.motif); });
  const propose = () => act.run(() => api.post<DraftView>("maker/teams/design/propose", { mode, ...form, chef: form.chef || null, membres, limites: { max_echanges: form.max_echanges, max_secondes: form.max_secondes } }), (v) => { setView(v); setReport(null); return "Brouillon composé (non enregistré)."; });
  const edit = (operation: string, agent_id: string | null) => act.run(() => api.post<DraftView>("maker/teams/design/edit", { brouillon: view!.brouillon, operation, agent_id }), (v) => { setView(v); return ""; });
  const save = () => act.run(() => api.post<DraftView>("maker/teams/design/save", { brouillon: view!.brouillon }), (v) => { setView(v); if (v.brouillon.team_id) loadTest(v.brouillon.team_id).catch(() => undefined); return "Brouillon enregistré. Testez l'équipe avant de demander sa publication."; });
  const tid = view?.brouillon.team_id;
  const team = view?.brouillon.equipe;
  return (
    <div>
      <Status loading={cat.loading} error={cat.error} />
      {act.feedback}
      {cat.data && (
        <Section title="Mode de construction" accent="purple">
          <div className="mb-2 flex gap-2">{Object.entries(cat.data.modes).map(([k, l]) => <Button key={k} size="sm" variant={mode === k ? "default" : "outline"} onClick={() => setMode(k)}>{l}</Button>)}</div>
          <div className="grid gap-2 md:grid-cols-2">
            <select className={sel} value={form.filiere} onChange={(e) => setForm({ ...form, filiere: e.target.value })}>{cat.data.filieres.map((x) => <option key={x}>{x}</option>)}</select>
            {mode === "ia" && <div className="md:col-span-2"><Textarea placeholder="Objectif métier ou cible EIA validée" value={form.objectif} onChange={(e) => setForm({ ...form, objectif: e.target.value })} /></div>}
            {mode === "modele" && (
              <select className={sel} value={form.modele} onChange={(e) => setForm({ ...form, modele: e.target.value })}>
                <option value="">Team Blueprint…</option>
                {cat.data.modeles.map((m) => <option key={m.id} value={m.id}>{m.nom}</option>)}
              </select>
            )}
            {mode === "modele" && form.modele && <p className="text-xs text-muted md:col-span-2">{cat.data.modeles.find((m) => m.id === form.modele)?.description}</p>}
            {mode === "manuel" && (
              <>
                <Input placeholder="Nom de l'équipe" value={form.nom} onChange={(e) => setForm({ ...form, nom: e.target.value })} />
                <Input placeholder="Mission" value={form.mission} onChange={(e) => setForm({ ...form, mission: e.target.value })} />
                <select className={sel} value={form.chef} onChange={(e) => setForm({ ...form, chef: e.target.value })}>
                  <option value="">AI Manager (coordinateur de l'AI Team)…</option>
                  {agents.filter((a) => a.coordinateur).map((a) => <option key={a.agent_id} value={a.agent_id}>{a.name}</option>)}
                </select>
                <div className="flex gap-2">
                  <Input type="number" min={1} max={12} value={form.max_echanges} onChange={(e) => setForm({ ...form, max_echanges: Number(e.target.value) })} title="Échanges délégués au plus" />
                  <Input type="number" min={30} max={600} value={form.max_secondes} onChange={(e) => setForm({ ...form, max_secondes: Number(e.target.value) })} title="Durée maximale (s)" />
                </div>
                <div className="grid max-h-40 gap-1 overflow-auto rounded-md border border-hair p-2 text-xs md:col-span-2 md:grid-cols-2">
                  {agents.filter((a) => !a.coordinateur).map((a) => (
                    <label key={a.agent_id} className="flex items-center gap-1.5"><input type="checkbox" checked={membres.includes(a.agent_id)} disabled={!membres.includes(a.agent_id) && membres.length >= cat.data!.max_membres} onChange={(e) => setMembres(e.target.checked ? [...membres, a.agent_id] : membres.filter((x) => x !== a.agent_id))} />{a.name}</label>
                  ))}
                </div>
              </>
            )}
          </div>
          <Button className="mt-2" disabled={act.busy || (mode === "ia" && !form.objectif.trim()) || (mode === "modele" && !form.modele)} onClick={propose}>Composer le brouillon</Button>
        </Section>
      )}
      {view && team && (
        <Section title={`Brouillon — ${str(team.name) || "sans nom"}`} accent="green">
          <p className="mb-2 text-xs text-muted">Mode : {view.brouillon.mode_libelle} · chef : {name(team.lead_agent_id)}{tid ? ` · enregistré (${tid})` : ""}</p>
          {view.brouillon.roles_a_creer.map((g) => <Note key={g} tone="warn">{g}</Note>)}
          <div className="space-y-1 text-xs">
            {team.members.map((m, i) => (
              <div key={m} className="flex items-center justify-between gap-2 rounded-md border border-hair p-1.5">
                <span>{i + 1}. {name(m)} {(team.primary ?? []).includes(m) && <span className="text-brand-purple">(principal)</span>} <span className="text-muted">{view.brouillon.roles[m] ?? "membre"}</span></span>
                <span className="flex gap-1">
                  <Button size="icon" variant="ghost" title="Monter" onClick={() => edit("monter", m)}><ArrowUp /></Button>
                  <Button size="icon" variant="ghost" title="Descendre" onClick={() => edit("descendre", m)}><ArrowDown /></Button>
                  <Button size="icon" variant="ghost" title="Principal" onClick={() => edit("principal", m)}><Star /></Button>
                  <Button size="icon" variant="ghost" title="Retirer" onClick={() => edit("retirer", m)}><Trash2 /></Button>
                </span>
              </div>
            ))}
          </div>
          <div className="mt-2 flex flex-wrap gap-2">
            <select className={sel} value={add} onChange={(e) => setAdd(e.target.value)}>
              <option value="">Ajouter un membre…</option>
              {agents.filter((a) => !a.coordinateur && !team.members.includes(a.agent_id) && a.agent_id !== team.lead_agent_id).map((a) => <option key={a.agent_id} value={a.agent_id}>{a.name}</option>)}
            </select>
            <Button size="sm" variant="outline" disabled={!add} onClick={() => { edit("ajouter", add); setAdd(""); }}>Ajouter</Button>
            <select className={sel} value={team.lead_agent_id ?? ""} onChange={(e) => edit("chef", e.target.value || null)}>
              <option value="">Sans chef</option>
              {agents.filter((a) => a.coordinateur).map((a) => <option key={a.agent_id} value={a.agent_id}>Chef : {a.name}</option>)}
            </select>
          </div>
          {view.erreurs.map((e) => <Note key={e} tone="warn">{e}</Note>)}
          {view.ecarts && <Note>Écarts avec la version enregistrée : {JSON.stringify(view.ecarts)}</Note>}
          <div className="mt-2 flex gap-2">
            <Button disabled={act.busy || view.erreurs.length > 0} onClick={save}><Check /> Enregistrer le brouillon</Button>
            {tid && <Button variant="outline" disabled={act.busy} onClick={() => act.run(() => api.post<{ ref: string }>(`maker/teams/${encodeURIComponent(tid)}/blueprint`, { brouillon: view.brouillon }), (r) => `Modèle enregistré : ${r.ref} (à valider avant la Marketplace).`)}>Enregistrer comme Team Blueprint</Button>}
          </div>
        </Section>
      )}
      {tid && (
        <Section title="Test multi-agents avant publication" accent="orange">
          {ready && <Note>{ready}</Note>}
          {scenarios.map((s, i) => (
            <div key={i} className="mb-1 grid gap-1 md:grid-cols-3">
              <Input value={s.question} placeholder="Question" onChange={(e) => setScenarios(scenarios.map((x, j) => (j === i ? { ...x, question: e.target.value } : x)))} />
              <Input value={s.attendus.join(", ")} placeholder="Mots attendus" onChange={(e) => setScenarios(scenarios.map((x, j) => (j === i ? { ...x, attendus: e.target.value.split(",").map((w) => w.trim()).filter(Boolean) } : x)))} />
              <Input value={s.membres.join(", ")} placeholder="Membres attendus (agent_id)" onChange={(e) => setScenarios(scenarios.map((x, j) => (j === i ? { ...x, membres: e.target.value.split(",").map((w) => w.trim()).filter(Boolean) } : x)))} />
            </div>
          ))}
          <div className="flex gap-2">
            <Button size="sm" variant="ghost" onClick={() => setScenarios([...scenarios, { question: "", attendus: [], membres: [] }])}>Ajouter un scénario</Button>
            <Button size="sm" disabled={act.busy || scenarios.every((s) => !s.question.trim())} onClick={() => act.run(() => api.post<Row>(`maker/teams/${encodeURIComponent(tid)}/test`, { scenarios }), (r) => { setReport(r); loadTest(tid).catch(() => undefined); return str(r.synthese); })}><Play /> Lancer le test</Button>
          </div>
          {report && <div className="mt-2"><DataTable rows={((report.scenarios as Row[]) ?? []).map((s) => ({ question: s.question, reussi: s.reussi ? "oui" : "non", ...((s.controles as Row) ?? {}) }))} columns={Object.keys({ question: 1, reussi: 1, ...(((report.scenarios as Row[])?.[0]?.controles as Row) ?? {}) }).map((k) => ({ key: k, label: k }))} /></div>}
        </Section>
      )}
    </div>
  );
}
