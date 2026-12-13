/** Fonctionnalites partielles completees : F24 (frise des workflows), F76 (carte du mesh), F95 (historique des flux),
 *  F102 (organigramme des equipes), F103 (creer une equipe), F104 (mes equipes).
 *  Lecture avec les droits de l'utilisateur ; ecritures (creation, statut) soumises aux regles de TeamRepository. */
import { useEffect, useState } from "react";
import { autoColumns, DataTable, Note, Section, Status, useAction, useApi } from "@/components/common/kit";
import { loadMentionAgents, type MentionAgent } from "@/components/common/MentionTextarea";
import { SmartArtBlock } from "@/components/hakim/HakimVisual";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/input";
import { api, type SmartArt } from "@/lib/api";
import { cn } from "@/lib/utils";

type Row = Record<string, unknown>;
const txt = (v: unknown) => (v === null || v === undefined ? "" : typeof v === "object" ? JSON.stringify(v) : String(v));

// ------------------------------------------------ F24 : frise d'etat des workflows --------------------------------
type Stage = { label: string; state: "fait" | "encours" | "echec" | "avenir" };
const STAGES = ["Proposée", "Validation humaine", "Exécution", "Contrôle WF-AG05", "Terminée"];

/** Etapes d'une proposition de la Workspace Factory selon son statut (workflows.Proposal.status). */
export function proposalStages(statut: string): Stage[] {
  const at = (done: number, current: number, fail = false): Stage[] =>
    STAGES.map((label, i) => ({ label, state: i < done ? "fait" : i === current ? (fail ? "echec" : "encours") : "avenir" }));
  switch (statut) {
    case "proposee":
      return at(1, 1);
    case "executee":
      return at(5, -1);
    case "echec":
      return at(2, 2, true);
    case "refusee":
    case "perimee":
      return at(1, 1, true);
    default:
      return at(0, 0);
  }
}

const DOT: Record<Stage["state"], string> = {
  fait: "border-brand-green bg-brand-green text-white",
  encours: "border-brand-purple text-brand-purple",
  echec: "border-brand-orange bg-brand-orange text-white",
  avenir: "border-hair text-muted",
};

export function Frise({ stages }: { stages: Stage[] }) {
  return (
    <ol className="mt-1 flex flex-wrap items-center gap-1" aria-label="Frise d'état">
      {stages.map((s, i) => (
        <li key={`${s.label}-${i}`} className="flex items-center gap-1">
          <span className={cn("rounded-full border px-2 py-0.5 text-xxs", DOT[s.state])} title={s.state}>
            {s.state === "fait" ? "✓ " : s.state === "echec" ? "✗ " : ""}
            {s.label}
          </span>
          {i < stages.length - 1 && <span className="text-xxs text-muted">→</span>}
        </li>
      ))}
    </ol>
  );
}

export function ProposalFrise({ statut }: { statut: string }) {
  return <Frise stages={proposalStages(statut)} />;
}

/** Etapes d'une execution : [role, libelle, statut a_faire | fait | interrompu] (workflows.Run.steps). */
export function RunFrise({ etapes, statut }: { etapes: unknown; statut: string }) {
  const steps = Array.isArray(etapes) ? (etapes as unknown[]) : [];
  const stages: Stage[] = steps.map((s) => {
    const a = Array.isArray(s) ? (s as unknown[]) : [];
    const st = txt(a[2]).toLowerCase();
    const state: Stage["state"] = st === "fait" ? "fait" : st === "interrompu" ? "echec" : st === "a_faire" ? "avenir" : "encours";
    return { label: txt(a[1]) || txt(a[0]), state };
  });
  stages.push({ label: statut === "reussi" ? "Réussie" : statut === "echec" ? "Échec (rollback)" : "En cours", state: statut === "reussi" ? "fait" : statut === "echec" ? "echec" : "encours" });
  return <Frise stages={stages} />;
}

// ------------------------------------------------ F76 : carte du mesh ---------------------------------------------
export function MeshMapPanel() {
  const map = useApi(() => api.get<{ carte: SmartArt; incoherences: Row[] }>("mesh/map"));
  return (
    <Section title="Carte du mesh (F76)" accent="purple">
      <Status loading={map.loading} error={map.error} />
      {map.data && <SmartArtBlock sa={map.data.carte} />}
      {map.data && map.data.incoherences.length > 0 && (
        <Note tone="warn">{map.data.incoherences.length} incohérence(s) équipe / domaine : voir l'annuaire ci-dessous.</Note>
      )}
    </Section>
  );
}

// ------------------------------------------------ F102 : organigramme des equipes ---------------------------------
export function TeamOrgPanel() {
  const org = useApi(() => api.get<{ organigramme: SmartArt; equipes: number }>("teams/org"));
  return (
    <Section title="Organigramme des équipes (F102)" accent="purple">
      <Status loading={org.loading} error={org.error} empty={org.data?.equipes === 0} emptyText="Aucune équipe visible." />
      {org.data && org.data.equipes > 0 && <SmartArtBlock sa={org.data.organigramme} />}
    </Section>
  );
}

// ------------------------------------------------ F103 : creer une equipe -----------------------------------------
const FILIERES = ["Supply Chain", "PTE", "UDR", "Transverse"];

export function TeamCreatePanel({ onCreated }: { onCreated?: () => void }) {
  const [agents, setAgents] = useState<MentionAgent[]>([]);
  const [f, setF] = useState({ name: "", mission: "", filiere: "Transverse", handle: "", lead: "", creerChef: true });
  const [members, setMembers] = useState<string[]>([]);
  const act = useAction();
  useEffect(() => {
    loadMentionAgents()
      .then((l) => setAgents(l.filter((a) => !a.systeme && a.agent_id)))
      .catch(() => setAgents([]));
  }, []);
  const toggle = (id: string) => setMembers((m) => (m.includes(id) ? m.filter((x) => x !== id) : [...m, id]));
  const create = () =>
    act.run(
      () =>
        api.post<{ team_id: string; message: string }>("teams", {
          name: f.name, mission: f.mission, filiere: f.filiere, handle: f.handle, members,
          lead_agent_id: f.lead || null, creer_chef: !f.lead && f.creerChef,
        }),
      (r) => {
        onCreated?.();
        return `${r.message} (${r.team_id})`;
      },
      "Enregistrer cette équipe en brouillon ?",
    );
  return (
    <Section title="Créer une équipe (F103)" accent="green">
      <Note>Brouillon uniquement : testez l'équipe dans Team Designer, puis un administrateur la publie. 8 membres au plus.</Note>
      <div className="grid gap-2 md:grid-cols-2">
        <Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="Nom de l'équipe" aria-label="Nom" />
        <Input value={f.handle} onChange={(e) => setF({ ...f, handle: e.target.value })} placeholder="Nom d'appel @ (facultatif)" aria-label="Appel" />
        <select className="h-8 rounded-md border border-hair bg-white px-2 text-xs" value={f.filiere} onChange={(e) => setF({ ...f, filiere: e.target.value })} aria-label="Filière">
          {FILIERES.map((x) => <option key={x}>{x}</option>)}
        </select>
        <select className="h-8 rounded-md border border-hair bg-white px-2 text-xs" value={f.lead} onChange={(e) => setF({ ...f, lead: e.target.value })} aria-label="Chef">
          <option value="">{f.creerChef ? "Chef : créer un chef prérempli (brouillon)" : "Sans chef"}</option>
          {agents.map((a) => <option key={a.agent_id} value={a.agent_id}>Chef : {a.nom}</option>)}
        </select>
      </div>
      <Textarea className="mt-2" rows={2} value={f.mission} onChange={(e) => setF({ ...f, mission: e.target.value })} placeholder="Mission (140 caractères au plus)" aria-label="Mission" />
      {!f.lead && (
        <label className="mt-1 flex items-center gap-1 text-xs">
          <input type="checkbox" checked={f.creerChef} onChange={(e) => setF({ ...f, creerChef: e.target.checked })} /> Créer un chef d'équipe prérempli
        </label>
      )}
      <p className="mt-2 text-xxs text-muted">Membres ({members.length}/8) :</p>
      <div className="flex max-h-40 flex-wrap gap-1 overflow-auto">
        {agents.filter((a) => a.agent_id !== f.lead).map((a) => (
          <button key={a.agent_id} type="button" onClick={() => toggle(String(a.agent_id))}
            className={cn("rounded-full border px-2 py-0.5 text-xxs", members.includes(String(a.agent_id)) ? "border-brand-green font-semibold" : "border-hair")}>
            {a.nom}{a.statut && a.statut !== "publie" ? ` (${a.statut})` : ""}
          </button>
        ))}
      </div>
      <div className="mt-2">
        <Button disabled={act.busy || !f.name.trim() || members.length === 0 || members.length > 8} onClick={create}>Enregistrer en brouillon</Button>
      </div>
      {act.feedback}
    </Section>
  );
}

// ------------------------------------------------ F104 : mes equipes ----------------------------------------------
export function MyTeamsPanel() {
  const mine = useApi(() => api.get<{ equipes: Row[]; administrateur: boolean; statuts: Record<string, string> }>("teams/mine"));
  const [sel, setSel] = useState("");
  const hist = useApi(() => (sel ? api.get<{ historique: Row[] }>(`teams/${encodeURIComponent(sel)}/history`) : Promise.resolve(null)), [sel]);
  const act = useAction();
  const rows = mine.data?.equipes ?? [];
  const team = rows.find((r) => txt(r.team_id) === sel);
  const setStatus = (statut: string) =>
    act.run(
      () => api.post<{ statut: string }>(`teams/${encodeURIComponent(sel)}/status`, { statut }),
      (r) => {
        mine.reload();
        hist.reload();
        return `Statut : ${r.statut}.`;
      },
      `${mine.data?.statuts[statut] ?? statut} : confirmer ?`,
    );
  return (
    <Section title="Mes équipes (F104)" accent="purple">
      <Status loading={mine.loading} error={mine.error} empty={!mine.loading && rows.length === 0} emptyText="Vous n'avez créé aucune équipe." />
      {rows.length > 0 && (
        <DataTable rows={rows} onRow={(r) => setSel(txt(r.team_id))}
          columns={["Équipe", "Appel", "Filière", "Statut", "Chef", "Membres", "Mise à jour"].map((k) => ({ key: k, label: k }))} />
      )}
      {team && (
        <div className="mt-2 rounded-md border border-hair p-2">
          <p className="text-xs font-semibold">{txt(team["Équipe"])} · {txt(team.Statut)}</p>
          <div className="mt-1 flex flex-wrap gap-2">
            {team.Statut !== "brouillon" && <Button size="sm" variant="secondary" disabled={act.busy} onClick={() => setStatus("brouillon")}>Retour en brouillon</Button>}
            {team.Statut !== "archive" && <Button size="sm" variant="danger" disabled={act.busy} onClick={() => setStatus("archive")}>Archiver</Button>}
            {mine.data?.administrateur && team.Statut !== "publie" && <Button size="sm" disabled={act.busy} onClick={() => setStatus("publie")}>Publier (administrateur)</Button>}
          </div>
          {!mine.data?.administrateur && team.Statut !== "publie" && (
            <p className="mt-1 text-xxs text-muted">Publication bloquée pour vous : elle est décidée par un administrateur des équipes (test multi-agents réussi exigé). Transmettez-lui l'appel @{txt(team.Appel).replace(/^@/, "")}.</p>
          )}
          {act.feedback}
          <Status loading={hist.loading} error={hist.error} />
          {hist.data && hist.data.historique.length > 0 && <DataTable rows={hist.data.historique} columns={autoColumns(hist.data.historique)} />}
        </div>
      )}
    </Section>
  );
}

// ------------------------------------------------ F95 : historique des flux ---------------------------------------
export function FluxHistoryPanel() {
  const list = useApi(() => api.get<{ flux: Row[] }>("maker/flux"));
  const [fid, setFid] = useState("");
  const h = useApi(() => (fid ? api.get<{ demandes: Row[]; appels: Row[]; portee: string }>(`maker/flux/${encodeURIComponent(fid)}/history`) : Promise.resolve(null)), [fid]);
  return (
    <Section title="Historique des flux (F95)" accent="purple"
      right={
        <select className="h-8 rounded-md border border-hair bg-white px-2 text-xs" value={fid} onChange={(e) => setFid(e.target.value)} aria-label="Flux">
          <option value="">Choisir un flux…</option>
          {(list.data?.flux ?? []).map((x) => <option key={txt(x.id)} value={txt(x.id)}>{txt(x.nom)} ({txt(x.statut)})</option>)}
        </select>
      }>
      <Status loading={list.loading || h.loading} error={list.error || h.error} />
      {h.data && (
        <>
          <p className="text-xxs text-muted">Portée : {h.data.portee}.</p>
          <p className="mt-1 text-xs font-semibold">Demandes ({h.data.demandes.length})</p>
          <DataTable rows={h.data.demandes} columns={autoColumns(h.data.demandes)} empty="Aucune demande." />
          <p className="mt-2 text-xs font-semibold">Appels par les agents ({h.data.appels.length})</p>
          <DataTable rows={h.data.appels} columns={autoColumns(h.data.appels)} empty="Aucun appel journalisé." />
        </>
      )}
    </Section>
  );
}
