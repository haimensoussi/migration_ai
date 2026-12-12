/** Pages RUN : Decision Center, Action Center, Suivi et apprentissage, Business Cockpits, Business Portal. */
import { Check, Play, X } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { DataTable, Note, PageHeader, Section, StatutBadge, Status, useApi } from "@/components/common/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { usePageContext } from "@/lib/store";
import { ActionForms, DecisionExtras, LearningBilans } from "@/pages/RunLot2";

type Row = Record<string, unknown>;
const RUN = { label: "RUN" };
const HOME = { label: "Accueil", to: "/" };

/** A3 : `workspaceId` = vue intégrée au Workspace (filtrage serveur `?workspace=`, sans en-tête de page). */
type Embedded = { workspaceId?: string };
const wsq = (id?: string) => (id ? `?workspace=${encodeURIComponent(id)}` : "");

export function DecisionCenter({ workspaceId }: Embedded = {}) {
  usePageContext(
    workspaceId ? { page: "Workspace · Décisions", workspace: workspaceId } : { page: "Decision Center" },
    ["Quelles décisions M3 attendent ma validation ?", "Résumer les décisions en retard"],
  );
  const { data, error, loading, reload } = useApi(
    () => api.get<{ valideur: boolean; boite: Row[]; historique: Row[] }>(`decisions${wsq(workspaceId)}`),
    [workspaceId],
  );
  const [motifs, setMotifs] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const decide = (id: string, verdict: string) => {
    setErr("");
    api
      .post(`decisions/${encodeURIComponent(id)}`, { verdict, commentaire: motifs[id] ?? "" })
      .then(() => { setMsg(`Décision ${id} : ${verdict}`); reload(); })
      .catch((e: Error) => setErr(e.message));
  };
  return (
    <div>
      {!workspaceId && <PageHeader crumbs={[HOME, RUN, { label: "Decision Center" }]} title="Decision Center" subtitle="Boîte de réception des décisions : validation humaine, second regard, motifs obligatoires (règles du Core)." />}
      <Status loading={loading} error={error} />
      {msg && <Note tone="ok">{msg}</Note>}
      {err && <Note tone="warn">{err}</Note>}
      {data && (
        <>
          {!data.valideur && <Note>Vous voyez vos propres demandes ; la validation est réservée aux valideurs.</Note>}
          <Section title={`À traiter (${data.boite.length})`} accent="purple">
            <DataTable
              rows={data.boite}
              empty="Aucune décision en attente."
              columns={[
                { key: "write_class", label: "Classe" },
                { key: "title", label: "Décision" },
                { key: "requested_by", label: "Demandeur" },
                { key: "status", label: "Statut", render: (r) => <StatutBadge statut={r.status} /> },
                { key: "due_at", label: "Échéance" },
                {
                  key: "_",
                  label: "",
                  render: (r) =>
                    r.je_peux_valider ? (
                      <div className="flex items-center gap-1">
                        <Input className="h-7 w-40" placeholder="Motif (refus / variante)" value={motifs[String(r.decision_id)] ?? ""} onChange={(e) => setMotifs({ ...motifs, [String(r.decision_id)]: e.target.value })} />
                        <Button size="sm" onClick={() => decide(String(r.decision_id), "validee")}><Check /> Valider</Button>
                        <Button size="sm" variant="secondary" onClick={() => decide(String(r.decision_id), "variante")}>Variante</Button>
                        <Button size="sm" variant="danger" onClick={() => decide(String(r.decision_id), "refusee")}><X /> Refuser</Button>
                      </div>
                    ) : null,
                },
              ]}
            />
          </Section>
          <Section title="Historique" accent="ink">
            <DataTable rows={data.historique} columns={[{ key: "decided_at", label: "Date" }, { key: "title", label: "Décision" }, { key: "status", label: "Statut", render: (r) => <StatutBadge statut={r.status} /> }, { key: "decided_by", label: "Par" }]} />
          </Section>
          {!workspaceId && <DecisionExtras rows={data.boite} valideur={data.valideur} onChange={reload} />}
        </>
      )}
    </div>
  );
}

export function ActionCenter({ workspaceId }: Embedded = {}) {
  usePageContext(
    workspaceId ? { page: "Workspace · Actions", workspace: workspaceId } : { page: "Action Center" },
    ["Quelles actions sont en échec ?", "Quelles actions N3 attendent une validation ?"],
  );
  const { data, error, loading, reload } = useApi(
    () => api.get<{ niveaux: Record<string, string>; types: Record<string, string>; actions: Row[]; missions: Row[] }>(`actions${wsq(workspaceId)}`),
    [workspaceId],
  );
  const [err, setErr] = useState("");
  const op = (id: string, o: string) => {
    const motif = o === "cancel" ? window.prompt("Motif de l'annulation") ?? "" : "";
    if (o === "cancel" && !motif) return;
    api.post(`actions/${encodeURIComponent(id)}/${o}`, { motif }).then(reload).catch((e: Error) => setErr(e.message));
  };
  return (
    <div>
      {!workspaceId && <PageHeader crumbs={[HOME, RUN, { label: "Action Center" }]} title="Action Center" subtitle="Niveaux N0 Informer, N1 Recommander, N2 Préparer, N3 Exécuter après validation." />}
      <Status loading={loading} error={error} />
      {err && <Note tone="warn">{err}</Note>}
      {data && (
        <>
          <Section title={`Actions (${data.actions.length})`} accent="green">
            <DataTable
              rows={data.actions}
              empty="Aucune action."
              columns={[
                { key: "level", label: "Niveau", render: (r) => `${r.level} · ${data.niveaux[String(r.level)] ?? ""}` },
                { key: "title", label: "Action" },
                { key: "kind", label: "Type", render: (r) => data.types[String(r.kind)] ?? String(r.kind ?? "") },
                { key: "status", label: "Statut", render: (r) => <StatutBadge statut={r.status} /> },
                {
                  key: "_",
                  label: "",
                  render: (r) => (
                    <div className="flex gap-1">
                      {["recommandee", "preparee"].includes(String(r.status)) && <Button size="sm" variant="outline" onClick={() => op(String(r.action_id), "promote")}>Promouvoir</Button>}
                      {r.status === "validee" && <Button size="sm" onClick={() => op(String(r.action_id), "execute")}><Play /> Exécuter</Button>}
                      {!["executee", "annulee"].includes(String(r.status)) && <Button size="sm" variant="danger" onClick={() => op(String(r.action_id), "cancel")}>Annuler</Button>}
                    </div>
                  ),
                },
              ]}
            />
          </Section>
          <Section title={`Missions (${data.missions.length})`} accent="ink">
            <DataTable rows={data.missions} columns={[{ key: "title", label: "Mission" }, { key: "status", label: "Statut", render: (r) => <StatutBadge statut={r.status} /> }, { key: "created_at", label: "Créée le" }]} />
          </Section>
          {!workspaceId && <ActionForms niveaux={data.niveaux} types={data.types} onChange={reload} />}
        </>
      )}
    </div>
  );
}

export function Learning() {
  usePageContext({ page: "Suivi et apprentissage" }, ["Quels enseignements sont à valider ?"]);
  const [q, setQ] = useState("");
  const { data, error, loading, reload } = useApi(() => api.get<{ valideur: boolean; boite: Row[]; memoire: Row[] }>(`learning?q=${encodeURIComponent(q)}`), [q]);
  const [err, setErr] = useState("");
  const decide = (id: string, verdict: string) => {
    const commentaire = window.prompt("Commentaire") ?? "";
    api.post(`learning/${encodeURIComponent(id)}`, { verdict, commentaire }).then(reload).catch((e: Error) => setErr(e.message));
  };
  return (
    <div>
      <PageHeader crumbs={[HOME, RUN, { label: "Suivi et apprentissage" }]} title="Suivi et apprentissage" subtitle="Enseignements proposés, validés et réutilisés (Learning Center)." />
      <Status loading={loading} error={error} />
      {err && <Note tone="warn">{err}</Note>}
      {data && (
        <>
          <Section title={`À valider (${data.boite.length})`} accent="purple">
            <DataTable
              rows={data.boite}
              empty="Aucun enseignement à valider."
              columns={[
                { key: "title", label: "Enseignement" },
                { key: "kind", label: "Type" },
                { key: "proposed_by", label: "Proposé par" },
                { key: "_", label: "", render: (r) => (data.valideur ? <div className="flex gap-1"><Button size="sm" onClick={() => decide(String(r.lesson_id), "valide")}>Valider</Button><Button size="sm" variant="danger" onClick={() => decide(String(r.lesson_id), "refuse")}>Refuser</Button></div> : null) },
              ]}
            />
          </Section>
          <LearningBilans />
          <Section title="Mémoire de l'entreprise" accent="green" right={<Input className="h-7 w-56" placeholder="Rechercher" value={q} onChange={(e) => setQ(e.target.value)} />}>
            <DataTable rows={data.memoire} columns={[{ key: "title", label: "Enseignement" }, { key: "enseignement", label: "Contenu" }, { key: "status", label: "Statut", render: (r) => <StatutBadge statut={r.status} /> }]} />
          </Section>
        </>
      )}
    </div>
  );
}

type CockpitRow = { workspace_id: string; nom: string; domaine: string; organisation: boolean };

/** Liste des Business Cockpits ; base commune a la page Business Portal (meme composant, autre destination). */
function WorkspaceList({ title, subtitle, target }: { title: string; subtitle: string; target: (id: string) => string }) {
  const nav = useNavigate();
  const { data, error, loading } = useApi(() => api.get<{ cockpits: CockpitRow[] }>("business-cockpits"));
  return (
    <div>
      <PageHeader crumbs={[HOME, RUN, { label: title }]} title={title} subtitle={subtitle} />
      <Status loading={loading} error={error} />
      {data && (
        <Section title={`Workspaces (${data.cockpits.length})`} accent="green">
          <DataTable
            rows={data.cockpits as unknown as Row[]}
            empty="Aucun Workspace actif."
            onRow={(r) => nav(target(String(r.workspace_id)))}
            columns={[
              { key: "nom", label: "Workspace" },
              { key: "domaine", label: "Domaine" },
              { key: "organisation", label: "KPI", render: (r) => (r.organisation ? "Organisation liée : KPI calculés" : "Organisation non liée : aucun KPI") },
            ]}
          />
        </Section>
      )}
    </div>
  );
}

export function BusinessCockpits() {
  usePageContext({ page: "Business Cockpits" }, ["Quels Workspaces ont des KPI en alerte ?"]);
  return <WorkspaceList title="Business Cockpits" subtitle="KPI réels calculés avec vos droits, par Workspace." target={(id) => `/workspaces/${encodeURIComponent(id)}#cockpit`} />;
}

export function BusinessPortal() {
  usePageContext({ page: "Business Portal" }, ["Quels agents métiers puis-je utiliser ?"]);
  return <WorkspaceList title="Business Portal" subtitle="Objectifs, alertes, KPI, agents et organisation de chaque Workspace métier." target={(id) => `/workspaces/${encodeURIComponent(id)}/portal`} />;
}
