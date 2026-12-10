/** EIA Factory L04 : AI Workforce d'un plan, en quatre onglets (Discovery, AI Workforce Architecture, Simulation &
 *  Validation, Build & Deploy) et trois actions principales : choisir le domaine, valider l'architecture, construire.
 *  Toutes les règles restent dans le Core (routes /api/tc/.../workforce) ; aucune valeur n'est calculée ici. */
/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { DataTable, Note, PageHeader, Section, Status, useApi } from "@/components/common/kit";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/input";
import { api } from "@/lib/api";
import { usePageContext } from "@/lib/store";
import { Confirm } from "@/pages/TransformationPlan";

type R = Record<string, any>;
type X = { pid: string; owner: boolean; spec: R | null; skills: R[]; act: (p: Promise<unknown>, ok: string) => void; busy: boolean; go: (n: number) => void };
const SKILL_STATUT: Record<string, string> = { a_valider: "À valider", valide: "Validée", retire: "Retirée" };

const cols = (keys: string[]) => keys.map((k) => ({ key: k, label: k }));
const list = (v: unknown) => (Array.isArray(v) ? v.join(", ") : "");
const PREUVE: Record<string, string> = { L0: "L0 · texte", L1: "L1 · calcul", L2: "L2 · préparation", L3: "L3 · action réelle" };
const VERDICT: Record<string, string> = { bloque: "Bloqué", a_valider: "À valider", pret_a_construire: "Prêt à construire" };
const TABS = ["Discovery", "AI Workforce Architecture", "Simulation & Validation", "Build & Deploy"];

function NoSpec({ x }: { x: X }) {
  return <Note>Aucune WorkforceSpec : construisez-la dans l'onglet Discovery (découpage Data Mesh validé et EIA conçue requis).{" "}
    <button type="button" className="underline" onClick={() => x.go(0)}>Aller à Discovery</button></Note>;
}

/* ---------------------------------------------- 1. Discovery ---------------------------------------------------- */
function DiscoveryTab({ x }: { x: X }) {
  const [objs, setObjs] = useState<R[]>([]);
  const doms = ((x.spec?.domaine?.domaines ?? []) as R[]);
  const set = (n: number, k: string, v: string) => setObjs(objs.map((o, i) => (i === n ? { ...o, [k]: v } : o)));
  const payload = objs.filter((o) => (o.description ?? "").trim()).map((o) => ({
    description: o.description.trim(), ...(o.valeur_cible !== undefined && o.valeur_cible !== "" ? { valeur_cible: Number(o.valeur_cible) } : {}),
    ...(o.echeance ? { echeance: o.echeance } : {}),
  }));
  const invalid = payload.some((o: R) => o.valeur_cible !== undefined && Number.isNaN(o.valeur_cible));
  return (
    <>
      <Section title="1 · Choisir le domaine" accent="green">
        <p className="text-xs text-muted">Le domaine Unity Catalog, la découverte et le découpage Data Mesh se choisissent et se valident dans le{" "}
          <Link className="underline" to={`/transform/plans/${x.pid}`}>Transformation Center</Link>. Cette page part du découpage validé et de l'EIA conçue par AG10.</p>
        {doms.length > 0 && <DataTable rows={doms.map((d) => ({ Domaine: d.nom, Tables: (d.tables ?? []).length, Origine: d.origine ?? x.spec?.domaine?.origine }))} columns={cols(["Domaine", "Tables", "Origine"])} />}
      </Section>
      <Section title="Objectifs (facultatif)" right={<span className="text-xxs text-muted">Sans objectif saisi, les KPI découverts restent des hypothèses sans cible.</span>}>
        {(x.spec?.objectifs ?? []).length > 0 && <DataTable rows={(x.spec?.objectifs as R[]).map((o) => ({ Objectif: o.description, Origine: o.origine, Cible: o.valeur_cible ?? "—", Échéance: o.echeance || "—" }))} columns={cols(["Objectif", "Origine", "Cible", "Échéance"])} />}
        {x.owner && (
          <div className="mt-2 space-y-1">
            {objs.map((o, n) => (
              <div key={n} className="grid grid-cols-1 gap-1 md:grid-cols-3">
                <Input placeholder="Objectif (ex. augmenter le chiffre d'affaires)" value={o.description ?? ""} onChange={(e) => set(n, "description", e.target.value)} />
                <Input placeholder="Valeur cible (nombre, facultatif)" value={o.valeur_cible ?? ""} onChange={(e) => set(n, "valeur_cible", e.target.value)} />
                <Input placeholder="Échéance (AAAA-MM, facultatif)" value={o.echeance ?? ""} onChange={(e) => set(n, "echeance", e.target.value)} />
              </div>
            ))}
            <Button size="sm" variant="outline" onClick={() => setObjs([...objs, {}])}>Ajouter un objectif</Button>
            {invalid && <Note tone="warn">Valeur cible : nombre attendu.</Note>}
          </div>
        )}
        {x.owner && <div className="mt-2"><Confirm label={x.spec ? "Mettre à jour la WorkforceSpec" : "Construire la WorkforceSpec"} disabled={x.busy || invalid}
          ask="Construire la WorkforceSpec à partir de la conception AG10 (nouvelle version si les entrées changent) ?"
          onOk={() => x.act(api.post(`tc/plans/${x.pid}/workforce`, { objectifs: payload }), "WorkforceSpec enregistrée.")} /></div>}
        {x.spec && <p className="mt-1 text-xxs text-muted">Version {x.spec.version}{x.spec.parent_version ? ` (précédente : ${x.spec.parent_version})` : ""} · empreinte {x.spec.fingerprint}</p>}
      </Section>
    </>
  );
}

/* ---------------------------------------------- 2. AI Workforce Architecture ------------------------------------ */
function ArchitectureTab({ x }: { x: X }) {
  const [model, setModel] = useState(false);
  const [journal, setJournal] = useState<R[]>([]);
  if (!x.spec) return <NoSpec x={x} />;
  const s = x.spec;
  const cov = (s.couverture ?? {}) as R;
  return (
    <>
      <Section title="Employés IA" accent="purple" right={<span className="text-xxs text-muted">{(s.employes ?? []).length} employés · {(s.equipes ?? []).length} équipe(s)</span>}>
        <DataTable rows={(s.employes as R[]).map((e) => ({ Employé: e.id, Modèle: `${e.template} ${e.template_nom ?? ""}`, Rôle: e.role || "employé", Capacités: list(e.capacites), Skills: (e.skills ?? []).length, Mutualisé: e.mutualise ? "oui" : "non", Origine: e.origine }))}
          columns={cols(["Employé", "Modèle", "Rôle", "Capacités", "Skills", "Mutualisé", "Origine"])} />
      </Section>
      <Section title="Missions et livrables">
        <DataTable rows={(s.missions as R[]).map((m) => ({ Mission: m.id, Employé: m.employe, Étape: m.etape, Autonomie: m.autonomie, Approbation: m.approbation, Dépend: (m.dependances ?? []).length }))}
          columns={cols(["Mission", "Employé", "Étape", "Autonomie", "Approbation", "Dépend"])} />
        <div className="mt-2" />
        <DataTable rows={(s.livrables as R[]).map((d) => ({ Livrable: d.nom, Producteur: d.producteur, Capacité: d.capacite, Preuve: PREUVE[d.preuve] ?? d.preuve, Statut: d.statut, Consommateurs: (d.consommateurs ?? []).length }))}
          columns={cols(["Livrable", "Producteur", "Capacité", "Preuve", "Statut", "Consommateurs"])} />
        <p className="mt-1 text-xxs text-muted">Un livrable « à produire » en L0 n'est qu'un contrat : rien n'est déclaré produit tant qu'un résultat structuré n'est pas publié.</p>
      </Section>
      <Section title="Couverture RUN · TRANSFORM · GROW">
        <DataTable rows={Object.entries(cov).map(([p, c]) => ({ Pilier: p, Vérifiable: list((c as R).verifiable), "Texte seulement": list((c as R).texte_seulement), "À construire": list((c as R).a_construire) }))}
          columns={cols(["Pilier", "Vérifiable", "Texte seulement", "À construire"])} />
      </Section>
      <Section title="Business Skills" right={<span className="text-xxs text-muted">Toutes « à valider » tant qu'un humain ne les a pas validées.</span>}>
        {x.owner && (
          <div className="flex flex-wrap items-center gap-3 text-xs">
            <label className="inline-flex items-center gap-1"><input type="checkbox" checked={model} onChange={(e) => setModel(e.target.checked)} /> Générer avec le modèle (sinon brouillons déterministes)</label>
            <Confirm label="Affecter les Skills" disabled={x.busy} ask="Rechercher, réutiliser, adapter ou générer les Skills des employés ?"
              onOk={() => x.act(api.post<R>(`tc/plans/${x.pid}/workforce/skills`, { generer_avec_modele: model }).then((r) => setJournal((r.journal ?? []) as R[])), "Skills affectées (à valider).")} />
          </div>
        )}
        {journal.length > 0 && <DataTable rows={journal.map((j) => ({ Capacité: j.capacite, Domaine: j.domaine, Skill: j.skill, Décision: j.decision, Contrôles: j.test ? "réussis" : "en échec" }))} columns={cols(["Capacité", "Domaine", "Skill", "Décision", "Contrôles"])} />}
        <SkillValidation x={x} />
      </Section>
    </>
  );
}

/** Validation humaine des Skills : validée (publiée au registre, réutilisable) ou retirée (motif obligatoire). */
function SkillValidation({ x }: { x: X }) {
  const [motif, setMotif] = useState<Record<string, string>>({});
  if (!x.skills.length) return null;
  const decide = (s: R, decision: string) => x.act(api.post(`tc/plans/${x.pid}/workforce/skills/${encodeURIComponent(s.skill_id)}/decision`, { decision, motif: motif[s.skill_id] ?? "" }),
    `« ${s.nom} » : ${SKILL_STATUT[decision] ?? decision}.`);
  const counts = x.skills.reduce((a: Record<string, number>, s) => ({ ...a, [s.statut]: (a[s.statut] ?? 0) + 1 }), {});
  return (
    <div className="mt-2">
      <p className="text-xxs text-muted">{Object.entries(counts).map(([k, n]) => `${SKILL_STATUT[k] ?? k} : ${n}`).join(" · ")}. Une Skill validée est publiée au registre et réutilisée telle quelle ; une Skill retirée n'est plus injectée dans les agents.</p>
      <DataTable rows={x.skills.map((s) => ({ Skill: s.nom, Capacité: s.config?.capacite, Version: s.version, Origine: s.origine, Statut: SKILL_STATUT[s.statut] ?? s.statut, _s: s }))}
        columns={[...cols(["Skill", "Capacité", "Version", "Origine", "Statut"]), { key: "_d", label: "Décision", render: (row: R) => {
          const s = row._s as R;
          if (!x.owner || s.statut === "retire") return <span className="text-xxs text-muted">{s.statut === "retire" ? "—" : "Propriétaire uniquement"}</span>;
          return (
            <span className="inline-flex items-center gap-1">
              {s.statut === "a_valider" && <Confirm label="Valider" disabled={x.busy} ask="Valider et publier ?" onOk={() => decide(s, "valide")} />}
              <Input className="w-40" placeholder="Motif du retrait" value={motif[s.skill_id] ?? ""} onChange={(e) => setMotif({ ...motif, [s.skill_id]: e.target.value })} />
              <Confirm label="Retirer" variant="outline" disabled={x.busy || !(motif[s.skill_id] ?? "").trim()} ask="Retirer cette Skill ?" onOk={() => decide(s, "retire")} />
            </span>
          );
        } }]} />
    </div>
  );
}

/* ---------------------------------------------- 3. Simulation & Validation -------------------------------------- */
function parseSeries(text: string): { periodes: string[]; valeurs: number[] } {
  const rows = text.split(/\n/).map((l) => l.split(/[;,\t]/).map((c) => c.trim())).filter((r) => r[0]);
  return { periodes: rows.map((r) => r[0]), valeurs: rows.map((r) => Number(r[1])) };
}

function parseScenarios(text: string): R[] {
  const by: Record<string, R[]> = {};
  text.split(/\n/).map((l) => l.split(";").map((c) => c.trim())).filter((r) => r[0]).forEach(([nom, libelle, v, a]) => {
    (by[nom] = by[nom] ?? []).push({ libelle, variation_pct: Number(v), ...(a ? { a_partir_de: a } : {}) });
  });
  return Object.entries(by).map(([nom, hypotheses]) => ({ nom, hypotheses }));
}

export function Assessment({ pid }: { pid: string }) {
  const { data, error, loading } = useApi(() => api.get<R>(`tc/plans/${pid}/workforce/assessment`), [pid]);
  if (loading || error) return <Status loading={loading} error={error} />;
  const a = data as R;
  return (
    <>
      <Note tone={a.verdict === "bloque" ? "warn" : a.verdict === "pret_a_construire" ? "ok" : "info"}><b>Verdict : {VERDICT[a.verdict] ?? a.verdict}</b>. {a.regle}</Note>
      <DataTable rows={(a.portes as R[]).map((g) => ({ Porte: g.porte, Résultat: g.ok ? "franchie" : "en échec", Détail: g.detail || "—" }))} columns={cols(["Porte", "Résultat", "Détail"])} />
      <div className="mt-2" />
      <DataTable rows={(a.dimensions as R[]).map((d) => ({ Dimension: d.dimension, Valeur: d.valeur_pct === null ? "n/a" : `${d.valeur_pct} %`, Mesure: `${d.numerateur} / ${d.denominateur}`, Preuve: d.preuve, Note: d.note || "—" }))} columns={cols(["Dimension", "Valeur", "Mesure", "Preuve", "Note"])} />
    </>
  );
}

function SimulationTab({ x }: { x: X }) {
  const [q, setQ] = useState("");
  const [route, setRoute] = useState<R | null>(null);
  const [series, setSeries] = useState("");
  const [scen, setScen] = useState("");
  const [horizon, setHorizon] = useState("6");
  const [sim, setSim] = useState<R | null>(null);
  const [err, setErr] = useState("");
  const run = (p: Promise<R>, set: (r: R) => void) => { setErr(""); p.then(set).catch((e: Error) => setErr(e.message)); };
  if (!x.spec) return <NoSpec x={x} />;
  return (
    <>
      {err && <Note tone="warn">{err}</Note>}
      <Section title="2 · Valider l'architecture : Workforce Assessment" accent="orange"><Assessment pid={x.pid} /></Section>
      <Section title="Routage d'une demande (aperçu, aucun appel modèle)">
        <div className="flex gap-2"><Input placeholder="Ex. Prévois les ventes des six prochains mois" value={q} onChange={(e) => setQ(e.target.value)} />
          <Button size="sm" disabled={!q.trim()} onClick={() => run(api.post<R>(`tc/plans/${x.pid}/workforce/route`, { demande: q }), setRoute)}>Prévisualiser</Button></div>
        {route && (
          <div className="mt-2 text-xs">
            <p><b>Mode</b> : {route.mode} · <b>employés</b> : {list(route.employes) || "aucun"} · <b>capacités</b> : {list(route.capacites)}</p>
            <p><b>Vagues</b> : {(route.vagues as string[][]).map((w) => w.join(" + ")).join(" → ") || "—"}</p>
            {(route.capacites_sans_porteur ?? []).length > 0 && <Note tone="warn">Sans porteur : {list(route.capacites_sans_porteur)}</Note>}
            {(route.limites as string[]).map((l, n) => <Note key={n} tone="warn">{l}</Note>)}
          </div>
        )}
      </Section>
      <Section title="Simulation what-if" right={<span className="text-xxs text-muted">Prévoir, simuler et optimiser restent distincts.</span>}>
        <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
          <Textarea rows={6} placeholder={"Série mensuelle : AAAA-MM;valeur (une ligne par mois)"} value={series} onChange={(e) => setSeries(e.target.value)} />
          <Textarea rows={6} placeholder={"Scénarios : nom;hypothèse;variation %;à partir de AAAA-MM (facultatif)"} value={scen} onChange={(e) => setScen(e.target.value)} />
        </div>
        <div className="mt-2 flex items-center gap-2 text-xs">Horizon (mois) <Input className="w-20" value={horizon} onChange={(e) => setHorizon(e.target.value)} />
          <Button size="sm" disabled={!series.trim() || !scen.trim()} onClick={() => run(api.post<R>("tc/workforce/simulate", { ...parseSeries(series), horizon: Number(horizon), scenarios: parseScenarios(scen), objectif: "max" }), setSim)}>Simuler</Button></div>
        {sim && (
          <div className="mt-2">
            <Note tone="ai">{sim.nature}</Note>
            <p className="text-xs">Référence : méthode {sim.reference.methode} · {sim.reference.note} · total {sim.reference.total}</p>
            <DataTable rows={(sim.scenarios as R[]).map((s) => ({ Scénario: s.nom, Total: s.total, Écart: s.ecart, "Écart %": s.ecart_pct ?? "—", Hypothèses: (s.hypotheses as R[]).map((h) => `${h.libelle} (${h.variation_pct} %)`).join(" ; ") }))} columns={cols(["Scénario", "Total", "Écart", "Écart %", "Hypothèses"])} />
            {sim.choix && <p className="mt-1 text-xs"><b>Scénario retenu</b> : {sim.choix.retenu ?? "aucun"} — {sim.choix.raison} ({sim.choix.nature}, à valider)</p>}
          </div>
        )}
      </Section>
    </>
  );
}

/* ---------------------------------------------- 4. Build & Deploy ----------------------------------------------- */
function BuildTab({ x }: { x: X }) {
  const [q, setQ] = useState("");
  const [res, setRes] = useState<R | null>(null);
  const [err, setErr] = useState("");
  if (!x.spec) return <NoSpec x={x} />;
  return (
    <>
      <Section title="3 · Construire" accent="ink">
        <Assessment pid={x.pid} />
        <p className="mt-2 text-xs">La construction crée les agents et les équipes en brouillon avec les contrôles existants (AG09), dans l'onglet{" "}
          <Link className="underline" to={`/transform/plans/${x.pid}`}>Deployment du Transformation Center</Link>. La publication reste une décision d'administrateur.</p>
      </Section>
      <Section title="Essai d'exécution (calculs déterministes et réutilisation uniquement)">
        {err && <Note tone="warn">{err}</Note>}
        <div className="flex gap-2"><Input placeholder="Demande" value={q} onChange={(e) => setQ(e.target.value)} />
          <Button size="sm" disabled={!q.trim()} onClick={() => { setErr(""); api.post<R>(`tc/plans/${x.pid}/workforce/execute`, { demande: q }).then(setRes).catch((e: Error) => setErr(e.message)); }}>Exécuter</Button></div>
        <p className="mt-1 text-xxs text-muted">Avec les agents déployés, l'exécution se fait depuis HAKIM (outil workforce_executer). Aucune action réelle n'est déclenchée.</p>
        {res && (
          <div className="mt-2">
            <p className="text-xs"><b>Statut</b> : {res.statut} · calculs {res.compteurs.calculs} · réutilisations {res.compteurs.reutilisations} · en attente {res.compteurs.en_attente} · non exécutés {res.compteurs.non_executes}</p>
            <DataTable rows={(res.etapes as R[]).map((s) => ({ Vague: s.vague, Employé: s.employe, Livrable: s.livrable, Statut: s.statut, Preuve: s.preuve ? PREUVE[s.preuve] ?? s.preuve : "—", Raison: s.raison || "—" }))} columns={cols(["Vague", "Employé", "Livrable", "Statut", "Preuve", "Raison"])} />
          </div>
        )}
      </Section>
    </>
  );
}

/* ---------------------------------------------- Page ------------------------------------------------------------ */
export function AiWorkforce() {
  const { id = "" } = useParams();
  const pid = encodeURIComponent(id);
  const plan = useApi(() => api.get<R>(`tc/plans/${pid}`), [pid]);
  const wf = useApi(() => api.get<R>(`tc/plans/${pid}/workforce`), [pid]);
  usePageContext({ page: "AI Workforce", ressource: plan.data?.plan?.name }, ["Quels employés mobiliser pour prévoir les ventes ?", "L'AI Workforce est-elle prête à construire ?"]);
  const [tab, setTab] = useState(0);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const act = (p: Promise<unknown>, okMsg: string) => {
    setBusy(true); setErr(""); setMsg("");
    p.then(() => { setMsg(okMsg); wf.reload(); }).catch((e: Error) => setErr(e.message)).finally(() => setBusy(false));
  };
  const v = plan.data as R | null;
  const x: X = { pid, owner: !!v?.proprietaire, spec: (wf.data?.workforce as R) ?? null, skills: (wf.data?.skills as R[]) ?? [], act, busy, go: setTab };
  const Body = [DiscoveryTab, ArchitectureTab, SimulationTab, BuildTab][tab];
  return (
    <div>
      <PageHeader crumbs={[{ label: "Accueil", to: "/" }, { label: "TRANSFORM" }, { label: "Transformation Center", to: "/transform/plans" }, { label: v?.plan?.name ?? id, to: `/transform/plans/${pid}` }, { label: "AI Workforce" }]}
        title="AI Workforce" subtitle="Choisir le domaine, valider l'architecture, construire. HAKIM orchestre ; rien n'est créé ni exécuté sans votre validation."
        actions={<div className="flex gap-1">{["Choisir le domaine", "Valider l'architecture", "Construire"].map((l, n) => <Button key={n} size="sm" variant={tab === [0, 2, 3][n] ? undefined : "outline"} onClick={() => setTab([0, 2, 3][n])}>{n + 1} · {l}</Button>)}</div>} />
      <Status loading={plan.loading || wf.loading} error={plan.error || wf.error} />
      {msg && <Note tone="ok">{msg}</Note>}
      {err && <Note tone="warn">{err}</Note>}
      {v && !x.owner && <Note>Plan de {v.plan?.owner} : consultation seule.</Note>}
      {(wf.data?.ecarts ?? []).length > 0 && <Note tone="warn">Écarts de contrat : {list(wf.data?.ecarts)}</Note>}
      <div className="mt-2 flex flex-wrap gap-1 border-b border-hair">
        {TABS.map((t, n) => <button key={n} type="button" onClick={() => setTab(n)} className={`rounded-t-md px-3 py-1.5 text-xs ${tab === n ? "border border-b-0 border-hair bg-white font-semibold" : "text-muted"}`}>{n + 1} · {t}</button>)}
      </div>
      <div className="mt-2">{v && <Body x={x} />}</div>
    </div>
  );
}
