/** Pages migrees RUN (Missions, Alertes intelligentes) et Gouvernance (Politiques, Providers et connexions).
 *  Decisions humaines uniquement, avec confirmation ; regles et transitions lues dans le Core (actions renvoyees). */
import { Play } from "lucide-react";
import { useState } from "react";
import { autoColumns, DataTable, Json, Note, PageHeader, Section, StatutBadge, Status, useAction, useApi } from "@/components/common/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { usePageContext } from "@/lib/store";
import { fmt } from "@/lib/utils";

type Row = Record<string, unknown>;
type Act = { target: string; label: string; allowed: boolean; reason: string };
const HOME = { label: "Accueil", to: "/" };
const RUN = { label: "RUN" };
const GOV = { label: "Gouvernance" };
const str = (v: unknown) => (v === null || v === undefined ? "" : String(v));
const q = (team: string) => (team ? `?team=${encodeURIComponent(team)}` : "");

function TeamPicker({ teams, value, onChange }: { teams: string[]; value: string; onChange: (t: string) => void }) {
  if (teams.length < 2) return null;
  return (
    <select className="h-8 rounded-md border border-hair bg-white px-2 text-xs" value={value} onChange={(e) => onChange(e.target.value)}>
      {teams.map((t) => <option key={t} value={t}>{t}</option>)}
    </select>
  );
}

function Actions({ actions, onPick, busy }: { actions: Act[]; onPick: (a: Act) => void; busy: boolean }) {
  return (
    <div className="flex flex-wrap gap-1">
      {actions.map((a) => (
        <Button key={a.target} size="sm" variant={a.target.startsWith("annul") || a.target === "refusee" || a.target === "bloque" ? "danger" : "outline"} disabled={busy || !a.allowed} title={a.reason || undefined} onClick={() => onPick(a)}>
          {a.label}
        </Button>
      ))}
    </div>
  );
}

// --- Missions et predictions (views/missions.py) ----------------------------------------------------------------
type Missions = { equipes: string[]; equipe: string; libelles: Record<string, Record<string, string>>; recommandations: Row[]; missions: Row[]; cycles: Row[] };
type MissionDetail = { mission: Row; tasks: (Row & { actions: Act[]; assignments: (Row & { actions: Act[] })[]; depends_on_titles: string[] })[]; actions: Act[]; recommendation: Row; hours: number; done: number };

/** A3 : `workspaceId` = Mission Center intégré au Workspace (équipes du Workspace seulement, contrôlé côté serveur). */
export function MissionsPage({ workspaceId }: { workspaceId?: string } = {}) {
  usePageContext(
    workspaceId ? { page: "Workspace · Missions", workspace: workspaceId, onglet: "WORK" } : { page: "Missions" },
    ["Quelles recommandations sont à traiter ?", "Lancer un aperçu de cycle"],
  );
  const [team, setTeam] = useState("");
  const q = (t: string) => {
    const p = [t ? `team=${encodeURIComponent(t)}` : "", workspaceId ? `workspace=${encodeURIComponent(workspaceId)}` : ""].filter(Boolean);
    return p.length ? `?${p.join("&")}` : "";
  };
  const { data, error, loading, reload } = useApi(() => api.get<Missions>(`eia/missions${q(team)}`), [team]);
  const [open, setOpen] = useState("");
  const detail = useApi(() => (open ? api.get<MissionDetail>(`eia/missions/${encodeURIComponent(open)}${q(team)}`) : Promise.resolve(null)), [open, team]);
  const act = useAction();
  const L = data?.libelles ?? {};
  const refresh = () => { reload(); detail.reload(); };
  const decide = (objet: string, a: Act, extra: Row = {}) =>
    act.run(() => api.post(`eia/missions/${encodeURIComponent(open)}/decision${q(team)}`, { objet, statut: a.target, ...extra }), () => { refresh(); return `${a.label} : enregistré à votre nom.`; }, `${a.label} ? Cette décision est enregistrée à votre nom.`);
  return (
    <div>
      {workspaceId ? (
        data && <div className="mb-2 flex justify-end"><TeamPicker teams={data.equipes} value={data.equipe} onChange={setTeam} /></div>
      ) : (
        <PageHeader crumbs={[HOME, RUN, { label: "Missions" }]} title="Missions et prédictions" subtitle="Les agents EIA proposent ; vous décidez. Chaque décision est distincte et enregistrée à votre nom." actions={data && <TeamPicker teams={data.equipes} value={data.equipe} onChange={setTeam} />} />
      )}
      <Status loading={loading} error={error} />
      {act.feedback}
      {data && (
        <>
          <Section title={`Recommandations (${data.recommandations.length})`} accent="purple">
            {data.recommandations.length === 0 && <p className="text-xs text-muted">Aucune recommandation en attente. Lancez un cycle ci-dessous.</p>}
            <div className="space-y-2">
              {data.recommandations.map((r) => (
                <div key={str(r.reco_id)} className="rounded-md border border-hair p-2 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="font-medium">P{str(r.priority)} · {str(r.title)} · {L.recommendation?.[str(r.status)] ?? str(r.status)}</p>
                      <p className="text-muted">{((r.based_on as unknown[]) ?? []).length} alerte(s) à l'origine · cycle {str(r.run_id)}</p>
                      {r.rationale ? <p className="mt-1">{str(r.rationale)}</p> : null}
                      {((r.risks as string[]) ?? []).length > 0 && <p className="mt-1 text-muted">Risques : {(r.risks as string[]).join(" ; ")}</p>}
                    </div>
                    {r.mission_id ? (
                      <button className="underline" onClick={() => setOpen(str(r.mission_id))}>Mission {str(r.mission_id)}</button>
                    ) : (
                      <Button size="sm" disabled={act.busy} onClick={() => act.run(() => api.post<{ mission_id: string; taches: unknown[] }>(`eia/recommendations/${encodeURIComponent(str(r.reco_id))}/prepare${q(team)}`), (o) => { reload(); setOpen(o.mission_id); return `Mission ${o.mission_id} préparée en brouillon (${o.taches.length} tâches) : à valider.`; }, "Préparer la mission ? Un brouillon avec affectations proposées sera créé.")}>Préparer la mission</Button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </Section>
          <Section title={`Missions (${data.missions.length})`} accent="green">
            <DataTable rows={data.missions} empty="Aucune mission." onRow={(r) => setOpen(str(r.mission_id))} columns={[{ key: "title", label: "Mission" }, { key: "status", label: "Statut", render: (r) => <StatutBadge statut={L.mission?.[str(r.status)] ?? r.status} /> }, { key: "owner", label: "Responsable" }, { key: "due_date", label: "Échéance" }, { key: "created_at", label: "Créée" }]} />
          </Section>
          {open && (
            <Section title={`Mission ${open}`} accent="orange" right={<Button size="sm" variant="ghost" onClick={() => setOpen("")}>Fermer</Button>}>
              <Status loading={detail.loading} error={detail.error} />
              {detail.data && (
                <div className="space-y-2 text-xs">
                  <p className="font-medium">{str(detail.data.mission.title)} · {L.mission?.[str(detail.data.mission.status)] ?? str(detail.data.mission.status)} · {detail.data.done}/{detail.data.tasks.length} tâches faites · {detail.data.hours} h estimées</p>
                  <Actions actions={detail.data.actions} busy={act.busy} onPick={(a) => decide("mission", a)} />
                  {str(detail.data.mission.status) === "terminee" && <Button size="sm" variant="secondary" disabled={act.busy} onClick={() => act.run(() => api.post<Row>(`eia/missions/${encodeURIComponent(open)}/learn${q(team)}`), (b) => str(b.motif) || "Bilan enregistré.")}>Faire le bilan</Button>}
                  {detail.data.tasks.map((t) => (
                    <div key={str(t.task_id)} className="rounded-md border border-hair p-2">
                      <p className="font-medium">{str(t.title)} · {L.task?.[str(t.status)] ?? str(t.status)} {t.due_date ? `· échéance ${str(t.due_date)}` : ""}</p>
                      {t.depends_on_titles.length > 0 && <p className="text-muted">Après : {t.depends_on_titles.join(", ")}</p>}
                      <Actions actions={t.actions} busy={act.busy} onPick={(a) => decide("tache", a, { task_id: t.task_id })} />
                      {t.assignments.map((a) => (
                        <div key={str(a.assignment_id)} className="mt-1 flex items-center justify-between gap-2 border-t border-hair pt-1">
                          <span>{str(a.person_id)} · {L.assignment?.[str(a.status)] ?? str(a.status)}</span>
                          <Actions actions={a.actions} busy={act.busy} onPick={(x) => decide("affectation", x, { assignment_id: a.assignment_id })} />
                        </div>
                      ))}
                    </div>
                  ))}
                </div>
              )}
            </Section>
          )}
          <Section title="Cycles" accent="ink" right={<Button size="sm" disabled={act.busy} onClick={() => act.run(() => api.post<{ run_id: string; statut: string; synthese: string }>(`eia/cycle${q(team)}`), (o) => { reload(); return `Cycle ${o.run_id} : ${o.statut}. ${o.synthese ?? ""}`; }, "Lancer un cycle enregistré ? Les agents produisent des propositions, aucune décision.")}><Play /> Lancer un cycle</Button>}>
            <DataTable rows={data.cycles} columns={autoColumns(data.cycles, 7)} empty="Aucun cycle." />
          </Section>
        </>
      )}
    </div>
  );
}

// --- Alertes intelligentes (views/notifications.py) -------------------------------------------------------------
type Alerts = { equipes: string[]; equipe: string; synthese: Record<string, number>; canal: Row; alertes: (Row & { actions: Act[] })[] };

export function AlertsPage() {
  usePageContext({ page: "Alertes intelligentes" }, ["Résume les anomalies critiques ouvertes"]);
  const [team, setTeam] = useState("");
  const [kind, setKind] = useState<"metier" | "technique">("metier");
  const { data, error, loading, reload } = useApi(() => api.get<Alerts>(`eia/alerts${q(team)}`), [team]);
  const act = useAction();
  const s = data?.synthese ?? {};
  const rows = (data?.alertes ?? []).filter((a) => a.kind === kind);
  return (
    <div>
      <PageHeader crumbs={[HOME, RUN, { label: "Alertes intelligentes" }]} title="Alertes intelligentes" subtitle="Anomalies métier et erreurs techniques, jamais mélangées. Aucun envoi n'est déclenché depuis cette page." actions={data && <TeamPicker teams={data.equipes} value={data.equipe} onChange={setTeam} />} />
      <Status loading={loading} error={error} />
      {act.feedback}
      {data && (
        <>
          <div className="mb-3 grid gap-2 md:grid-cols-4">
            {[["Anomalies métier ouvertes", s.ouvertes_metier], ["dont critiques", s.critiques_metier], ["Erreurs techniques ouvertes", s.ouvertes_techniques], ["Acquittées / résolues", `${fmt(s.acquittees)} / ${fmt(s.resolues)}`]].map(([l, v]) => (
              <div key={String(l)} className="rounded-md border border-hair p-2"><p className="text-[11px] text-muted">{l}</p><p className="text-lg font-semibold">{fmt(v)}</p></div>
            ))}
          </div>
          <Section title="Canal d'envoi" accent="ink">
            <Note tone={data.canal.envoi_actif ? "ok" : "info"}>{data.canal.envoi_actif ? `Envoi actif via ${str(data.canal.canal) || "canal configuré"} à partir de la gravité « ${str(data.canal.gravite_min)} ».` : `Envoi inactif${data.canal.motif ? ` : ${str(data.canal.motif)}` : ""}.`}</Note>
          </Section>
          <div className="mb-2 flex gap-2">
            <Button size="sm" variant={kind === "metier" ? "default" : "outline"} onClick={() => setKind("metier")}>Anomalies métier</Button>
            <Button size="sm" variant={kind === "technique" ? "default" : "outline"} onClick={() => setKind("technique")}>Erreurs techniques</Button>
          </div>
          <Section title={`${kind === "metier" ? "Anomalies métier" : "Erreurs techniques"} (${rows.length})`} accent={kind === "metier" ? "orange" : "purple"}>
            <DataTable rows={rows} empty="Aucune alerte." columns={[{ key: "severity", label: "Gravité" }, { key: "title", label: "Alerte", render: (r) => str(r.title ?? r.message) }, { key: "metric", label: "Indicateur" }, { key: "status", label: "Statut", render: (r) => <StatutBadge statut={r.status} /> }, { key: "created_at", label: "Date" }, { key: "_", label: "", render: (r) => <Actions actions={r.actions} busy={act.busy} onPick={(a) => act.run(() => api.post(`eia/alerts/${encodeURIComponent(str(r.alert_id))}${q(team)}`, { statut: a.target }), () => { reload(); return `${a.label} : enregistré.`; }, `${a.label} ?`)} /> }]} />
          </Section>
        </>
      )}
    </div>
  );
}

// --- Politiques (onglets Politiques et Classes d'ecriture de views/decisions.py) -----------------------------------
export function PoliciesPage() {
  usePageContext({ page: "Politiques" }, ["Quelles actions ont été refusées par les politiques ?"]);
  const { data, error, loading } = useApi(() => api.get<{ classes: Row[]; outils: Row[]; mode: string; journal: Row[]; erreur: string }>("governance/policies"));
  return (
    <div>
      <PageHeader crumbs={[HOME, GOV, { label: "Politiques" }]} title="Politiques" subtitle="Moteur de politiques, journal des décisions et classes d'écriture déclarées par chaque action." />
      <Status loading={loading} error={error} />
      {data && (
        <>
          {data.mode && <Note>Moteur de politiques : mode « {data.mode} » (AI_STUDIO_POLICY_MODE). Les refus et les actions M sont journalisés.</Note>}
          <Section title="Journal des décisions de politique" accent="purple">
            {data.erreur ? <Note tone="warn">{data.erreur}</Note> : <DataTable rows={data.journal} columns={autoColumns(data.journal, 9)} empty="Aucune décision de politique journalisée." />}
          </Section>
          <Section title="Classes d'écriture" accent="green"><DataTable rows={data.classes} columns={autoColumns(data.classes, 8)} /></Section>
          <Section title={`Classe par outil (${data.outils.length})`} accent="ink"><DataTable rows={data.outils} columns={[{ key: "classe", label: "Classe" }, { key: "outil", label: "Outil" }]} /></Section>
        </>
      )}
    </div>
  );
}

// --- Providers et connexions (views/providers.py) --------------------------------------------------------------
type Tech = { libelle: string; auth: string[]; ressources: string[]; doc: string };
type Providers = { admin: boolean; catalogue: Row[]; connexions: Row[]; erreur_connexions: string; supervision: Row[]; erreur_supervision: string; metriques: Row[]; historique: Row[]; technologies: Record<string, Tech> };
const CONN_FIELDS: [string, string][] = [["name", "Nom"], ["workspace_id", "Workspace associé"], ["endpoint", "URL / endpoint"], ["port", "Port"], ["protocol", "Protocole"], ["api_version", "Version de l'API"], ["auth_method", "Authentification"], ["secret_ref", "Référence du secret (env:NOM ou secret:scope/clé)"], ["tenant_id", "Tenant ID"], ["client_id", "Client ID"], ["resources", "Ressources (JSON)"], ["params", "Paramètres (JSON)"], ["timeout_s", "Timeout (s)"], ["retries", "Reprises"]];

export function ProvidersPage() {
  usePageContext({ page: "Providers" }, ["Quels Providers sont actifs ?"]);
  const { data, error, loading, reload } = useApi(() => api.get<Providers>("governance/providers"));
  const [tab, setTab] = useState("Inventaire");
  const [selected, setSelected] = useState("");
  const [tech, setTech] = useState("");
  const [fields, setFields] = useState<Record<string, string>>({});
  const [test, setTest] = useState<unknown>(null);
  const act = useAction();
  const op = (o: string, label: string) =>
    act.run(() => api.post<{ test?: unknown; statut?: string }>(`governance/providers/${encodeURIComponent(selected)}/${o}`), (r) => { if (r.test) setTest(r.test); reload(); return `${label} : ${r.statut ?? "effectué"}.`; }, o === "test" ? undefined : `${label} la connexion ${selected} ?`);
  const configure = () => {
    const champs: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(fields)) if (v !== "") champs[k] = ["port", "retries"].includes(k) ? Number(v) : k === "timeout_s" ? Number(v) : v;
    act.run(() => api.post<{ connexion: string; statut: string }>(`governance/providers${selected ? `?connection_id=${encodeURIComponent(selected)}` : ""}`, { technologie: tech, champs }), (r) => { setSelected(r.connexion); reload(); return `Connexion ${r.connexion} enregistrée (statut : ${r.statut}).`; });
  };
  return (
    <div>
      <PageHeader crumbs={[HOME, GOV, { label: "Providers et connexions" }]} title="Providers et connexions" subtitle="Python First — Databricks Default — OpenAI Enabled — Azure & NVIDIA Ready" />
      <Status loading={loading} error={error} />
      {act.feedback}
      <div className="mb-3 flex gap-1 border-b border-hair">
        {["Inventaire", "Connexions", "Santé", "Métriques"].map((t) => (
          <button key={t} type="button" onClick={() => setTab(t)} className={`-mb-px border-b-2 px-3 py-1.5 text-xs ${tab === t ? "border-brand-green font-medium" : "border-transparent text-muted"}`}>{t}</button>
        ))}
      </div>
      {data && tab === "Inventaire" && (
        <Section title="Inventaire" accent="green">
          <DataTable rows={data.catalogue} columns={autoColumns(data.catalogue, 8)} />
          <p className="mt-1 text-[11px] text-muted">validé : activable par un profil · disponible : implémenté, en attente de recette · test : hors ligne uniquement · prévu : non développé</p>
        </Section>
      )}
      {data && tab === "Connexions" && (
        <>
          <Note>Configurer → Tester → Valider → Activer → Superviser. Aucune valeur secrète : références env:NOM ou secret:scope/clé uniquement.{!data.admin && " Lecture seule : réservé aux administrateurs des outils."}</Note>
          <Section title="Connexions" accent="purple">
            {data.erreur_connexions ? <Note tone="warn">{data.erreur_connexions}</Note> : <DataTable rows={data.connexions} onRow={(r) => { setSelected(str(r.connection_id)); setTest(null); }} columns={autoColumns(data.connexions, 8)} empty="Aucune connexion." />}
          </Section>
          {data.admin && (
            <Section title={selected ? `Connexion ${selected}` : "Nouvelle connexion"} accent="green" right={selected ? <Button size="sm" variant="ghost" onClick={() => { setSelected(""); setFields({}); setTest(null); }}>Nouvelle</Button> : undefined}>
              {!selected && (
                <select className="mb-2 h-8 rounded-md border border-hair bg-white px-2 text-xs" value={tech} onChange={(e) => setTech(e.target.value)}>
                  <option value="">Technologie…</option>
                  {Object.entries(data.technologies).map(([k, t]) => <option key={k} value={k}>{t.libelle}</option>)}
                </select>
              )}
              <div className="grid gap-2 md:grid-cols-2">
                {CONN_FIELDS.map(([k, l]) => (
                  <label key={k} className="block text-xs"><span className="mb-0.5 block text-muted">{l}</span><Input value={fields[k] ?? ""} onChange={(e) => setFields({ ...fields, [k]: e.target.value })} placeholder={selected ? "inchangé si vide" : ""} /></label>
                ))}
              </div>
              <div className="mt-2 flex flex-wrap gap-2">
                <Button disabled={act.busy || (!selected && !tech)} onClick={configure}>1. Configurer</Button>
                {selected && <Button variant="outline" disabled={act.busy} onClick={() => op("test", "Test")}>2. Tester</Button>}
                {selected && <Button variant="outline" disabled={act.busy} onClick={() => op("validate", "Valider")}>3. Valider</Button>}
                {selected && <Button variant="secondary" disabled={act.busy} onClick={() => op("activate", "Activer")}>4. Activer</Button>}
                {selected && <Button variant="danger" disabled={act.busy} onClick={() => op("deactivate", "Désactiver")}>Désactiver</Button>}
              </div>
              {test !== null && <div className="mt-2"><Json value={test} /></div>}
            </Section>
          )}
        </>
      )}
      {data && tab === "Santé" && (
        <Section title="Santé des Providers de ma session" accent="green">
          {data.erreur_supervision ? <Note tone="warn">Contrôle impossible : {data.erreur_supervision}</Note> : <DataTable rows={data.supervision} columns={autoColumns(data.supervision, 8)} />}
          {data.historique.length > 0 && <div className="mt-2"><p className="mb-1 text-xs text-muted">Journal de supervision ({data.historique.length} contrôles)</p><DataTable rows={data.historique} columns={autoColumns(data.historique, 8)} /></div>}
        </Section>
      )}
      {data && tab === "Métriques" && (
        <Section title="Métriques d'appel" accent="ink">
          <DataTable rows={data.metriques} columns={autoColumns(data.metriques, 8)} empty="Aucun appel mesuré depuis le démarrage de l'App." />
        </Section>
      )}
    </div>
  );
}
