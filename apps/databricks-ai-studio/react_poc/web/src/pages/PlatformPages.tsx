/** Pages TRANSFORM, GROW, Marketplace, Ressources partagées et Gouvernance (services réels du Core). */
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { autoColumns, DataTable, EtatBadge, Note, PageHeader, Planned, Section, StatutBadge, Status, useApi } from "@/components/common/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, type Block, type Etat, type Libelle, type Navigation } from "@/lib/api";
import { usePageContext } from "@/lib/store";
import { FindSkills } from "@/pages/TransformationPlan";
import { fmt } from "@/lib/utils";

type Row = Record<string, unknown>;
const HOME = { label: "Accueil", to: "/" };

// --- TRANSFORM ------------------------------------------------------------------------------------------------
export function TransformationPlans() {
  usePageContext({ page: "Transformation Center" }, ["Où en sont mes plans de transformation ?", "Identifier des opportunités IA"]);
  const { data, error, loading } = useApi(() => api.get<{ plans: Row[] }>("transformation/plans"));
  const nav = useNavigate();
  const [name, setName] = useState("");
  const [err, setErr] = useState("");
  const create = () =>
    api
      .post<{ plan_id: string }>("tc/plans", { name })
      .then((p) => nav(`/transform/plans/${encodeURIComponent(p.plan_id)}`))
      .catch((e: Error) => setErr(e.message));
  return (
    <div>
      <PageHeader crumbs={[HOME, { label: "TRANSFORM" }, { label: "Transformation Center" }]} title="Transformation Center" subtitle="Plans de transformation : découverte du SI, opportunités IA, portes de validation." />
      <Status loading={loading} error={error} />
      {data && (
        <Section title={`Plans (${data.plans.length})`} accent="green">
          <DataTable rows={data.plans} onRow={(r) => nav(`/transform/plans/${encodeURIComponent(String(r.plan_id))}`)} empty="Aucun plan. Créez-en un, ou demandez à HAKIM : « Guide-moi pour transformer mon activité avec l'IA »." columns={[{ key: "name", label: "Plan" }, { key: "owner", label: "Propriétaire" }, { key: "status", label: "Statut", render: (r) => <StatutBadge statut={r.status} /> }, { key: "updated_at", label: "Mis à jour" }]} />
        </Section>
      )}
      <Section title="Nouveau plan" accent="purple">
        {err && <Note tone="warn">{err}</Note>}
        <div className="flex items-center gap-2">
          <Input className="h-8 w-96" maxLength={120} placeholder="Transformation IA - Gares et Connexions" value={name} onChange={(e) => setName(e.target.value)} />
          <Button size="sm" disabled={!name.trim()} onClick={create}>Créer</Button>
        </div>
      </Section>
    </div>
  );
}

export function AgentMeshIndex() {
  usePageContext({ page: "Agent Mesh" }, ["Quelles équipes d'agents sont joignables ?"]);
  const nav = useNavigate();
  const { data, error, loading } = useApi(() => api.get<{ cockpits: Row[] }>("business-cockpits"));
  return (
    <div>
      <PageHeader crumbs={[HOME, { label: "TRANSFORM" }, { label: "Agent Mesh" }]} title="Agent Mesh" subtitle="Choisissez un Workspace : son mesh est généré depuis l'organisation liée." />
      <Status loading={loading} error={error} />
      {data && <Section title="Workspaces" accent="purple"><DataTable rows={data.cockpits} onRow={(r) => nav(`/workspaces/${encodeURIComponent(String(r.workspace_id))}`)} columns={[{ key: "nom", label: "Workspace" }, { key: "organisation", label: "Mesh", render: (r) => (r.organisation ? "Organisation liée" : "Organisation non générée") }]} /></Section>}
    </div>
  );
}

export function MakerStudio() {
  usePageContext({ page: "Maker Studio" }, ["Aide-moi à créer un agent", "Quels outils sont disponibles ?"]);
  const { data, error, loading } = useApi(() => api.get<{ builders: { nom: string; route: string; catalogue: string | null; edition: Etat; detail: string }[] }>("maker"));
  return (
    <div>
      <PageHeader crumbs={[HOME, { label: "TRANSFORM" }, { label: "Maker Studio" }]} title="Maker Studio" subtitle="Concevoir, tester, valider et publier agents, équipes, outils et flux." />
      <Status loading={loading} error={error} />
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {data?.builders.map((b) => (
          <Section key={b.nom} title={b.nom} accent="purple" right={<EtatBadge etat={b.edition} />}>
            <p className="text-xs">{b.detail}</p>
            <div className="mt-1 flex gap-3 text-xs">
              <Link className="underline" to={b.route}>Ouvrir</Link>
              {b.catalogue && b.catalogue !== b.route && <Link className="underline" to={b.catalogue}>Catalogue</Link>}
            </div>
          </Section>
        ))}
      </div>
      <Note tone="ai">HAKIM peut aussi concevoir un agent ou un outil depuis le panneau de droite (moteur existant, validation humaine).</Note>
    </div>
  );
}

export function BusinessSkills() {
  usePageContext({ page: "Business Skills" }, ["Quelle skill répond à mon besoin ?"]);
  const { data, error, loading } = useApi(() => api.get<{ skills: Row[] }>("skills"));
  return (
    <div>
      <PageHeader crumbs={[HOME, { label: "TRANSFORM" }, { label: "Business Skills" }]} title="Business Skills" subtitle="Catalogue des compétences métier ; statut de validation affiché tel quel." />
      <Status loading={loading} error={error} />
      {data && <Section title={`Skills (${data.skills.length})`} accent="green"><DataTable rows={data.skills} columns={autoColumns(data.skills, 9)} /></Section>}
      <FindSkills showList={false} />
      <Note>Find Skills propose de réutiliser, adapter ou créer ; la décision passe par la porte VR04 du Transformation Center.</Note>
    </div>
  );
}

// --- GROW -----------------------------------------------------------------------------------------------------
type Grow = { etat: Etat; capacite: { nom: string; description?: string; version_cible?: string }; detail: string; equipe: { nom: string; mission: string; etat: string; superviseur: string }[]; boucle: string[]; validation_humaine: boolean; portefeuille: Block<Row[]>; performance: Block<Libelle[]> };

export function GrowCenter() {
  usePageContext({ page: "Strategy & Growth Center" }, ["Quels plans constituent le portefeuille actuel ?"]);
  const { data, error, loading } = useApi(() => api.get<Grow>("grow"));
  return (
    <div>
      <PageHeader crumbs={[HOME, { label: "GROW" }, { label: "Strategy & Growth Center" }]} title="Strategy & Growth Center" subtitle="Entité transverse de stratégie, de performance et de croissance, supervisée par HAKIM." />
      <Status loading={loading} error={error} />
      {data && (
        <>
          {data.etat === "a_venir" && <Planned title={data.capacite.nom} detail={`${data.detail}. L'équipe et la boucle ci-dessous décrivent la cible ; aucun de ces agents n'est encore opérationnel.`} />}
          <div className="grid gap-3 lg:grid-cols-2">
            <Section title="Équipe IA stratégique (cible)" accent="purple">
              <DataTable rows={data.equipe as unknown as Row[]} columns={[{ key: "nom", label: "Agent" }, { key: "mission", label: "Mission" }, { key: "etat", label: "État", render: (r) => <EtatBadge etat={(r.etat as Etat) || "operationnel"} /> }]} />
            </Section>
            <Section title="Boucle continue" accent="ink">
              <ol className="list-decimal space-y-0.5 pl-4 text-xs">{data.boucle.map((s) => <li key={s}>{s}</li>)}</ol>
              {data.validation_humaine && <Note tone="ok">Toute décision engageante passe par le Decision Center (validation humaine).</Note>}
            </Section>
            <Section title="Portefeuille de projets (plans réels)" accent="green">
              {data.portefeuille.erreur ? <Note tone="warn">{data.portefeuille.erreur}</Note> : <DataTable rows={data.portefeuille.valeur ?? []} columns={[{ key: "nom", label: "Plan" }, { key: "statut", label: "Statut", render: (r) => <StatutBadge statut={r.statut} /> }]} />}
            </Section>
            <Section title="Performance (Enterprise Cockpit)" accent="green">
              {data.performance.erreur ? <Note tone="warn">{data.performance.erreur}</Note> : <ul className="text-xs">{(data.performance.valeur ?? []).map((k) => <li key={k.libelle}>{k.libelle} : <b>{fmt(k.valeur)}</b></li>)}</ul>}
            </Section>
          </div>
        </>
      )}
    </div>
  );
}

// --- Marketplace et ressources partagées ----------------------------------------------------------------------
export function Marketplace() {
  usePageContext({ page: "Marketplace" }, ["Quel blueprint d'équipe réutiliser ?"]);
  const [q, setQ] = useState("");
  const [kind, setKind] = useState("");
  const { data, error, loading } = useApi(() => api.get<{ elements: Row[]; types: string[] }>(`marketplace?q=${encodeURIComponent(q)}&kind=${encodeURIComponent(kind)}`), [q, kind]);
  return (
    <div>
      <PageHeader crumbs={[HOME, { label: "Marketplace" }]} title="Marketplace" subtitle="Agents, outils, Business Skills et Team Blueprints réutilisables." actions={<div className="flex gap-2"><Input className="w-56" placeholder="Rechercher" value={q} onChange={(e) => setQ(e.target.value)} /><select className="h-8 rounded-md border border-hair bg-white px-2 text-[13px]" value={kind} onChange={(e) => setKind(e.target.value)}><option value="">Tous les types</option>{data?.types.map((t) => <option key={t} value={t}>{t}</option>)}</select></div>} />
      <Status loading={loading} error={error} />
      {data && <Section title={`Éléments (${data.elements.length})`} accent="green"><DataTable rows={data.elements} columns={[{ key: "kind", label: "Type" }, { key: "nom", label: "Nom" }, { key: "description", label: "Description" }, { key: "statut", label: "Statut", render: (r) => <StatutBadge statut={r.statut} /> }, { key: "validation", label: "Validation" }]} /></Section>}
    </div>
  );
}

export function SectorPacks() {
  usePageContext({ page: "Sector Packs" });
  const { data, error, loading } = useApi(() => api.get<{ contrat: string; packs: Row[] }>("sector-packs"));
  return (
    <div>
      <PageHeader crumbs={[HOME, { label: "Marketplace" }, { label: "Sector Packs" }]} title="Sector Packs" subtitle={data ? `Contrat Sector Pack v${data.contrat}` : ""} />
      <Status loading={loading} error={error} />
      {data && <Section title={`Packs enregistrés (${data.packs.length})`} accent="purple"><DataTable rows={data.packs} empty="Aucun pack enregistré." columns={[{ key: "nom", label: "Pack" }, { key: "secteur", label: "Secteur" }, { key: "version", label: "Version" }, { key: "statut", label: "Statut", render: (r) => <StatutBadge statut={r.statut} /> }, { key: "responsable", label: "Responsable" }]} /></Section>}
    </div>
  );
}

export function Knowledge() {
  usePageContext({ page: "Knowledge Center" }, ["Quelles collections documentaires puis-je consulter ?"]);
  const { data, error, loading } = useApi(() => api.get<{ collections: Row[] }>("knowledge"));
  return (
    <div>
      <PageHeader crumbs={[HOME, { label: "Ressources partagées" }, { label: "Knowledge Center" }]} title="Knowledge Center" subtitle="Collections documentaires visibles selon vos droits." />
      <Status loading={loading} error={error} />
      {data && (
        <>
          <Section title={`Collections (${data.collections.length})`} accent="green"><DataTable rows={data.collections} columns={autoColumns(data.collections, 6)} /></Section>
          <Planned title="Dépôt, indexation et recherche citée" detail="Création de collections, dépôt et indexation de documents, recherche citée, analyse, évaluation et Knowledge Agent : lot 4 de V1.1." />
        </>
      )}
    </div>
  );
}

// --- Gouvernance ----------------------------------------------------------------------------------------------
export function Capabilities() {
  usePageContext({ page: "Capacités" });
  const { data, error, loading } = useApi(() => api.get<{ capacites: Row[] }>("capabilities"));
  return (
    <div>
      <PageHeader crumbs={[HOME, { label: "Gouvernance" }, { label: "Capacités" }]} title="Capacités de la plateforme" subtitle="Registre du Core : capacités publiées et réservées (non développées)." />
      <Status loading={loading} error={error} />
      {data && <Section title={`Capacités (${data.capacites.length})`} accent="ink"><DataTable rows={data.capacites} columns={[{ key: "id", label: "Id" }, { key: "nom", label: "Nom" }, { key: "version", label: "Version" }, { key: "reservee", label: "État", render: (r) => <EtatBadge etat={r.reservee ? "a_venir" : "operationnel"} /> }, { key: "cible", label: "Cible" }, { key: "description", label: "Description" }]} /></Section>}
    </div>
  );
}

export function Monitoring() {
  usePageContext({ page: "Monitoring" }, ["Quels outils échouent le plus ?"]);
  const { data, error, loading } = useApi(() => api.get<{ outils: Block<Row[]>; latences: Block<Row[]>; recents: Block<Row[]>; couts: string }>("monitoring"));
  const table = (b: Block<Row[]>) => (b.erreur ? <Note tone="warn">{b.erreur}</Note> : <DataTable rows={b.valeur ?? []} columns={autoColumns(b.valeur ?? [])} />);
  return (
    <div>
      <PageHeader crumbs={[HOME, { label: "Gouvernance" }, { label: "Monitoring" }]} title="Monitoring" subtitle="Appels d'outils, temps de réponse et erreurs (journaux de la plateforme)." />
      <Status loading={loading} error={error} />
      {data && (
        <>
          <Section title="Appels par outil" accent="green">{table(data.outils)}</Section>
          <Section title="Temps de réponse des agents" accent="purple">{table(data.latences)}</Section>
          <Section title="Derniers appels et erreurs" accent="orange">{table(data.recents)}</Section>
          <Note>{data.couts}</Note>
        </>
      )}
    </div>
  );
}

/** Page d'état d'une entrée non migrée ou à venir (lue dans la navigation servie par l'API). */
export function EtatPage() {
  const { id = "" } = useParams();
  const { data, error, loading } = useApi(() => api.navigation(), []);
  const e = (data as Navigation | null)?.groupes.flatMap((g) => g.entries).find((x) => x.id === id);
  usePageContext({ page: e?.label ?? "Capacité" });
  return (
    <div>
      <PageHeader crumbs={[HOME, { label: e?.label ?? id }]} title={e?.label ?? id} />
      <Status loading={loading} error={error} />
      {data && !e && <Note tone="warn">Entrée inconnue : {id}</Note>}
      {e && <Planned title={e.label} detail={e.detail} />}
    </div>
  );
}
