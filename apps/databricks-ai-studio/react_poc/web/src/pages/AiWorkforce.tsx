/** EIA Factory L04 + MIG07 : Autonomous AI Workforce d'un plan, en quatre onglets (Discovery, AI Workforce Architecture,
 *  Simulation & Validation, Build & Deploy). MIG07 : organigramme dynamique, fiche AI Employee (fiche de poste, template,
 *  expertise, autonomie, objectifs, missions, livrables, outils, KPI, gouvernance), objectifs mesurables validés par un
 *  humain, versions de la WorkforceSpec et autopilote HAKIM (route tick). Toutes les règles restent dans le Core
 *  (routes /api/tc/.../workforce et /api/tc/autopilot/tick) ; aucune valeur n'est calculée ici. */
/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { DataTable, Note, PageHeader, Section, Status, useApi } from "@/components/common/kit";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/input";
import { api } from "@/lib/api";
import { usePageContext } from "@/lib/store";
import { Confirm } from "@/pages/TransformationPlan";

type R = Record<string, any>;
type X = { pid: string; owner: boolean; spec: R | null; skills: R[]; act: (p: Promise<unknown>, ok: string) => void; busy: boolean; go: (n: number) => void; prelude?: ReactNode };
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
      {x.prelude}
      <Section title={x.prelude ? "Domaines découpés par AG10" : "1 · Choisir le domaine"} accent="green">
        {!x.prelude && <p className="text-xs text-muted">Le domaine Unity Catalog, la découverte et le découpage Data Mesh se choisissent et se valident dans le{" "}
          <Link className="underline" to={`/transform/plans/${x.pid}`}>Transformation Center</Link>. Cette page part du découpage validé et de l'EIA conçue par AG10.</p>}
        {x.prelude && doms.length === 0 && <p className="text-xs text-muted">Les domaines apparaissent après la construction de la WorkforceSpec.</p>}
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
const SEC: Record<string, string> = { donnees: "Données", connaissances: "Connaissances", semantique: "Sémantique / KPI", regles: "Règles",
  processus: "Processus", experience: "Expérience", objectifs: "Objectifs", contraintes: "Contraintes" };
const KSTAT: Record<string, string> = { confirme: "Confirmé", hypothese: "Hypothèse", valide_expert: "Validé par un expert", rejete: "Rejeté" };
const OSTAT: Record<string, string> = { a_valider: "À valider", valide: "Validé" };

/** Organigramme dynamique : HAKIM, puis chaque équipe (AI Manager et AI Employees) ; un clic ouvre la fiche. */
function OrgChart({ s, sel, onSel }: { s: R; sel: string; onSel: (id: string) => void }) {
  const emps: Record<string, R> = Object.fromEntries((s.employes as R[]).map((e) => [e.id, e]));
  const teams = (s.equipes ?? []) as R[];
  const placed = new Set(teams.flatMap((t) => [t.manager, ...(t.membres ?? [])]));
  const others = (s.employes as R[]).filter((e) => !placed.has(e.id)).map((e) => e.id as string);
  const chip = (id: string) => {
    const e = emps[id];
    if (!e) return null;
    const f = (e.fiche_poste ?? {}) as R;
    return (
      <button key={id} type="button" onClick={() => onSel(id)}
        className={`min-w-[10rem] rounded-md border px-2 py-1 text-left text-xs ${sel === id ? "border-ink bg-ink/5" : "border-hair bg-white"}`}>
        <div className="font-semibold">{f.intitule ?? e.role_metier ?? id}</div>
        <div className="text-xxs text-muted">{f.role ?? (e.role === "manager" ? "AI Manager" : "AI Employee")} · {e.template} · {(e.missions ?? []).length} mission(s)</div>
      </button>
    );
  };
  return (
    <div className="space-y-3">
      <div className="text-center"><span className="rounded-md border border-ink px-3 py-1 text-xs font-semibold">HAKIM · Enterprise Autopilot</span></div>
      {teams.map((t) => (
        <div key={t.id} className="rounded-md border border-hair p-2">
          <div className="mb-1 text-xxs text-muted">{t.nom} · domaine {t.domaine}</div>
          <div className="flex justify-center">{chip(t.manager)}</div>
          <div className="mt-2 flex flex-wrap justify-center gap-2">{(t.membres ?? []).map((m: string) => chip(m))}</div>
        </div>
      ))}
      {others.length > 0 && <div className="rounded-md border border-dashed border-hair p-2"><div className="mb-1 text-xxs text-muted">Hors équipe</div>
        <div className="flex flex-wrap gap-2">{others.map((m) => chip(m))}</div></div>}
    </div>
  );
}

/** Fiche AI Employee : calculée par le Core (GET .../workforce/employees/{id}), aucune valeur dérivée ici. */
function EmployeeCard({ pid, eid, onClose }: { pid: string; eid: string; onClose: () => void }) {
  const { data, error, loading } = useApi(() => api.get<R>(`tc/plans/${pid}/workforce/employees/${encodeURIComponent(eid)}`), [pid, eid]);
  const d = data as R | null;
  const f = (d?.fiche_poste ?? {}) as R;
  const ex = (d?.expertise ?? {}) as R;
  const au = (d?.autonomie ?? {}) as R;
  const e = (d?.employe ?? {}) as R;
  const h = (t: string) => <h4 className="mt-3 text-xs font-semibold">{t}</h4>;
  return (
    <Section title={`Fiche AI Employee · ${f.intitule ?? eid}`} accent="green" right={<Button size="sm" variant="outline" onClick={onClose}>Fermer</Button>}>
      <Status loading={loading} error={error} />
      {d && (
        <>
          <div className="grid gap-3 text-xs md:grid-cols-2">
            <div><b>Fiche de poste</b><p>{f.role} · manager : {f.manager || "—"}</p><p>Responsabilités : {list(f.responsabilites) || "—"}</p>
              <p>Périmètre : {list(f.perimetre) || "—"} · données : {(f.donnees ?? []).length} table(s)</p></div>
            <div><b>Agent Template</b><p>{e.template} · {e.template_nom} (statut {e.statut_template})</p><p>Capacités : {list(e.capacites)}</p>
              <p>Outils : {list(e.outils) || "—"}</p><p>KPI : {list(e.kpi) || "—"}</p></div>
          </div>
          {h(`Business Expertise · ${ex.maitrise ? "maîtrisée" : "incomplète"}`)}
          <DataTable rows={Object.entries(ex.couverture ?? {}).map(([k, n]) => ({ Section: SEC[k] ?? k, Éléments: n }))} columns={cols(["Section", "Éléments"])} />
          <p className="text-xxs text-muted">{Object.entries(ex.statuts ?? {}).map(([k, n]) => `${KSTAT[k] ?? k} : ${n}`).join(" · ")}</p>
          {(ex.lacunes ?? []).length > 0 && <Note tone="warn">À compléter par un expert : {(ex.lacunes as R[]).slice(0, 5).map((q) => q.question).join(" ; ")}</Note>}
          {h("Business Autonomy")}
          <p className="text-xs">Déclencheurs : {list(au.declencheurs) || "—"} · missions récurrentes {(au.missions_recurrentes ?? []).length} · événementielles {(au.missions_evenementielles ?? []).length}</p>
          <p className="text-xs">N4 préautorisé : {list(au.permissions?.n4) || "aucun"} · N5 : {au.n5} · escalade : {au.escalade}</p>
          <p className="text-xxs text-muted">Validation humaine : {au.validation_humaine}. Limites : {Object.entries(au.limites ?? {}).map(([k, v]) => `${k} ${v}`).join(", ")}</p>
          {h("Objectifs")}
          <DataTable rows={((d.objectifs ?? []) as R[]).map((o) => ({ Objectif: o.description || o.id, KPI: o.kpi_ref || "—", Statut: OSTAT[o.statut] ?? o.statut, Origine: o.origine }))} columns={cols(["Objectif", "KPI", "Statut", "Origine"])} />
          {h("Missions")}
          <DataTable rows={((d.missions ?? []) as R[]).map((m) => ({ Mission: m.id, Étape: m.etape, Déclencheur: m.declencheur, Autonomie: m.autonomie, Approbation: m.approbation }))} columns={cols(["Mission", "Étape", "Déclencheur", "Autonomie", "Approbation"])} />
          {h("Livrables")}
          <DataTable rows={((d.livrables ?? []) as R[]).map((l) => ({ Livrable: l.nom, Capacité: l.capacite, "Preuve cible": PREUVE[l.preuve_cible] ?? l.preuve_cible, Statut: l.statut }))} columns={cols(["Livrable", "Capacité", "Preuve cible", "Statut"])} />
          {h("Gouvernance")}
          <p className="text-xs">Déployable : {e.gouvernance?.deployable ? "oui" : "non"}{e.gouvernance?.raison ? ` (${e.gouvernance.raison})` : ""}</p>
          <p className="text-xxs text-muted">Historique d'activité : livrables publiés par l'autopilote (onglet Build &amp; Deploy) ; pas encore de vue par employé.</p>
        </>
      )}
    </Section>
  );
}

/** Objectif mesurable saisi par un humain (aucune cible proposée par l'interface), puis validé avant pilotage. */
function ObjectivesPanel({ x }: { x: X }) {
  const empty = { description: "", kpi_ref: "", variation_cible_pct: "", reference_debut: "", reference_fin: "", cible_debut: "", cible_fin: "", kpi_dimensions: "" };
  const [o, setO] = useState<R>(empty);
  const objs = ((x.spec?.objectifs ?? []) as R[]).filter((y) => y.origine === "saisi");
  const pct = Number(o.variation_cible_pct);
  const ok = o.kpi_ref.trim() && o.variation_cible_pct !== "" && !Number.isNaN(pct) && o.reference_debut && o.reference_fin && o.cible_debut && o.cible_fin;
  const field = (k: string, ph: string) => <Input placeholder={ph} value={o[k]} onChange={(e) => setO({ ...o, [k]: e.target.value })} />;
  return (
    <Section title="Business Objectives" right={<span className="text-xxs text-muted">Cible saisie par un humain ; pilotée seulement après validation.</span>}>
      {objs.length > 0 && <DataTable rows={objs.map((y) => ({ Objectif: y.description || y.id, KPI: y.kpi_ref, "Cible %": y.variation_cible_pct ?? "—", Période: y.cible_debut ? `${y.cible_debut} → ${y.cible_fin}` : "—",
        Statut: OSTAT[y.statut] ?? y.statut, "Validé par": y.valide_par || "—", _id: y.id, _st: y.statut }))}
        columns={[...cols(["Objectif", "KPI", "Cible %", "Période", "Statut", "Validé par"]), { key: "Action", label: "Action",
          render: (r: R) => (x.owner && r._st !== "valide" ? <Button size="sm" variant="outline" disabled={x.busy}
            onClick={() => x.act(api.post(`tc/plans/${x.pid}/workforce/objectives/${encodeURIComponent(r._id)}/validate`, {}), "Objectif validé.")}>Valider</Button> : "—") }]} />}
      {x.owner && (
        <div className="mt-2 grid grid-cols-1 gap-1 md:grid-cols-4">
          {field("description", "Objectif (ex. CA des commandes +15 %)")}{field("kpi_ref", "KPI (ex. ca_ht)")}{field("variation_cible_pct", "Variation cible en %")}
          {field("kpi_dimensions", "KPI de déclinaison (ex. ca_ht_region)")}{field("reference_debut", "Référence début AAAA-MM")}{field("reference_fin", "Référence fin AAAA-MM")}
          {field("cible_debut", "Période cible début AAAA-MM")}{field("cible_fin", "Période cible fin AAAA-MM")}
          <div className="md:col-span-4"><Confirm label="Ajouter l'objectif" disabled={x.busy || !ok}
            ask="Décomposer l'objectif en missions dans une nouvelle version en préparation (à activer dans Build & Deploy) ?"
            onOk={() => { x.act(api.post(`tc/plans/${x.pid}/workforce/objectives`, { objectif: { ...o, variation_cible_pct: pct,
              kpi_dimensions: String(o.kpi_dimensions).split(",").map((k) => k.trim()).filter(Boolean) } }), "Objectif ajouté à la version en préparation."); setO(empty); }} /></div>
        </div>
      )}
      <p className="mt-1 text-xxs text-muted">L'objectif est une cible métier, pas un résultat acquis. Un objectif ajouté apparaît ici après activation de sa version.</p>
    </Section>
  );
}

function ArchitectureTab({ x }: { x: X }) {
  const [model, setModel] = useState(false);
  const [journal, setJournal] = useState<R[]>([]);
  const [sel, setSel] = useState("");
  if (!x.spec) return <NoSpec x={x} />;
  const s = x.spec;
  const cov = (s.couverture ?? {}) as R;
  return (
    <>
      <Section title="AI Workforce · organigramme" accent="purple" right={<span className="text-xxs text-muted">{(s.employes ?? []).length} AI Employees · {(s.equipes ?? []).length} équipe(s) · spec {s.spec_version} v{s.version} ({s.statut})</span>}>
        <OrgChart s={s} sel={sel} onSel={setSel} />
      </Section>
      {sel && <EmployeeCard pid={x.pid} eid={sel} onClose={() => setSel("")} />}
      <ObjectivesPanel x={x} />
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
function VersionsPanel({ x }: { x: X }) {
  const v = useApi(() => api.get<R>(`tc/plans/${x.pid}/workforce/versions`), [x.pid, x.spec?.version, x.spec?.statut]);
  const d = v.data as R | null;
  const go = (path: string, okMsg: string) => x.act(api.post(`tc/plans/${x.pid}/workforce/${path}`, {}).then(() => v.reload()), okMsg);
  return (
    <Section title="Versions de la WorkforceSpec" right={<span className="text-xxs text-muted">Seule la version active est pilotée ; retour arrière toujours possible.</span>}>
      <Status loading={v.loading} error={v.error} />
      {d && <p className="text-xs">Active : {d.active ? `${d.active.spec_version} v${d.active.version}` : "—"} · en préparation : {d.preparation ? `${d.preparation.spec_version} v${d.preparation.version}` : "aucune"}</p>}
      {d && (d.historique ?? []).length > 0 && <DataTable rows={(d.historique as R[]).map((h) => ({ Version: `${h.spec_version} v${h.version}`, Archivée: h.archive_le, Par: h.par, Motif: h.motif }))} columns={cols(["Version", "Archivée", "Par", "Motif"])} />}
      {x.owner && (
        <div className="mt-2 flex flex-wrap gap-2">
          <Confirm label="Migrer vers 2.0" disabled={x.busy || x.spec?.spec_version === "2.0"} ask="Migrer la WorkforceSpec 1.x vers 2.0 (la 1.x est archivée, réversible) ?" onOk={() => go("migrate", "Migration effectuée.")} />
          <Confirm label="Activer" disabled={x.busy || (!d?.preparation && x.spec?.statut === "active")} ask="Activer cette version (contrôle de conformité, l'ancienne est archivée) ?" onOk={() => go("activate", "Version activée.")} />
          <Confirm label="Retour arrière" disabled={x.busy || !(d?.historique ?? []).length} ask="Restaurer la version archivée précédente ?" onOk={() => go("rollback", "Version précédente restaurée.")} />
        </div>
      )}
    </Section>
  );
}

const APSTAT: Record<string, string> = { ecart_traite: "Écart détecté et traité", sous_controle: "Sous contrôle", projection_incomplete: "Projection incomplète",
  deja_traite: "Déjà traité sur ce créneau", ignore: "Ignoré (objectif non validé)", erreur_technique: "Erreur technique", arrete_par_garde_fou: "Arrêté par un garde-fou" };

/** Autopilote HAKIM : même route que le job planifié (POST /api/tc/autopilot/tick). */
function AutopilotPanel({ x }: { x: X }) {
  const [job, setJob] = useState("");
  const [res, setRes] = useState<R | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const run = () => {
    setBusy(true); setErr("");
    api.post<R>("tc/autopilot/tick", { plan_ids: [decodeURIComponent(x.pid)], ...(job.trim() ? { job_id: Number(job) } : {}) })
      .then(setRes).catch((e: Error) => setErr(e.message)).finally(() => setBusy(false));
  };
  return (
    <Section title="HAKIM · Enterprise Autopilot" accent="purple" right={<span className="text-xxs text-muted">CAPTER → COMPRENDRE → PRÉDIRE → ARBITRER → DÉCIDER → EXÉCUTER → APPRENDRE</span>}>
      <p className="text-xs">Déclenchement manuel du cycle : objectifs validés de la version active uniquement ; une action N3 attend votre décision dans le Decision Center. Aucune surveillance planifiée n'est active tant qu'un job planifié n'est pas autorisé par l'administrateur (voir le module HAKIM Autopilot).</p>
      {err && <Note tone="warn">{err}</Note>}
      {x.owner && <div className="mt-2 flex gap-2"><Input placeholder="Job autorisé à proposer en N3 (identifiant, facultatif)" value={job} onChange={(e) => setJob(e.target.value)} />
        <Button size="sm" disabled={busy || (job.trim() !== "" && Number.isNaN(Number(job)))} onClick={run}>Déclencher</Button></div>}
      {res && ((res.resultats ?? []) as R[]).map((r) => (
        <div key={r.objectif} className="mt-3">
          <p className="text-xs"><b>{r.objectif}</b> : {APSTAT[r.statut] ?? r.statut}{r.raison ? ` (${r.raison})` : ""}{r.erreur ? ` · ${r.erreur}` : ""}</p>
          {r.mesure && <p className="text-xs">Cible {r.mesure.cible} · réel {r.mesure.reel?.valeur} (données) · projection {r.mesure.projection?.valeur} (réel + prévision) · écart {r.mesure.ecart} ({r.mesure.ecart_pct} %)</p>}
          {(r.etapes ?? []).length > 0 && <DataTable rows={(r.etapes as R[]).map((s) => ({ Étape: s.etape ?? "—", Capacité: s.capacite, Employé: s.employe ?? "—", Preuve: s.preuve ? PREUVE[s.preuve] ?? s.preuve : "—", Version: s.version ?? "—", Statut: s.statut }))}
            columns={cols(["Étape", "Capacité", "Employé", "Preuve", "Version", "Statut"])} />}
          {(r.actions ?? []).length > 0 && <DataTable rows={(r.actions as R[]).map((a) => ({ Action: a.action_id, Niveau: a.niveau, Statut: a.statut, Décision: a.decision_id ?? "—" }))} columns={cols(["Action", "Niveau", "Statut", "Décision"])} />}
          {(r.suivi ?? []).length > 0 && <DataTable rows={(r.suivi as R[]).map((f) => ({ Action: f.action_id, Statut: f.statut, Preuve: f.preuve ? PREUVE[f.preuve] ?? f.preuve : "—", Vérification: f.verification?.etat ?? "—" }))} columns={cols(["Action", "Statut", "Preuve", "Vérification"])} />}
          {r.synthese && <p className="text-xxs text-muted">Synthèse publiée : {r.synthese} · collaborateurs : {list(r.collaborateurs)}</p>}
        </div>
      ))}
    </Section>
  );
}

/** LOT05 : parcours MANAGE guidé (KPI → cible → validation → surveillance → écarts → décision → suivi),
 *  états lus dans la WorkforceSpec ; réutilise Business Objectives et Autopilot. */
function ManageTab({ x }: { x: X }) {
  if (!x.spec) return <NoSpec x={x} />;
  const objs = ((x.spec.objectifs ?? []) as R[]).filter((o) => o.origine === "saisi");
  const val = objs.filter((o) => o.statut === "valide").length;
  const active = x.spec.statut === "active";
  const steps: [string, boolean][] = [
    ["Choisir le KPI principal (ci-dessus)", true], ["Définir une cible", objs.length > 0], ["Valider l'objectif", val > 0],
    ["Surveiller (Autopilot)", val > 0 && active], ["Décider et suivre (Décisions, Actions)", val > 0 && active]];
  return (
    <>
      <Section title="Piloter : parcours guidé" accent="green">
        <ol className="grid grid-cols-1 gap-1 text-xxs md:grid-cols-5">
          {steps.map(([t, ok], i) => <li key={t} className={`rounded-md border p-2 ${ok ? "border-brand-green" : "border-hair text-muted"}`}><b>{i + 1} · {t}</b><span className="block">{ok ? "possible" : "étape précédente à faire"}</span></li>)}
        </ol>
        {!active && <p className="mt-1 text-xxs text-muted">La surveillance porte sur la version active : activez d'abord la version (BUILD · Mise en service).</p>}
      </Section>
      <ObjectivesPanel x={x} />
      <AutopilotPanel x={x} />
    </>
  );
}

function BuildTab({ x }: { x: X }) {
  const [q, setQ] = useState("");
  const [res, setRes] = useState<R | null>(null);
  const [err, setErr] = useState("");
  if (!x.spec) return <NoSpec x={x} />;
  return (
    <>
      <Section title="3 · Construire" accent="ink">
        <Assessment pid={x.pid} />
        {x.prelude ? (
          /* Recette UX : dans un Workspace, ne jamais renvoyer vers le plan technique (contexte perdu). */
          <p className="mt-2 text-xs">La construction crée les AI Employees et les AI Teams en brouillon (bouton « Construire les AI Employees » de l'EIA Factory du Workspace, au-dessus). La publication reste une décision d'administrateur : voir « Mise en service ».</p>
        ) : (
          <p className="mt-2 text-xs">La construction crée les agents et les équipes en brouillon avec les contrôles existants (AG09), dans l'onglet{" "}
            <Link className="underline" to={`/transform/plans/${x.pid}`}>Deployment du Transformation Center</Link>. La publication reste une décision d'administrateur.</p>
        )}
      </Section>
      <VersionsPanel x={x} />
      <AutopilotPanel x={x} />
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
  return <AiWorkforceView planId={id} />;
}

/** C03-C04 : même vue, intégrable dans un Workspace (planId = plan technique du Workspace, jamais affiché comme plan ;
 *  prelude = étapes Discovery / architecture du Workspace, à la place du lien vers le Transformation Center). */
export function AiWorkforceView({ planId, prelude, embedded = false, onChanged, initialTab = 0 }: { planId: string; prelude?: ReactNode; embedded?: boolean; onChanged?: () => void; initialTab?: number }) {
  const id = planId;
  const pid = encodeURIComponent(id);
  const plan = useApi(() => api.get<R>(`tc/plans/${pid}`), [pid]);
  const wf = useApi(() => api.get<R>(`tc/plans/${pid}/workforce`), [pid]);
  usePageContext({ page: "AI Workforce", ressource: embedded ? undefined : plan.data?.plan?.name }, ["Quels AI Employees mobiliser pour cette mission ?", "L'AI Workforce est-elle prête à construire ?"]);
  const [tab, setTab] = useState(initialTab);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const act = (p: Promise<unknown>, okMsg: string) => {
    setBusy(true); setErr(""); setMsg("");
    p.then(() => { setMsg(okMsg); wf.reload(); onChanged?.(); }).catch((e: Error) => setErr(e.message)).finally(() => setBusy(false));
  };
  const v = plan.data as R | null;
  const x: X = { pid, owner: !!v?.proprietaire, spec: (wf.data?.workforce as R) ?? null, skills: (wf.data?.skills as R[]) ?? [], act, busy, go: setTab, prelude };
  const Body = [DiscoveryTab, ArchitectureTab, SimulationTab, BuildTab, ManageTab][tab] ?? BuildTab;
  return (
    <div>
      {!embedded && <PageHeader crumbs={[{ label: "Accueil", to: "/" }, { label: "TRANSFORM" }, { label: "Transformation Center", to: "/transform/plans" }, { label: v?.plan?.name ?? id, to: `/transform/plans/${pid}` }, { label: "AI Workforce" }]}
        title="AI Workforce" subtitle="Choisir le domaine, valider l'architecture, construire. HAKIM orchestre ; rien n'est créé ni exécuté sans votre validation."
        actions={<div className="flex gap-1">{["Choisir le domaine", "Valider l'architecture", "Construire"].map((l, n) => <Button key={n} size="sm" variant={tab === [0, 2, 3][n] ? undefined : "outline"} onClick={() => setTab([0, 2, 3][n])}>{n + 1} · {l}</Button>)}</div>} />}
      <Status loading={plan.loading || wf.loading} error={plan.error || wf.error} />
      {msg && <Note tone="ok">{msg}</Note>}
      {err && <Note tone="warn">{err}</Note>}
      {v && !x.owner && <Note>Propriétaire : {v.plan?.owner} — consultation seule.</Note>}
      {(wf.data?.ecarts ?? []).length > 0 && <Note tone="warn">Écarts de contrat : {list(wf.data?.ecarts)}</Note>}
      <div className="mt-2 flex flex-wrap gap-1 border-b border-hair">
        {TABS.map((t, n) => <button key={n} type="button" onClick={() => setTab(n)} className={`rounded-t-md px-3 py-1.5 text-xs ${tab === n ? "border border-b-0 border-hair bg-white font-semibold" : "text-muted"}`}>{n + 1} · {t}</button>)}
      </div>
      <div className="mt-2">{v && <Body x={x} />}</div>
    </div>
  );
}
