/** Couverture V1.1 : panneaux des fonctionnalités complétées (Factory F21/F27/F28, Gouvernance F04/F119/F122-F124).
 *  Lecture avec les droits de l'utilisateur ; toute écriture est réservée aux administrateurs et confirmée. */
import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { autoColumns, DataTable, Note, Section, Status, useAction, useApi } from "@/components/common/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";

type Row = Record<string, unknown>;
const txt = (v: unknown) => (v === null || v === undefined ? "" : typeof v === "object" ? JSON.stringify(v) : String(v));

// --- Gouvernance : F04 tables, F122 profils de Providers --------------------------------------------------------
export function GovernanceCompletion() {
  const tables = useApi(() => api.get<{ schema: string; tables: Row[]; absentes: number; admin: boolean }>("governance/tables"));
  const prof = useApi(() => api.get<{ profils: Row[]; familles: Record<string, string[]>; admin: boolean }>("governance/profiles"));
  const act = useAction();
  const [wid, setWid] = useState("");
  const [providers, setProviders] = useState<Record<string, string>>({});
  const [models, setModels] = useState({ llm: "", embedding: "" });
  const absentes = (tables.data?.tables ?? []).filter((r) => r["État"] === "absente").map((r) => txt(r.Table));
  const init = () =>
    act.run(() => api.post<{ resultats: Row[] }>("governance/tables/init", { tables: absentes }),
      (r) => { tables.reload(); return `${r.resultats.filter((x) => x["Résultat"] === "créée").length} table(s) créée(s).`; },
      `Créer les ${absentes.length} table(s) absente(s) ? Aucune table existante n'est modifiée.`);
  const save = () =>
    act.run(() => api.post(`governance/profiles/${encodeURIComponent(wid)}`, { providers, models, secrets: {} }),
      () => { prof.reload(); return `Profil du Workspace ${wid} enregistré.`; }, `Enregistrer le profil de Providers de ${wid} ?`);
  return (
    <>
      {act.feedback}
      <Section title="Initialisation des tables (F04)" accent="ink">
        <Status loading={tables.loading} error={tables.error} />
        {tables.data && (
          <>
            <p className="mb-2 text-xs text-muted">Schéma {tables.data.schema} : {tables.data.tables.length} tables déclarées dans database/*.sql, {tables.data.absentes} absente(s). Seules les tables absentes sont créées (CREATE TABLE IF NOT EXISTS) ; rien n'est modifié ni supprimé.</p>
            {tables.data.admin && absentes.length > 0 && <Button disabled={act.busy} onClick={init}>Créer les tables absentes</Button>}
            {!tables.data.admin && <Note>Lecture seule : l'initialisation est réservée aux administrateurs des outils.</Note>}
            <DataTable rows={tables.data.tables} columns={autoColumns(tables.data.tables)} />
          </>
        )}
      </Section>
      <Section title="Profils de Providers par Workspace (F122)" accent="green">
        <Status loading={prof.loading} error={prof.error} />
        {prof.data && (
          <>
            <DataTable rows={prof.data.profils} columns={autoColumns(prof.data.profils, 8).filter((c) => c.key !== "workspace_id")} onRow={(r) => { setWid(txt(r.workspace_id)); setProviders((r.Providers as Record<string, string>) ?? {}); }} />
            {prof.data.admin && wid && (
              <div className="mt-2 grid gap-2 md:grid-cols-3">
                {Object.entries(prof.data.familles).map(([f, names]) => (
                  <label key={f} className="block text-xs"><span className="mb-0.5 block text-muted">{f}</span>
                    <select className="h-8 w-full rounded-md border border-hair bg-white px-2 text-xs" value={providers[f] ?? ""} onChange={(e) => setProviders({ ...providers, [f]: e.target.value })}>
                      <option value="">configuration globale</option>
                      {names.map((n) => <option key={n} value={n}>{n}</option>)}
                    </select>
                  </label>
                ))}
                <label className="block text-xs"><span className="mb-0.5 block text-muted">Modèle LLM (fournisseur:modèle)</span><Input value={models.llm} onChange={(e) => setModels({ ...models, llm: e.target.value })} /></label>
                <label className="block text-xs"><span className="mb-0.5 block text-muted">Modèle d'embedding</span><Input value={models.embedding} onChange={(e) => setModels({ ...models, embedding: e.target.value })} /></label>
                <div className="flex items-end"><Button disabled={act.busy} onClick={save}>Enregistrer le profil de {wid}</Button></div>
              </div>
            )}
            {!prof.data.admin && <Note>Lecture seule : la modification des profils est réservée aux administrateurs.</Note>}
          </>
        )}
      </Section>
    </>
  );
}

// --- Monitoring : F119 erreurs et refus, F123 consommation, F124 audit d'identité --------------------------------
export function MonitoringCompletion() {
  const [statut, setStatut] = useState("erreurs_refus");
  const calls = useApi(() => api.get<{ appels: Row[]; total_lus: number; statuts: string[] }>(`governance/calls?statut=${encodeURIComponent(statut)}`), [statut]);
  const conso = useApi(() => api.get<{ par_agent: Row[]; par_workflow: Row[]; providers: Row[]; tarifs: Row[]; portee: string }>("governance/consumption"));
  const [alertes, setAlertes] = useState(false);
  const ident = useApi(() => api.get<{ lignes: Row[]; total: number; non_conformes: number }>(`governance/identity?alertes=${alertes}`), [alertes]);
  return (
    <>
      <Section title="Appels en erreur ou refusés (F119)" accent="orange" right={
        <select className="h-7 rounded-md border border-hair bg-white px-2 text-xs" value={statut} onChange={(e) => setStatut(e.target.value)}>
          <option value="erreurs_refus">erreurs et refus</option><option value="erreur">erreurs</option><option value="refuse">refus</option><option value="">tous</option>
        </select>}>
        <Status loading={calls.loading} error={calls.error} />
        {calls.data && <><p className="mb-1 text-xs text-muted">{calls.data.appels.length} appel(s) sur les {calls.data.total_lus} derniers lus.</p><DataTable rows={calls.data.appels} columns={autoColumns(calls.data.appels, 8)} empty="Aucun appel pour ce filtre." /></>}
      </Section>
      <Section title="Consommation (F123)" accent="purple">
        <Status loading={conso.loading} error={conso.error} />
        {conso.data && (
          <>
            <Note>{conso.data.portee}</Note>
            <p className="mt-2 text-xs text-muted">Par agent</p><DataTable rows={conso.data.par_agent} columns={autoColumns(conso.data.par_agent, 9)} empty="Aucun tour mesuré depuis le démarrage." />
            <p className="mt-2 text-xs text-muted">Par workflow</p><DataTable rows={conso.data.par_workflow} columns={autoColumns(conso.data.par_workflow, 9)} empty="Aucun workflow mesuré." />
            <p className="mt-2 text-xs text-muted">Providers</p><DataTable rows={conso.data.providers} columns={autoColumns(conso.data.providers, 8)} empty="Aucun appel de Provider mesuré." />
            <p className="mt-2 text-xs text-muted">Tarifs configurés</p><DataTable rows={conso.data.tarifs} columns={autoColumns(conso.data.tarifs)} empty="Aucun tarif configuré : les coûts restent « non évalués »." />
          </>
        )}
      </Section>
      <Section title="Audit d'identité des appels d'outils (F124)" accent="ink" right={
        <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={alertes} onChange={(e) => setAlertes(e.target.checked)} />non conformes seulement</label>}>
        <Status loading={ident.loading} error={ident.error} />
        {ident.data && <><p className="mb-1 text-xs text-muted">{ident.data.total} appel(s) audité(s) depuis le démarrage, {ident.data.non_conformes} non conforme(s).</p><DataTable rows={ident.data.lignes} columns={autoColumns(ident.data.lignes, 10)} empty="Aucun appel audité depuis le démarrage de l'App." /></>}
      </Section>
    </>
  );
}

// --- Factory : F28 services, F21 découverte, F27 démonstrations ----------------------------------------------------
export function FactoryCompletion() {
  const services = useApi(() => api.get<{ services: Row[] }>("factory/services"));
  const demos = useApi(() => api.get<{ demos: Row[]; admin: boolean }>("factory/demos"));
  const act = useAction();
  const [sources, setSources] = useState("");
  const [found, setFound] = useState<{ tables: Row[]; liens_probables: Row[]; constats: unknown[] } | null>(null);
  const discover = () =>
    act.run(() => api.post<{ tables: Row[]; liens_probables: Row[]; constats: unknown[] }>("factory/discover", { sources: sources.split(/[\s,;]+/).filter(Boolean) }),
      (r) => { setFound(r); return `${r.tables.length} table(s) analysée(s) avec vos droits.`; });
  const build = (key: string, nom: string) =>
    act.run(() => api.post<{ workspace_id: string }>(`factory/demos/${encodeURIComponent(key)}`),
      (r) => { demos.reload(); return `Workspace ${r.workspace_id} : organisation générée et liée.`; },
      `Créer ou reprendre « ${nom} », générer son organisation (AG10) et la lier ? Vous validez cette opération.`);
  return (
    <>
      {act.feedback}
      <Section title="Services de la Factory (F28)" accent="green">
        <Status loading={services.loading} error={services.error} />
        {services.data && <DataTable rows={services.data.services} columns={[{ key: "Service", label: "Service", render: (r) => (r.route ? <Link className="underline" to={txt(r.route)}>{txt(r.Service)}</Link> : txt(r.Service)) }, { key: "Description", label: "Description" }]} />}
      </Section>
      <Section title="Découverte des sources avec vos droits (F21)" accent="purple">
        <p className="mb-2 text-xs text-muted">Statistiques agrégées calculées avec vos droits Unity Catalog ; aucune ligne copiée, aucune écriture.</p>
        <div className="flex gap-2"><Input value={sources} onChange={(e) => setSources(e.target.value)} placeholder="catalogue.schéma.table, … (20 au plus)" /><Button disabled={act.busy || !sources.trim()} onClick={discover}>Découvrir</Button></div>
        {found && (
          <div className="mt-2">
            <DataTable rows={found.tables} columns={autoColumns(found.tables)} />
            {found.liens_probables.length > 0 && <><p className="mt-2 text-xs text-muted">Liens probables (constats statistiques, à valider)</p><DataTable rows={found.liens_probables} columns={autoColumns(found.liens_probables)} /></>}
          </div>
        )}
      </Section>
      <Section title="Workspaces de démonstration (F27)" accent="orange">
        <Status loading={demos.loading} error={demos.error} />
        {demos.data && (
          <DataTable rows={demos.data.demos} columns={[...autoColumns(demos.data.demos, 7).filter((c) => c.key !== "cle" && c.key !== "workspace_id"),
            { key: "_a", label: "", render: (r) => (r.workspace_id ? <Link className="underline" to={`/workspaces/${txt(r.workspace_id)}`}>Ouvrir</Link> : null) },
            ...(demos.data.admin ? [{ key: "_b", label: "", render: (r: Row) => <Button size="sm" variant="outline" disabled={act.busy} onClick={() => build(txt(r.cle), txt(r.Workspace))}>{r.Existe === "oui" ? "Régénérer l'organisation" : "Créer"}</Button> }] : [])]} />
        )}
        {demos.data && !demos.data.admin && <Note>La création et la régénération sont réservées aux administrateurs.</Note>}
      </Section>
    </>
  );
}

// --- Agent Mesh : F75 annuaire, F77 recherche par capacité ----------------------------------------------------------
type Dir = { domaines: { domaine: string; equipes: Row[]; equipes_en_preparation: string[]; agents_publies: string[] }[]; sans_domaine: string[]; hors_equipe: string[]; equipes_hors_domaine: string[]; incoherences: Row[] };
export function MeshCompletion() {
  const dir = useApi(() => api.get<Dir>("mesh/directory"));
  const [q, setQ] = useState("");
  const [dom, setDom] = useState("");
  const [res, setRes] = useState<{ equipes: Row[]; agents: Row[]; equipe_recommandee?: string; mots_recherches: string[] } | null>(null);
  const act = useAction();
  const search = () => act.run(() => api.get<{ equipes: Row[]; agents: Row[]; equipe_recommandee?: string; mots_recherches: string[] }>(`mesh/search?capacite=${encodeURIComponent(q)}&domaine=${encodeURIComponent(dom)}`),
    (r) => { setRes(r); return `${r.equipes.length} équipe(s), ${r.agents.length} agent(s) trouvé(s).`; });
  return (
    <>
      {act.feedback}
      <Section title="Recherche par capacité (F77)" accent="purple">
        <div className="flex flex-wrap gap-2">
          <Input className="max-w-md" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Capacité recherchée (ex. régularité, prévision, qualité)" />
          <select className="h-8 rounded-md border border-hair bg-white px-2 text-xs" value={dom} onChange={(e) => setDom(e.target.value)}>
            <option value="">tous les domaines</option>
            {(dir.data?.domaines ?? []).map((d) => <option key={d.domaine} value={d.domaine}>{d.domaine}</option>)}
          </select>
          <Button disabled={act.busy || !q.trim()} onClick={search}>Rechercher</Button>
        </div>
        {res && (
          <div className="mt-2">
            {res.equipe_recommandee && <Note tone="ok">Équipe recommandée : {res.equipe_recommandee} (correspondance de mots, à confirmer).</Note>}
            <DataTable rows={res.equipes} columns={autoColumns(res.equipes, 8).filter((c) => c.key !== "team_id")} empty="Aucune équipe correspondante." />
            <div className="mt-2"><DataTable rows={res.agents} columns={autoColumns(res.agents, 8).filter((c) => c.key !== "agent_id")} empty="Aucun agent correspondant." /></div>
          </div>
        )}
      </Section>
      <Section title="Annuaire : domaines, équipes, agents (F75)" accent="green">
        <Status loading={dir.loading} error={dir.error} />
        {dir.data && (
          <>
            {dir.data.domaines.map((d) => (
              <div key={d.domaine} className="mb-3">
                <p className="text-xs font-semibold">{d.domaine} · {d.equipes.length} équipe(s) publiée(s) · {d.agents_publies.length} agent(s) publié(s)</p>
                {d.equipes.length > 0 && <DataTable rows={d.equipes.map((e) => ({ Équipe: e.equipe, Appel: e.appel, Chef: (e.chef as Row | null)?.nom ?? "", Membres: ((e.membres as Row[]) ?? []).map((m) => txt(m.nom)).join(", "), Joignable: e.joignable ? "oui" : "non", Mission: e.mission }))} columns={autoColumns([{ Équipe: "", Appel: "", Chef: "", Membres: "", Joignable: "", Mission: "" }])} />}
                {d.equipes_en_preparation.length > 0 && <p className="text-xxs text-muted">En préparation : {d.equipes_en_preparation.join(", ")}</p>}
              </div>
            ))}
            {dir.data.hors_equipe.length > 0 && <Note>Agents publiés hors équipe : {dir.data.hors_equipe.join(", ")}</Note>}
            {dir.data.sans_domaine.length > 0 && <Note>Agents publiés sans domaine : {dir.data.sans_domaine.join(", ")}</Note>}
            {dir.data.incoherences.length > 0 && <><p className="mt-2 text-xs text-muted">Incohérences équipe / domaine à corriger</p><DataTable rows={dir.data.incoherences} columns={autoColumns(dir.data.incoherences).filter((c) => c.key !== "agent_id")} /></>}
          </>
        )}
      </Section>
    </>
  );
}

// --- Équipes : F106 modèles, F107 garde-fous, F108 agents système, F132 connaissances d'une équipe ------------------
export function TeamCompletion() {
  const models = useApi(() => api.get<{ catalogue: Row[]; enregistres: Row[]; erreur: string }>("teams/models"));
  const guards = useApi(() => api.get<{ limites: Row[]; regles: string[] }>("teams/guardrails"));
  const sys = useApi(() => api.get<{ agents: Row[] }>("teams/system-agents"));
  const teams = useApi(() => api.get<{ elements: Row[] }>("resources/teams"));
  const [tid, setTid] = useState("");
  const know = useApi(() => (tid ? api.get<{ equipe: string; agents: Row[]; sources: Row[] }>(`teams/${encodeURIComponent(tid)}/knowledge`) : Promise.resolve(null)), [tid]);
  return (
    <>
      <Section title="Modèles d'équipe (F106)" accent="green">
        <Status loading={models.loading} error={models.error} />
        {models.data && (
          <>
            <DataTable rows={models.data.catalogue} columns={[{ key: "Modèle", label: "Modèle" }, { key: "Description", label: "Description" }, { key: "Rôles", label: "Rôles", render: (r) => ((r.roles as Row[]) ?? []).map((x) => txt(x.role ?? x.nom ?? x.titre)).filter(Boolean).join(", ") || txt(r["Rôles"]) }]} />
            <p className="mt-2 text-xs text-muted">Modèles enregistrés depuis une équipe ({models.data.enregistres.length})</p>
            {models.data.erreur ? <Note tone="warn">{models.data.erreur}</Note> : <DataTable rows={models.data.enregistres} columns={autoColumns(models.data.enregistres)} empty="Aucun modèle enregistré." />}
            <p className="mt-1 text-xxs text-muted">Pour composer une équipe depuis un modèle : Team Designer, mode « Depuis un modèle ».</p>
          </>
        )}
      </Section>
      <Section title="Garde-fous communs (F107)" accent="orange">
        <Status loading={guards.loading} error={guards.error} />
        {guards.data && <><DataTable rows={guards.data.limites} columns={autoColumns(guards.data.limites)} /><ul className="mt-2 list-disc pl-5 text-xs">{guards.data.regles.map((r) => <li key={r}>{r}</li>)}</ul></>}
      </Section>
      <Section title="Agents système (F108)" accent="purple">
        <Status loading={sys.loading} error={sys.error} />
        {sys.data && <DataTable rows={sys.data.agents} columns={autoColumns(sys.data.agents, 8).filter((c) => c.key !== "outils")} />}
      </Section>
      <Section title="Connaissances d'une équipe (F132)" accent="ink" right={
        <select className="h-7 rounded-md border border-hair bg-white px-2 text-xs" value={tid} onChange={(e) => setTid(e.target.value)}>
          <option value="">Choisir une équipe…</option>
          {(teams.data?.elements ?? []).map((t) => <option key={txt(t.id)} value={txt(t.id)}>{txt(t.nom)}</option>)}
        </select>}>
        {!tid && <p className="text-xs text-muted">Sources de connaissance déclarées par le chef et les membres de l'équipe.</p>}
        <Status loading={Boolean(tid) && know.loading} error={know.error} />
        {know.data && <><DataTable rows={know.data.sources} columns={autoColumns(know.data.sources)} empty="Aucune source de connaissance déclarée par ses agents." /><div className="mt-2"><DataTable rows={know.data.agents} columns={autoColumns(know.data.agents).filter((c) => c.key !== "tables")} /></div></>}
      </Section>
    </>
  );
}

// --- Maker Studio : F81 persona, F83 fiche produit ----------------------------------------------------------------
type Persona = { handle: string; persona: string; tagline: string; call_examples: string[]; aliases: string[] };
export function AgentCompletion({ agentId }: { agentId: string }) {
  const pers = useApi(() => api.get<{ persona: Persona; badge: string; modifiable: boolean }>(`maker/agents/${encodeURIComponent(agentId)}/persona`), [agentId]);
  const sheet = useApi(() => api.get<Row & { outils: Row[]; exemples: string[]; connaissances: string[]; synthese_classes: Row }>(`maker/agents/${encodeURIComponent(agentId)}/sheet`), [agentId]);
  const [form, setForm] = useState<Persona | null>(null);
  const act = useAction();
  const p = form ?? pers.data?.persona ?? null;
  const save = () => p && act.run(() => api.post(`maker/agents/${encodeURIComponent(agentId)}/persona`, p), () => { pers.reload(); sheet.reload(); setForm(null); return "Persona enregistrée."; });
  const lines = (v: string) => v.split("\n").map((x) => x.trim()).filter(Boolean);
  return (
    <>
      {act.feedback}
      <Section title="Persona de l'agent (F81)" accent="purple">
        <Status loading={pers.loading} error={pers.error} />
        {p && pers.data && (
          <div className="grid gap-2 md:grid-cols-2">
            <label className="block text-xs"><span className="mb-0.5 block text-muted">Nom d'appel @</span><Input disabled={!pers.data.modifiable} value={p.handle} onChange={(e) => setForm({ ...p, handle: e.target.value })} /></label>
            <label className="block text-xs"><span className="mb-0.5 block text-muted">Persona (rôle affiché)</span><Input disabled={!pers.data.modifiable} value={p.persona} onChange={(e) => setForm({ ...p, persona: e.target.value })} /></label>
            <label className="block text-xs md:col-span-2"><span className="mb-0.5 block text-muted">Accroche</span><Input disabled={!pers.data.modifiable} value={p.tagline} onChange={(e) => setForm({ ...p, tagline: e.target.value })} /></label>
            <label className="block text-xs"><span className="mb-0.5 block text-muted">Exemples d'appel (un par ligne)</span><textarea disabled={!pers.data.modifiable} className="h-20 w-full rounded-md border border-hair p-2 text-xs" value={p.call_examples.join("\n")} onChange={(e) => setForm({ ...p, call_examples: lines(e.target.value) })} /></label>
            <label className="block text-xs"><span className="mb-0.5 block text-muted">Anciens noms (un par ligne)</span><textarea disabled={!pers.data.modifiable} className="h-20 w-full rounded-md border border-hair p-2 text-xs" value={p.aliases.join("\n")} onChange={(e) => setForm({ ...p, aliases: lines(e.target.value) })} /></label>
            <p className="text-xxs text-muted md:col-span-2">La mention « {pers.data.badge} » reste affichée partout ; le prénom ne change ni les droits ni les outils.</p>
            {pers.data.modifiable && <div><Button disabled={act.busy || !form} onClick={save}>Enregistrer la persona</Button></div>}
          </div>
        )}
      </Section>
      <Section title="Fiche produit (F83)" accent="green">
        <Status loading={sheet.loading} error={sheet.error} />
        {sheet.data && (
          <>
            <p className="text-sm font-semibold">{txt(sheet.data.nom)} <span className="text-xxs font-normal text-muted">{txt(sheet.data.badge)} · {sheet.data.appel ? `@${txt(sheet.data.appel)}` : "sans nom d'appel"} · {txt(sheet.data.statut)} · v{txt(sheet.data.version)}</span></p>
            <p className="text-xs">{txt(sheet.data.accroche)}</p>
            <p className="mt-1 text-xs text-muted">{txt(sheet.data.description)}</p>
            <p className="mt-1 text-xxs text-muted">Modèle : {txt(sheet.data.modele)} · Catégorie : {txt(sheet.data.categorie)} · Classe d'écriture maximale : {txt((sheet.data.synthese_classes as Row)?.libelle)}</p>
            {sheet.data.exemples.length > 0 && <ul className="mt-1 list-disc pl-5 text-xs">{sheet.data.exemples.map((x) => <li key={x}>{x}</li>)}</ul>}
            <div className="mt-2"><DataTable rows={sheet.data.outils} columns={autoColumns(sheet.data.outils).filter((c) => c.key !== "tool_id")} empty="Aucun outil." /></div>
            <p className="mt-1 text-xxs text-muted">Connaissances : {sheet.data.connaissances.join(", ") || "aucune"}</p>
          </>
        )}
      </Section>
    </>
  );
}

// --- Tool Builder : F90 restaurer une version -----------------------------------------------------------------------
export function ToolRestorePanel() {
  const tools = useApi(() => api.get<{ outils: Row[] }>("maker/tools"));
  const [tid, setTid] = useState("");
  const detail = useApi(() => (tid ? api.get<{ versions: Row[]; modifiable: boolean }>(`maker/tools/${encodeURIComponent(tid)}`) : Promise.resolve(null)), [tid]);
  const act = useAction();
  const mine = (tools.data?.outils ?? []).filter((t) => t.personnalise);
  const restore = (v: unknown) => act.run(() => api.post<{ version: number }>(`maker/tools/${encodeURIComponent(tid)}/restore/${txt(v)}`, {}),
    (r) => { detail.reload(); return `Version ${txt(v)} restaurée en brouillon (nouvelle version ${r.version}).`; }, `Restaurer la version ${txt(v)} de ${tid} en brouillon ?`);
  return (
    <Section title="Restaurer une version d'outil (F90)" accent="ink" right={
      <select className="h-7 rounded-md border border-hair bg-white px-2 text-xs" value={tid} onChange={(e) => setTid(e.target.value)}>
        <option value="">Outil créé…</option>
        {mine.map((t) => <option key={txt(t.tool_id)} value={txt(t.tool_id)}>{txt(t.name ?? t.tool_id)}</option>)}
      </select>}>
      {act.feedback}
      {!tid && <p className="text-xs text-muted">La restauration crée une nouvelle version en brouillon ; la publication passe par la validation habituelle.</p>}
      {detail.data && <DataTable rows={detail.data.versions} columns={[...autoColumns(detail.data.versions, 6).filter((c) => c.key !== "spec" && c.key !== "test_result"),
        ...(detail.data.modifiable ? [{ key: "_r", label: "", render: (r: Row) => <Button size="sm" variant="outline" disabled={act.busy} onClick={() => restore(r.version)}>Restaurer</Button> }] : [])]} />}
    </Section>
  );
}

// --- Flux : F92 créer / modifier, F94 configuration Power Automate --------------------------------------------------
type Param = { nom: string; type: string; obligatoire: boolean; description: string; valeurs: string };
const EMPTY_FLUX = { tool_id: "", name: "", description: "", type: "lecture", reponse: "", delai_minutes: 60 };
export function FluxCompletion() {
  const list = useApi(() => api.get<{ flux: Row[] }>("maker/flux"));
  const [fid, setFid] = useState("");
  const cfg = useApi(() => (fid ? api.get<{ brouillon: Row; requetes: Record<string, string>; schema_parametres: unknown; table: string }>(`maker/flux/${encodeURIComponent(fid)}/config`) : Promise.resolve(null)), [fid]);
  const [f, setF] = useState(EMPTY_FLUX);
  const [params, setParams] = useState<Param[]>([]);
  const [errs, setErrs] = useState<string[]>([]);
  const act = useAction();
  const body = () => ({ brouillon: { ...f, parametres: params.map((p) => ({ ...p, valeurs: p.valeurs.split(",").map((x) => x.trim()).filter(Boolean) })) } });
  const load = () => {
    const b = cfg.data?.brouillon;
    if (!b) return;
    setF({ tool_id: txt(b.tool_id), name: txt(b.name), description: txt(b.description), type: txt(b.type) || "lecture", reponse: txt(b.reponse), delai_minutes: Number(b.delai_minutes) || 60 });
    setParams(((b.parametres as Row[]) ?? []).map((p) => ({ nom: txt(p.nom), type: txt(p.type), obligatoire: Boolean(p.obligatoire), description: txt(p.description), valeurs: ((p.valeurs as string[]) ?? []).join(", ") })));
  };
  const check = () => act.run(() => api.post<{ erreurs: string[] }>("maker/flux/check", body()), (r) => { setErrs(r.erreurs); return r.erreurs.length ? `${r.erreurs.length} point(s) à corriger.` : "Flux conforme."; });
  const save = () => act.run(() => api.post<{ flux: string; version: number }>("maker/flux", body()), (r) => { list.reload(); setFid(r.flux); return `Flux ${r.flux} enregistré en brouillon (version ${r.version}).`; });
  const sel = "h-8 rounded-md border border-hair bg-white px-2 text-xs";
  return (
    <>
      {act.feedback}
      <Section title="Créer ou modifier un flux (F92)" accent="green" right={
        <div className="flex gap-1">
          <select className={sel} value={fid} onChange={(e) => setFid(e.target.value)}>
            <option value="">Nouveau flux</option>
            {(list.data?.flux ?? []).map((x) => <option key={txt(x.tool_id)} value={txt(x.tool_id)}>{txt(x.name ?? x.tool_id)}</option>)}
          </select>
          {fid && <Button size="sm" variant="outline" disabled={!cfg.data} onClick={load}>Charger</Button>}
        </div>}>
        <div className="grid gap-2 md:grid-cols-2">
          <label className="block text-xs"><span className="mb-0.5 block text-muted">Nom</span><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
          <label className="block text-xs"><span className="mb-0.5 block text-muted">Identifiant (flux_…, vide = dérivé du nom)</span><Input value={f.tool_id} onChange={(e) => setF({ ...f, tool_id: e.target.value })} /></label>
          <label className="block text-xs md:col-span-2"><span className="mb-0.5 block text-muted">Description pour le modèle (20 caractères au moins)</span><Input value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></label>
          <label className="block text-xs"><span className="mb-0.5 block text-muted">Type</span><select className={sel} value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}><option value="lecture">lecture</option><option value="action">action (confirmation humaine)</option></select></label>
          <label className="block text-xs"><span className="mb-0.5 block text-muted">Délai de réponse (minutes)</span><Input type="number" value={f.delai_minutes} onChange={(e) => setF({ ...f, delai_minutes: Number(e.target.value) })} /></label>
          <label className="block text-xs md:col-span-2"><span className="mb-0.5 block text-muted">Réponse attendue</span><Input value={f.reponse} onChange={(e) => setF({ ...f, reponse: e.target.value })} /></label>
        </div>
        <p className="mt-2 text-xs text-muted">Paramètres</p>
        {params.map((p, i) => (
          <div key={i} className="mb-1 grid gap-1 md:grid-cols-6">
            <Input value={p.nom} placeholder="nom" onChange={(e) => setParams(params.map((x, j) => (j === i ? { ...x, nom: e.target.value } : x)))} />
            <select className={sel} value={p.type} onChange={(e) => setParams(params.map((x, j) => (j === i ? { ...x, type: e.target.value } : x)))}>{["string", "number", "integer", "boolean", "date", "enum"].map((t) => <option key={t} value={t}>{t}</option>)}</select>
            <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={p.obligatoire} onChange={(e) => setParams(params.map((x, j) => (j === i ? { ...x, obligatoire: e.target.checked } : x)))} />obligatoire</label>
            <Input className="md:col-span-2" value={p.description} placeholder="description" onChange={(e) => setParams(params.map((x, j) => (j === i ? { ...x, description: e.target.value } : x)))} />
            <Input value={p.valeurs} placeholder="valeurs (enum, séparées par ,)" onChange={(e) => setParams(params.map((x, j) => (j === i ? { ...x, valeurs: e.target.value } : x)))} />
          </div>
        ))}
        <div className="mt-2 flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => setParams([...params, { nom: "", type: "string", obligatoire: false, description: "", valeurs: "" }])}>Ajouter un paramètre</Button>
          <Button variant="outline" disabled={act.busy} onClick={check}>Vérifier</Button>
          <Button disabled={act.busy || !f.name.trim()} onClick={save}>Enregistrer en brouillon</Button>
        </div>
        {errs.length > 0 && <ul className="mt-2 list-disc pl-5 text-xs text-brand-orange">{errs.map((e) => <li key={e}>{e}</li>)}</ul>}
      </Section>
      {fid && (
        <Section title="Configuration Power Automate (F94)" accent="purple">
          <Status loading={cfg.loading} error={cfg.error} />
          {cfg.data && (
            <>
              <p className="mb-2 text-xs text-muted">Connecteur Azure Databricks, table {cfg.data.table}. Les valeurs entre &lt; &gt; sont du contenu dynamique Power Automate.</p>
              {Object.entries(cfg.data.requetes).map(([k, v]) => (<div key={k} className="mb-2"><p className="text-xs font-semibold">{k}</p><pre className="overflow-x-auto rounded bg-surface p-2 text-xxs">{v}</pre></div>))}
              <p className="text-xs font-semibold">Schéma JSON des paramètres (action « Analyser JSON »)</p>
              <pre className="overflow-x-auto rounded bg-surface p-2 text-xxs">{JSON.stringify(cfg.data.schema_parametres, null, 2)}</pre>
            </>
          )}
        </Section>
      )}
    </>
  );
}

// --- HAKIM : F16 / F85 mentions @agent, F17 HakimAI Voix -------------------------------------------------------------
export function MentionPanel({ text = "" }: { text?: string }) {
  const data = useApi(() => api.get<{ appelables: Row[] }>("mentions"));
  const [filter, setFilter] = useState("");
  const used = new Set((text.match(/@([a-z0-9_-]+)/gi) ?? []).map((m) => m.slice(1).toLowerCase()));
  const rows = (data.data?.appelables ?? []).filter((a) => !filter || `${txt(a.appel)} ${txt(a.nom)}`.toLowerCase().includes(filter.toLowerCase()));
  return (
    <Section title="Agents appelables avec @ (F16 / F85)" accent="purple" right={<Input className="h-7 w-48" value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filtrer…" />}>
      <Status loading={data.loading} error={data.error} />
      <p className="mb-1 text-xxs text-muted">Écrire @nom dans la demande pour solliciter un agent publié ou l'un des vôtres. Cliquer pour copier l'appel.</p>
      <div className="flex flex-wrap gap-1">
        {rows.slice(0, 60).map((a) => (
          <button key={txt(a.agent_id)} type="button" title={txt(a.accroche)} onClick={() => void navigator.clipboard?.writeText(`@${txt(a.appel)} `)}
            className={`rounded-full border px-2 py-0.5 text-xxs ${used.has(txt(a.appel).toLowerCase()) ? "border-brand-green font-semibold" : "border-hair"}`}>@{txt(a.appel)} · {txt(a.nom)}</button>
        ))}
      </div>
    </Section>
  );
}

type VoiceState = { disponible: boolean; message: string; modele: string; outils: string[]; max_secondes: number; avertissement: string };
export function VoicePanel() {
  const st = useApi(() => api.get<VoiceState>("hakim/voice"));
  const [live, setLive] = useState(false);
  const [log, setLog] = useState<string[]>([]);
  const [err, setErr] = useState("");
  const pc = useRef<RTCPeerConnection | null>(null);
  const stop = () => { pc.current?.getSenders().forEach((s) => s.track?.stop()); pc.current?.close(); pc.current = null; setLive(false); };
  const start = async () => {
    setErr("");
    try {
      const s = await api.post<{ value: string; url: string; modele: string; max_secondes: number }>("hakim/voice/session");
      const conn = new RTCPeerConnection();
      pc.current = conn;
      const audio = new Audio();
      audio.autoplay = true;
      conn.ontrack = (e) => { audio.srcObject = e.streams[0]; };
      const mic = await navigator.mediaDevices.getUserMedia({ audio: true });
      mic.getTracks().forEach((t) => conn.addTrack(t, mic));
      const dc = conn.createDataChannel("oai-events");
      dc.onmessage = async (m) => {
        const ev = JSON.parse(String(m.data)) as { type: string; name?: string; arguments?: string; call_id?: string; transcript?: string };
        if (ev.type === "response.function_call_arguments.done" && ev.name) {
          const r = await api.post<{ statut: string; sortie: string }>("hakim/voice/tool", { name: ev.name, arguments: ev.arguments ?? "{}", call_id: ev.call_id ?? "" });
          setLog((l) => [...l, `Outil ${ev.name} : ${r.statut}`]);
          dc.send(JSON.stringify({ type: "conversation.item.create", item: { type: "function_call_output", call_id: ev.call_id, output: r.sortie } }));
          dc.send(JSON.stringify({ type: "response.create" }));
        } else if (ev.type === "response.output_audio_transcript.done" && ev.transcript) {
          setLog((l) => [...l, `HakimAI : ${ev.transcript}`]);
        }
      };
      const offer = await conn.createOffer();
      await conn.setLocalDescription(offer);
      const ans = await fetch(`${s.url}?model=${encodeURIComponent(s.modele)}`, { method: "POST", body: offer.sdp, headers: { Authorization: `Bearer ${s.value}`, "Content-Type": "application/sdp" } });
      if (!ans.ok) throw new Error(`Connexion vocale refusée (HTTP ${ans.status}).`);
      await conn.setRemoteDescription({ type: "answer", sdp: await ans.text() });
      setLive(true);
      window.setTimeout(stop, s.max_secondes * 1000);
    } catch (e) {
      setErr((e as Error).message);
      stop();
    }
  };
  return (
    <Section title="HakimAI Voix (F17)" accent="orange">
      <Status loading={st.loading} error={st.error} />
      {st.data && (
        <>
          <Note tone={st.data.disponible ? "info" : "warn"}>{st.data.disponible ? st.data.avertissement : st.data.message}</Note>
          <p className="mt-1 text-xxs text-muted">Lecture seule · outils autorisés : {st.data.outils.join(", ")} · session limitée à {st.data.max_secondes} s · modèle {st.data.modele}</p>
          {st.data.disponible && <div className="mt-2">{live ? <Button variant="danger" onClick={stop}>Arrêter</Button> : <Button onClick={() => void start()}>Démarrer la conversation vocale</Button>}</div>}
          {err && <Note tone="warn">{err}</Note>}
          {log.length > 0 && <ul className="mt-2 space-y-0.5 text-xs">{log.map((l, i) => <li key={i}>{l}</li>)}</ul>}
        </>
      )}
    </Section>
  );
}
