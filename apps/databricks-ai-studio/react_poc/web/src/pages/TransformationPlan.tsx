/** Lot 3 : Transformation Center d'un plan, en quatre onglets (Data Discovery, Data Mesh Architecture,
 *  EIA Architecture, Deployment). HAKIM propose, le propriétaire décide ici ; toute écriture est confirmée. */
/* eslint-disable @typescript-eslint/no-explicit-any */
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { DataTable, Note, PageHeader, Section, Status, useApi } from "@/components/common/kit";
import { SmartArtBlock } from "@/components/hakim/HakimVisual";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/input";
import { api, type SmartArt } from "@/lib/api";
import { usePageContext } from "@/lib/store";

type R = Record<string, any>;
export const SEL = "rounded-md border border-hair px-2 py-1 text-xs";
const GATE: Record<string, string> = { a_soumettre: "À soumettre", en_attente: "En attente", validee: "Validée", refusee: "Refusée", variante: "Variante demandée", executee: "Validée", cloturee: "Clôturée" };
const PASSED = ["validee", "executee", "cloturee"];

export type Ctx = { v: R; pid: string; owner: boolean; act: (p: Promise<unknown>, ok: string) => void; busy: boolean };

/** Bouton à confirmation explicite (deux clics) pour les écritures qui engagent le plan. */
export function Confirm({ label, ask, onOk, disabled, variant }: { label: string; ask: string; onOk: () => void; disabled?: boolean; variant?: "outline" | "ghost" }) {
  const [c, setC] = useState(false);
  if (!c) return <Button size="sm" variant={variant} disabled={disabled} onClick={() => setC(true)}>{label}</Button>;
  return (
    <span className="inline-flex items-center gap-2 text-xs">
      {ask}
      <Button size="sm" onClick={() => { setC(false); onOk(); }}>Confirmer</Button>
      <Button size="sm" variant="ghost" onClick={() => setC(false)}>Annuler</Button>
    </span>
  );
}

export function Art({ sa }: { sa?: SmartArt | null }) {
  return sa && sa.elements.length ? <div className="my-2"><SmartArtBlock sa={sa} /></div> : null;
}

/** F72 : bandeau d'un onglet (cycle, agents, provenance) et ses portes de validation (Decision Center). */
function TabHeader({ tab, x, prov }: { tab: R; x: Ctx; prov?: R | null }) {
  return (
    <div className="mb-2">
      <p className="text-xxs text-muted">Étape du cycle : {tab.cycle} · agents : {(tab.agents ?? []).join(", ")} · résultat : {tab.resultat}{prov ? ` · provenance : ${prov.nature}` : ""}</p>
      {(tab.portes ?? []).map((p: R) => (
        <div key={p.vr} className="mt-1 flex items-center gap-2 rounded-md border border-hair px-2 py-1.5 text-xs">
          <span className="flex-1"><b>Porte {p.vr} — {p.titre}</b> · {GATE[p.statut] ?? p.statut}{p.second_regard ? " · second regard" : ""}
            {["en_attente", "variante"].includes(p.statut) && <span className="text-muted"> · décision dans le <Link className="underline" to="/run/decisions">Decision Center</Link></span>}
            {!p.soumission_possible && !PASSED.includes(p.statut) && !["en_attente", "variante"].includes(p.statut) && <span className="text-muted"> · soumission impossible : {p.raison}</span>}
          </span>
          {x.owner && p.soumission_possible && <Confirm label="Soumettre" ask={`Soumettre la porte ${p.vr} au Decision Center ?`} onOk={() => x.act(api.post(`tc/plans/${x.pid}/gates/${p.vr}`), `Porte ${p.vr} soumise au Decision Center.`)} />}
        </div>
      ))}
    </div>
  );
}

/** F72 : éléments d'une étape (objectifs, domaines, cible, vagues), preuves et décisions du propriétaire. */
export function Items({ x, kinds, empty }: { x: Ctx; kinds: string[]; empty: string }) {
  const [notes, setNotes] = useState<Record<string, string>>({});
  const ref = x.v.ref;
  const all = (x.v.items as R[]).filter((i) => kinds.includes(i.item_type));
  if (!all.length) return <p className="text-xs text-muted">{empty}</p>;
  const decide = (i: R, status: string) => x.act(api.post(`tc/plans/${x.pid}/items/${encodeURIComponent(i.item_id)}/decide`, { status, note: notes[i.item_id] ?? "" }), `« ${i.name} » : ${ref.statuts[status]}.`);
  return (
    <>
      {kinds.map((k) => {
        const g = all.filter((i) => i.item_type === k);
        if (!g.length) return null;
        const todo = g.filter((i) => i.status === "propose").map((i) => i.item_id);
        return (
          <div key={k} className="mt-2">
            <div className="flex items-center gap-2"><b className="flex-1 text-xs">{g.length > 1 ? ref.pluriels[k] : ref.types[k]} ({g.length})</b>
              {x.owner && todo.length > 1 && <Confirm label={`Tout valider (${todo.length})`} ask={`Valider ${todo.length} élément(s) ?`} onOk={() => x.act(api.post(`tc/plans/${x.pid}/items/decide-many`, { ids: todo, status: "valide" }), `${todo.length} élément(s) validé(s).`)} />}</div>
            {g.map((i) => {
              const pl = i.payload ?? {};
              const det = [pl.processus && `Processus : ${pl.processus}`, pl.objectif && `Objectif : ${pl.objectif}`, pl.cas_usage?.length && `Cas d'usage servis : ${pl.cas_usage.join(", ")}`,
                pl.mode && `Mode : ${ref.modes[pl.mode] ?? pl.mode}${pl.existant ? ` — ${pl.existant_nom || pl.existant}` : ""}`, pl.membres?.length && `Membres : ${pl.membres.join(", ")}`,
                pl.outils?.length && `Outils : ${pl.outils.join(", ")}`, pl.ordre && `Ordre : ${pl.ordre}`, pl.valeur && `Valeur : ${pl.valeur}`, pl.effort && `Effort : ${pl.effort}`].filter(Boolean);
              return (
                <div key={i.item_id} className="mt-1 rounded-md border border-hair px-2 py-1.5 text-xs">
                  <div className="flex items-start gap-2">
                    <div className="flex-1">
                      <b>{i.name}</b>{pl.domaine ? ` — domaine : ${pl.domaine}` : ""} <span className="text-muted">· {ref.statuts[i.status]}</span>
                      {pl.description && <p>{pl.description}</p>}
                      {i.evidence?.tables?.length > 0 && <p className="text-xxs text-muted">Preuves : {i.evidence.tables.join(", ")}</p>}
                      {pl.hypotheses?.length > 0 && <p className="text-xxs text-muted">Hypothèses à vérifier : {pl.hypotheses.join(" ; ")}</p>}
                      {det.length > 0 && <p className="text-xxs text-muted">{det.join(" | ")}</p>}
                      {pl.gain_attendu && <p>Gain attendu : {pl.gain_attendu}</p>}
                      {pl.justification && <p>Justification : {pl.justification}</p>}
                      {[["Dépendances", pl.dependances], ["Prérequis", pl.prerequis], ["Risques", pl.risques], ["Limites", pl.limites]].map(([l, a]) => a?.length ? <p key={l} className="text-xxs text-muted">{l} : {a.join(" ; ")}</p> : null)}
                      {pl.realisation && <p className="text-xxs text-muted">Réalisation liée : {pl.realisation.objet_nom} ({pl.realisation.objet_id})</p>}
                      {i.status !== "propose" && <p className="text-xxs text-muted">Décision : {i.decided_by} le {String(i.decided_at ?? "")}{i.decision_note ? ` — ${i.decision_note}` : ""}</p>}
                    </div>
                    {x.owner && (
                      <div className="flex w-56 flex-col gap-1">
                        <Input className="h-7" placeholder="Note de décision (facultative)" value={notes[i.item_id] ?? ""} onChange={(e) => setNotes({ ...notes, [i.item_id]: e.target.value })} />
                        {i.status === "propose" ? (
                          <div className="flex gap-1"><Button size="sm" disabled={x.busy} onClick={() => decide(i, "valide")}>Valider</Button><Button size="sm" variant="outline" disabled={x.busy} onClick={() => decide(i, "rejete")}>Rejeter</Button></div>
                        ) : <Button size="sm" variant="outline" disabled={x.busy} onClick={() => decide(i, "propose")}>Rouvrir</Button>}
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        );
      })}
    </>
  );
}

/* ---------------------------------------------- 1. Data Discovery ---------------------------------------------- */
function Cadrage({ x }: { x: Ctx }) {
  const [f, setF] = useState<Record<string, string>>(() => ({ ...Object.fromEntries(Object.keys(x.v.ref.contexte).map((k) => [k, String(x.v.plan.context?.[k] ?? "")])) }));
  return (
    <Section title="Cadrage" accent="ink">
      <div className="grid gap-2 text-xs md:grid-cols-2">
        {Object.entries(x.v.ref.contexte as Record<string, string>).map(([k, label]) => (
          <label key={k}>{label}<Textarea disabled={!x.owner} value={f[k] ?? ""} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></label>
        ))}
      </div>
      {x.owner && <Button className="mt-2" size="sm" disabled={x.busy} onClick={() => x.act(api.put(`tc/plans/${x.pid}/context`, { fields: f }), "Cadrage enregistré.")}>Enregistrer le cadrage</Button>}
    </Section>
  );
}

function Perimeter({ x }: { x: Ctx }) {
  const per = x.v.perimetre;
  const [cat, setCat] = useState<string>(per.catalog);
  const [sch, setSch] = useState<string>(per.schema);
  const [sel, setSel] = useState<string[]>(per.tables ?? []);
  const cats = useApi(() => api.get<Record<string, string>>("tc/catalogs"));
  const [schemas, setSchemas] = useState<string[]>([]);
  const [tables, setTables] = useState<{ nom: string; commentaire: string }[]>([]);
  useEffect(() => { api.get<string[]>(`tc/catalogs/${encodeURIComponent(cat)}/schemas`).then(setSchemas).catch(() => setSchemas([])); }, [cat]);
  useEffect(() => { if (sch) api.get<{ nom: string; commentaire: string }[]>(`tc/catalogs/${encodeURIComponent(cat)}/schemas/${encodeURIComponent(sch)}/tables`).then(setTables).catch(() => setTables([])); }, [cat, sch]);
  const max = x.v.ref.max_tables as number;
  if (!x.owner) return <p className="text-xs text-muted">Périmètre : {per.catalog}.{per.schema}{per.tables?.length ? `, ${per.tables.length} table(s)` : `, tables ${per.prefix ?? ""}*`}</p>;
  const names = Array.from(new Set([...Object.keys(cats.data ?? {}), per.catalog])).sort();
  return (
    <div className="text-xs">
      <div className="flex flex-wrap items-center gap-2">
        <label>Source de données (catalogue Unity Catalog, y compris fédérés){" "}
          <select className={SEL} value={cat} onChange={(e) => { setCat(e.target.value); setSch(""); setSel([]); }}>{names.map((c) => <option key={c} value={c}>{c}{cats.data?.[c] ? ` (${cats.data[c]})` : ""}</option>)}</select></label>
        <label>Schéma{" "}
          <select className={SEL} value={sch} onChange={(e) => { setSch(e.target.value); setSel([]); }}><option value="" />{schemas.map((s) => <option key={s} value={s}>{s}</option>)}</select></label>
      </div>
      {cats.error && <Note tone="warn">{cats.error}</Note>}
      <p className="mt-2 font-semibold">Tables à analyser ({sel.length} / {max} au maximum)</p>
      <div className="max-h-48 overflow-y-auto rounded-md border border-hair p-2">
        {tables.length === 0 && <span className="text-muted">Aucune table visible avec vos droits.</span>}
        {tables.map((t) => (
          <label key={t.nom} className="flex items-center gap-1.5"><input type="checkbox" className="accent-brand-green" checked={sel.includes(t.nom)} onChange={(e) => setSel(e.target.checked ? [...sel, t.nom] : sel.filter((n) => n !== t.nom))} />{t.nom}{t.commentaire && <span className="text-muted"> — {t.commentaire.slice(0, 60)}</span>}</label>
        ))}
      </div>
      <p className="mt-1 text-xxs text-muted">Structure et statistiques agrégées lues avec vos droits, sans lire de lignes : 1 à 3 requêtes par table, plus la lecture des étiquettes Unity Catalog du schéma.</p>
      <div className="mt-1"><Confirm label={x.v.plan.discovery ? "Relancer la découverte" : "Lancer la découverte"} disabled={!sel.length || sel.length > max || x.busy} ask={`Analyser ${sel.length} table(s) de ${cat}.${sch} ?`} onOk={() => x.act(api.post(`tc/plans/${x.pid}/discover`, { catalog: cat, schema: sch, tables: sel }), "Périmètre et découverte enregistrés.")} /></div>
    </div>
  );
}

function DiscoveryResult({ x }: { x: Ctx }) {
  const d = x.v.plan.discovery as R | null;
  const [notes, setNotes] = useState<Record<string, string>>(() => ({ ...(x.v.plan.context?._notes_metier ?? {}) }));
  if (!d) return <p className="mt-2 text-xs text-muted">Pas encore de découverte.</p>;
  const s = x.v.asis as R;
  const ok = (d.tables as R[]).filter((t) => !("erreur" in t));
  const ag = x.v.lecture_ag10 as R | null;
  return (
    <>
      <p className="mt-2 text-xxs text-muted">{d.perimetre} — {d.date}. {d.avertissement} {d.avertissement_etiquettes ?? ""}</p>
      <div className="mt-1 grid grid-cols-2 gap-2 text-xs md:grid-cols-5">
        {[["Tables analysées", s.tables], ["Lignes", Number(s.lignes).toLocaleString("fr-FR")], ["Colonnes sans description", `${s.colonnes_sans_description} / ${s.colonnes}`], ["Liens probables", s.liens], ["Colonnes sensibles (à confirmer)", s.colonnes_sensibles]].map(([l, v]) => (
          <div key={l as string} className="rounded-md border border-hair p-2"><p className="text-xxs text-muted">{l}</p><p className="text-sm font-semibold">{String(v)}</p></div>
        ))}
      </div>
      <Section title="Synthèse de l'existant (AS IS)" accent="green">
        <ul className="list-disc pl-4 text-xs">
          <li>{s.tables} table(s) analysée(s){s.tables_en_erreur ? `, ${s.tables_en_erreur} en erreur` : ""}, {s.colonnes} colonnes.</li>
          <li>Documentation : {s.tables_sans_description} table(s) et {s.colonnes_sans_description} colonne(s) sans description.</li>
          <li>Clés et relations : {s.tables_avec_cle} table(s) avec une clé candidate confirmée ; {s.liens} lien(s) probable(s), dont {s.liens_incomplets} avec des valeurs sans correspondance.</li>
          <li>Domaines métier : {s.domaines_valides} validé(s), {s.domaines_proposes} proposé(s) ; objectifs : {s.objectifs_valides} validé(s), {s.objectifs_proposes} proposé(s).</li>
        </ul>
        <Art sa={x.v.cartographie} />
        <DataTable rows={ok.map((t) => ({ Table: t.table, Lignes: t.lignes, Colonnes: t.colonnes.length, "Clés candidates": t.colonnes.filter((c: R) => c.cle_candidate).map((c: R) => c.nom).join(", "), Description: t.commentaire }))} columns={["Table", "Lignes", "Colonnes", "Clés candidates", "Description"].map((k) => ({ key: k, label: k }))} />
        {(d.tables as R[]).filter((t) => "erreur" in t).map((t) => <Note key={t.table} tone="warn">{t.table} : {t.erreur}</Note>)}
        {ok.map((t) => (
          <details key={t.table} className="mt-1 text-xs"><summary className="cursor-pointer">Colonnes de {t.table}</summary>
            <DataTable rows={t.colonnes.map((c: R) => ({ Colonne: c.nom, Type: c.type, "Rempli (%)": c.remplissage_pct, "Distinctes (approx.)": c.valeurs_distinctes, Min: c.min, Max: c.max, Description: c.commentaire }))} columns={["Colonne", "Type", "Rempli (%)", "Distinctes (approx.)", "Min", "Max", "Description"].map((k) => ({ key: k, label: k }))} />
          </details>
        ))}
        <p className="mt-2 text-xs font-semibold">Liens probables (à vérifier)</p>
        {d.liens_probables?.length ? <DataTable rows={d.liens_probables} columns={Object.keys(d.liens_probables[0]).map((k) => ({ key: k, label: k }))} /> : <p className="text-xxs text-muted">Aucun lien détecté par les noms de colonnes.</p>}
        <p className="mt-2 text-xs font-semibold">Constats statistiques</p>
        <ul className="list-disc pl-4 text-xs">{(d.constats ?? []).map((c: string, n: number) => <li key={n}>{c}</li>)}</ul>
        <p className="mt-2 text-xs font-semibold">Données potentiellement sensibles (indices à confirmer par le responsable des données)</p>
        {d.donnees_sensibles?.length ? <DataTable rows={d.donnees_sensibles.map((s2: R) => ({ Table: String(s2.table).split(".").pop(), Colonne: s2.colonne, Catégorie: s2.categorie, Source: s2.source, Statut: s2.statut }))} columns={["Table", "Colonne", "Catégorie", "Source", "Statut"].map((k) => ({ key: k, label: k }))} /> : <p className="text-xxs text-muted">Aucun indice, ni par le nom des colonnes ni par les étiquettes Unity Catalog.</p>}
      </Section>
      <Section title="Informations métier" accent="ink">
        <p className="mb-1 text-xxs text-muted">Complétez ce que les descriptions techniques ne disent pas : rôle de la table, responsable, usage.</p>
        {ok.map((t) => (
          <label key={t.table} className="mt-1 grid grid-cols-3 items-center gap-2 text-xs"><span>{t.table}</span><span className="text-muted">{t.commentaire}</span>
            <Input className="h-7" disabled={!x.owner} value={notes[t.table] ?? ""} onChange={(e) => setNotes({ ...notes, [t.table]: e.target.value })} /></label>
        ))}
        {x.owner && <div className="mt-2 flex gap-2">
          <Button size="sm" disabled={x.busy} onClick={() => x.act(api.put(`tc/plans/${x.pid}/notes`, { fields: notes }), "Informations métier enregistrées.")}>Enregistrer les informations métier</Button>
          <Confirm variant="outline" label="Partager la découverte dans le Workspace" ask="Partager un résumé réutilisable par référence ?" onOk={() => x.act(api.post<R>(`tc/plans/${x.pid}/share`), "Découverte partagée dans le Workspace.")} />
        </div>}
      </Section>
      {ag && (
        <Section title="Lecture de l'Enterprise Architect (AG10) : entités, processus, KPI, opportunités" accent="purple">
          <p className="mb-1 text-xxs text-muted">{ag.avertissement} Ces résultats alimentent l'onglet Data Mesh Architecture.</p>
          <p className="text-xs">Entités : {ag.entites.length} · processus : {ag.processus.length} · KPI candidats : {ag.kpis} · opportunités IA : {ag.opportunites_ia.length} · automatisation : {ag.opportunites_automatisation.length}</p>
          <DataTable rows={ag.entites.map((e: R) => ({ Table: String(e.table).split(".").pop(), Entité: e.entite, Nature: e.nature, "Références entrantes": e.references_entrantes }))} columns={["Table", "Entité", "Nature", "Références entrantes"].map((k) => ({ key: k, label: k }))} />
          {[...ag.opportunites_ia, ...ag.opportunites_automatisation].length > 0 && <DataTable rows={[...ag.opportunites_ia, ...ag.opportunites_automatisation].map((o: R) => ({ Type: o.type, Opportunité: o.opportunite, Table: String(o.table).split(".").pop(), Statut: o.statut }))} columns={["Type", "Opportunité", "Table", "Statut"].map((k) => ({ key: k, label: k }))} />}
        </Section>
      )}
    </>
  );
}

function DiscoveryTab({ x }: { x: Ctx }) {
  return (
    <>
      <Cadrage x={x} />
      <Section title="Découverte des données" accent="green"><Perimeter x={x} /></Section>
      <DiscoveryResult x={x} />
    </>
  );
}

/* ---------------------------------------------- 2. Data Mesh Architecture ---------------------------------------- */
const lv = (v: string) => (v ? v[0].toUpperCase() + v.slice(1) : "—");

function OppForm({ x, o, onDone }: { x: Ctx; o: R | null; onDone?: () => void }) {
  const ref = x.v.ref;
  const doms = (x.v.items as R[]).filter((i) => i.item_type === "domaine" && i.status === "valide").map((i) => i.name);
  const disc = ((x.v.plan.discovery?.tables ?? []) as R[]).filter((t) => !("erreur" in t)).map((t) => t.table);
  const [f, setF] = useState<R>(() => o ? { description: o.description, domaine: o.domaine, categorie: o.categorie, tables: (o.tables ?? []).filter((t: string) => disc.includes(t)), solution_ia: o.solution_ia ?? "", gain_attendu: o.valeur_metier ?? "", valeur: o.valeur ?? "", faisabilite: o.faisabilite ?? "", complexite: o.complexite ?? "", priorite: o.priorite_source === "forcée" ? o.priorite : "" }
    : { nom: "", description: "", domaine: "", categorie: "", tables: [], solution_ia: "", gain_attendu: "", valeur: "", faisabilite: "", complexite: "" });
  const opt = (keys: string[], fmt: (k: string) => string) => keys.map((k) => <option key={k} value={k}>{fmt(k)}</option>);
  const levels = ["", ...ref.niveaux];
  const save = () => o ? x.act(api.put(`tc/plans/${x.pid}/opportunities/${encodeURIComponent(o.item_id)}`, { fields: f }), `« ${o.nom} » modifiée.`)
    : (x.act(api.post(`tc/plans/${x.pid}/opportunities`, { fields: f }), "Opportunité ajoutée, en attente de votre décision."), onDone?.());
  return (
    <div className="grid gap-2 text-xs md:grid-cols-2">
      {!o && <label>Nom de l'opportunité<Input value={f.nom} onChange={(e) => setF({ ...f, nom: e.target.value })} /></label>}
      <label>{o ? "Opportunité (description du besoin)" : "Description du besoin"}<Textarea disabled={!x.owner} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></label>
      <label>Domaine métier (validé)<select className={`${SEL} block w-full`} disabled={!x.owner} value={f.domaine} onChange={(e) => setF({ ...f, domaine: e.target.value })}>{opt(["", ...doms], (k) => k || "—")}</select></label>
      <label>Catégorie<select className={`${SEL} block w-full`} disabled={!x.owner} value={f.categorie} onChange={(e) => setF({ ...f, categorie: e.target.value })}>{opt(["", ...Object.keys(ref.categories)], (k) => ref.categories[k] ?? "— non précisée")}</select></label>
      <label>Solution IA<Input disabled={!x.owner} value={f.solution_ia} onChange={(e) => setF({ ...f, solution_ia: e.target.value })} /></label>
      <label>Valeur métier (bénéfices attendus, sans chiffre inventé)<Textarea disabled={!x.owner} value={f.gain_attendu} onChange={(e) => setF({ ...f, gain_attendu: e.target.value })} /></label>
      <div className="md:col-span-2"><p>Données sources (tables découvertes)</p>
        <div className="flex flex-wrap gap-2">{disc.map((t) => <label key={t} className="flex items-center gap-1"><input type="checkbox" className="accent-brand-green" disabled={!x.owner} checked={f.tables.includes(t)} onChange={(e) => setF({ ...f, tables: e.target.checked ? [...f.tables, t] : f.tables.filter((y: string) => y !== t) })} />{t.split(".").pop()}</label>)}</div></div>
      <div className="flex flex-wrap gap-2 md:col-span-2">
        {[["valeur", "Valeur"], ["faisabilite", "Faisabilité"], ["complexite", "Complexité"]].map(([k, l]) => <label key={k}>{l} <select className={SEL} disabled={!x.owner} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })}>{opt(levels, lv)}</select></label>)}
        {o && <label>Priorité <select className={SEL} disabled={!x.owner} value={f.priorite} onChange={(e) => setF({ ...f, priorite: e.target.value })}>{opt(["", ...ref.priorites], (k) => (k ? lv(k) : "Calculée"))}</select></label>}
      </div>
      {x.owner && <div><Button size="sm" disabled={x.busy || (!o && (!f.nom.trim() || !f.tables.length))} onClick={save}>{o ? "Enregistrer les modifications" : "Ajouter (statut Proposé)"}</Button></div>}
    </div>
  );
}

function Opportunities({ x }: { x: Ctx }) {
  const ref = x.v.ref;
  const opps = x.v.opportunites as R[];
  const [chosen, setChosen] = useState<string[]>([]);
  const [fs, setFs] = useState("");
  const [cur, setCur] = useState<string>(opps[0]?.item_id ?? "");
  const [add, setAdd] = useState(false);
  const live = opps.filter((o) => o.statut !== "rejete");
  const view = opps.filter((o) => !fs || o.statut === fs);
  const o = opps.find((y) => y.item_id === cur) ?? null;
  const many = (status: string, msg: string) => { x.act(api.post(`tc/plans/${x.pid}/items/decide-many`, { ids: chosen, status }), `${chosen.length} opportunité(s) ${msg}.`); setChosen([]); };
  const lvls = [...ref.niveaux].reverse() as string[];
  return (
    <Section title="Opportunités IA" accent="orange">
      <p className="mb-1 text-xxs text-muted">Opportunités d'IA et d'automatisation proposées par HAKIM ou par vous, à partir de la découverte. Rien n'est créé dans la plateforme à cette étape. {ref.regle_priorite}</p>
      {opps.length === 0 ? <p className="text-xs text-muted">Aucune opportunité. Validez un domaine et un objectif, puis demandez à HAKIM le diagnostic, ou ajoutez une opportunité.</p> : (
        <>
          <p className="text-xs">Non rejetées : {live.length} · validées : {live.filter((y) => y.statut === "valide").length} · en attente : {live.filter((y) => y.statut === "propose").length} · priorité haute : {live.filter((y) => y.priorite === "haute").length}</p>
          <p className="mt-1 text-xs font-semibold">Matrice de priorisation (valeur métier × faisabilité)</p>
          <DataTable rows={lvls.map((v) => ({ "Valeur \\ Faisabilité": lv(v), ...Object.fromEntries((ref.niveaux as string[]).map((f) => [lv(f), live.filter((y) => y.valeur === v && y.faisabilite === f).map((y) => y.nom).join(", ")])) }))}
            columns={["Valeur \\ Faisabilité", ...(ref.niveaux as string[]).map(lv)].map((k) => ({ key: k, label: k }))} />
          <div className="mt-2 flex items-center gap-2 text-xs">Statut <select className={SEL} value={fs} onChange={(e) => setFs(e.target.value)}><option value="">Tous</option>{Object.entries(ref.statuts as Record<string, string>).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></div>
          <DataTable rows={view.map((y) => ({ ...y, _sel: y.item_id }))} columns={[
            { key: "_sel", label: "", render: (r: R) => x.owner ? <input type="checkbox" className="accent-brand-green" checked={chosen.includes(r.item_id)} onChange={(e) => setChosen(e.target.checked ? [...chosen, r.item_id] : chosen.filter((i) => i !== r.item_id))} /> : null },
            { key: "domaine", label: "Domaine" }, { key: "nom", label: "Opportunité" }, { key: "categorie", label: "Catégorie", render: (r: R) => ref.categories[r.categorie] ?? "—" },
            { key: "tables", label: "Données sources", render: (r: R) => (r.tables ?? []).map((t: string) => t.split(".").pop()).join(", ") }, { key: "solution_ia", label: "Solution IA" },
            { key: "valeur", label: "Valeur", render: (r: R) => lv(r.valeur) }, { key: "faisabilite", label: "Faisabilité", render: (r: R) => lv(r.faisabilite) },
            { key: "priorite", label: "Priorité", render: (r: R) => lv(r.priorite) + (r.priorite_source ? ` (${r.priorite_source})` : "") }, { key: "statut", label: "Statut", render: (r: R) => ref.statuts[r.statut] }]} />
          {x.owner && <div className="mt-1 flex flex-wrap gap-2">
            <Confirm label={`Accepter la sélection (${chosen.length})`} disabled={!chosen.length} ask={`Accepter ${chosen.length} opportunité(s) ?`} onOk={() => many("valide", "acceptée(s)")} />
            <Confirm variant="outline" label={`Rejeter la sélection (${chosen.length})`} disabled={!chosen.length} ask={`Rejeter ${chosen.length} opportunité(s) ?`} onOk={() => many("rejete", "rejetée(s)")} />
            <Button size="sm" variant="outline" disabled={!chosen.length} onClick={() => many("propose", "remise(s) en proposition")}>Remettre en proposition ({chosen.length})</Button>
          </div>}
          <p className="mt-3 text-xs font-semibold">Détail et modification</p>
          <select className={SEL} value={cur} onChange={(e) => setCur(e.target.value)}>{opps.map((y) => <option key={y.item_id} value={y.item_id}>{y.nom} — {ref.statuts[y.statut]}</option>)}</select>
          {o?.limites?.length > 0 && <p className="text-xxs text-muted">Limites : {o!.limites.join(" ; ")}</p>}
          {o && <OppForm key={o.item_id} x={x} o={o} />}
        </>
      )}
      {x.owner && (
        <div className="mt-3">
          <button type="button" className="text-xs underline" onClick={() => setAdd(!add)}>{add ? "Fermer" : "Ajouter une opportunité"}</button>
          {add && ((x.v.plan.discovery?.tables ?? []).length ? <OppForm x={x} o={null} onDone={() => setAdd(false)} /> : <p className="text-xs text-muted">Lancez d'abord la découverte : une opportunité cite au moins une table découverte.</p>)}
        </div>
      )}
    </Section>
  );
}

const ARCH: Record<string, string> = { brouillon: "Découpage en cours", mesh_valide: "Data Mesh validé", eia_valide: "EIA validée", deployee: "Déployée (brouillons)", retiree: "Retirée" };
export const setStatus = (x: Ctx, status: string, msg: string) => x.act(api.post(`tc/plans/${x.pid}/arch/status`, { status }), msg);

function Mesh({ x }: { x: Ctx }) {
  const a = x.v.architecture as R | null;
  const [ent, setEnt] = useState<string>(String(x.v.plan.name ?? "").slice(0, 60));
  const [mv, setMv] = useState({ table: "", domaine: "", nom: "" });
  const [rn, setRn] = useState({ domaine: "", nom: "" });
  const [mg, setMg] = useState({ domaine: "", absorber: "" });
  if (!x.v.plan.discovery) return <Note>Lancez d'abord la découverte (onglet Data Discovery).</Note>;
  if (!a) return (
    <Section title="Data Mesh Architecture" accent="purple">
      <p className="mb-1 text-xxs text-muted">L'Enterprise Architect (AG10) identifie les domaines métier en nombre optimal, leurs sous-domaines, data products et dépendances. Aucun nombre de domaines n'est imposé. Vous modifiez puis validez le découpage.</p>
      <label className="text-xs">Nom de l'entreprise <Input className="h-7 w-72" disabled={!x.owner} value={ent} onChange={(e) => setEnt(e.target.value)} /></label>
      {x.owner && <div className="mt-2"><Confirm label="Proposer le découpage Data Mesh (AG10)" ask="Enregistrer la proposition d'AG10 en brouillon ?" onOk={() => x.act(api.post(`tc/plans/${x.pid}/mesh`, { entreprise: ent }), "Découpage Data Mesh proposé et enregistré.")} /></div>}
    </Section>
  );
  const m = a.mesh as R;
  const names: Record<string, string> = Object.fromEntries((m.domaines as R[]).map((d) => [d.cle, d.nom]));
  const keys = Object.keys(names);
  const edit = a.status === "brouillon" && x.owner;
  const send = (body: R, msg: string) => x.act(api.post(`tc/plans/${x.pid}/mesh/edit`, body), msg);
  return (
    <Section title={`Data Mesh Architecture · ${ARCH[a.status] ?? a.status}`} accent="purple">
      <p className="text-xxs text-muted">{a.name} · mise à jour {String(a.updated_at ?? "").slice(0, 16)} par {a.updated_by}</p>
      <p className="text-xs">Domaines : {m.domaines.length} · sous-domaines : {(m.domaines as R[]).reduce((n, d) => n + d.sous_domaines.length, 0)} · data products : {(m.domaines as R[]).reduce((n, d) => n + d.data_products.length, 0)} · dépendances : {m.dependances.length}</p>
      <ul className="mt-1 list-disc pl-4 text-xs">{(m.justification ?? []).map((j: string, n: number) => <li key={n}>{j}</li>)}</ul>
      {m.avertissement && <p className="text-xxs text-muted">{m.avertissement}</p>}
      <Art sa={x.v.mesh_graphe} />
      {(m.domaines as R[]).map((d) => (
        <details key={d.cle} className="mt-1 text-xs"><summary className="cursor-pointer">Domaine {d.nom} : {d.tables.length} table(s), {d.kpis.length} KPI</summary>
          <p><b>Responsabilités</b> : {d.responsabilites} · <b>Propriétaire</b> : {d.proprietaire}</p>
          <DataTable rows={d.data_products.map((p: R) => ({ "Data product": p.nom, Type: p.type, Tables: p.tables.map((t: string) => t.split(".").pop()).join(", "), KPI: p.kpis.length, "Consommé par": p.consommateurs.map((k: string) => names[k] ?? k).join(", ") }))} columns={["Data product", "Type", "Tables", "KPI", "Consommé par"].map((k) => ({ key: k, label: k }))} />
          <ul className="list-disc pl-4">{(m.dependances as R[]).filter((y) => [y.de, y.vers].includes(d.cle)).map((y, n) => <li key={n}>{names[y.de]} dépend du data product {y.data_product} de {names[y.vers]} ({y.liens} lien(s))</li>)}</ul>
        </details>
      ))}
      {edit && (
        <div className="mt-3 grid gap-3 text-xs md:grid-cols-3">
          <div className="rounded-md border border-hair p-2"><b>Déplacer une table</b>
            <select className={`${SEL} mt-1 block w-full`} value={mv.table} onChange={(e) => setMv({ ...mv, table: e.target.value })}><option value="" />{Object.keys(m.affectation ?? {}).map((t) => <option key={t} value={t}>{t.split(".").pop()}</option>)}</select>
            <select className={`${SEL} mt-1 block w-full`} value={mv.domaine} onChange={(e) => setMv({ ...mv, domaine: e.target.value })}><option value="" />{keys.map((k) => <option key={k} value={k}>{names[k]}</option>)}<option value="__new__">Nouveau domaine</option></select>
            {mv.domaine === "__new__" && <Input className="mt-1 h-7" placeholder="Nom du nouveau domaine" value={mv.nom} onChange={(e) => setMv({ ...mv, nom: e.target.value })} />}
            <Button className="mt-1" size="sm" disabled={!mv.table || !mv.domaine || x.busy} onClick={() => send({ op: "move", ...mv }, "Table déplacée.")}>Déplacer</Button></div>
          <div className="rounded-md border border-hair p-2"><b>Renommer un domaine</b>
            <select className={`${SEL} mt-1 block w-full`} value={rn.domaine} onChange={(e) => setRn({ ...rn, domaine: e.target.value })}><option value="" />{keys.map((k) => <option key={k} value={k}>{names[k]}</option>)}</select>
            <Input className="mt-1 h-7" placeholder="Nouveau nom" value={rn.nom} onChange={(e) => setRn({ ...rn, nom: e.target.value })} />
            <Button className="mt-1" size="sm" disabled={!rn.domaine || !rn.nom.trim() || x.busy} onClick={() => send({ op: "rename", ...rn }, "Domaine renommé.")}>Renommer</Button></div>
          <div className="rounded-md border border-hair p-2"><b>Fusionner deux domaines</b>
            <select className={`${SEL} mt-1 block w-full`} value={mg.domaine} onChange={(e) => setMg({ ...mg, domaine: e.target.value })}><option value="">Conserver…</option>{keys.map((k) => <option key={k} value={k}>{names[k]}</option>)}</select>
            <select className={`${SEL} mt-1 block w-full`} value={mg.absorber} onChange={(e) => setMg({ ...mg, absorber: e.target.value })}><option value="">Absorber…</option>{keys.map((k) => <option key={k} value={k}>{names[k]}</option>)}</select>
            <div className="mt-1"><Confirm label="Fusionner" disabled={keys.length < 2 || !mg.domaine || !mg.absorber || mg.domaine === mg.absorber} ask={`Fusionner ${names[mg.absorber] ?? ""} dans ${names[mg.domaine] ?? ""} ?`} onOk={() => send({ op: "merge", ...mg }, "Domaines fusionnés.")} /></div></div>
        </div>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        {edit && <Confirm label="Valider le découpage Data Mesh" ask="Valider ce découpage ?" onOk={() => setStatus(x, "mesh_valide", "Découpage Data Mesh validé : passez à l'onglet EIA Architecture.")} />}
        {edit && <Confirm variant="outline" label="Recalculer la proposition AG10" ask="Remplacer le découpage par une nouvelle proposition ?" onOk={() => x.act(api.post(`tc/plans/${x.pid}/mesh`, {}), "Nouvelle proposition enregistrée.")} />}
        {x.owner && a.status === "mesh_valide" && <Confirm variant="outline" label="Rouvrir le découpage pour le modifier" ask="Rouvrir le découpage ?" onOk={() => setStatus(x, "brouillon", "Découpage rouvert.")} />}
        {["eia_valide", "deployee"].includes(a.status) && <p className="text-xxs text-muted">Découpage figé : l'EIA a été validée{a.status === "deployee" ? " et déployée." : " (rouvrez-la dans l'onglet EIA Architecture)."}</p>}
      </div>
    </Section>
  );
}

function MeshTab({ x }: { x: Ctx }) {
  const kinds = ["objectif", "domaine", ...((x.v.items as R[]).some((i) => i.item_type === "processus") ? ["processus"] : [])];
  return (
    <>
      <Section title="Domaines et objectifs (AS IS)" accent="green">
        <p className="mb-1 text-xxs text-muted">Existant : objectifs et domaines métier, justifiés par les tables découvertes.</p>
        <Items x={x} kinds={kinds} empty="Aucun élément proposé. Demandez à HAKIM de décrire l'existant après la découverte." />
      </Section>
      <Opportunities x={x} />
      <Mesh x={x} />
    </>
  );
}

/* ---------------------------------------------- 3. EIA Architecture ---------------------------------------------- */
export function FindSkills({ showList = true }: { showList?: boolean }) {
  const [need, setNeed] = useState("");
  const [q, setQ] = useState("");
  const { data, error } = useApi(() => api.get<{ skills: R[]; proposition: R | null }>(`tc/skills?need=${encodeURIComponent(q)}`), [q]);
  const DEC: Record<string, string> = { reutiliser: "Réutiliser", adapter: "Adapter", creer: "Créer" };
  const p = data?.proposition;
  return (
    <Section title="Business Skills et Find Skills" accent="ink">
      {error && <Note tone="warn">{error}</Note>}
      {showList && <p className="text-xs font-semibold">Business Skills (propositions à valider)</p>}
      {showList && data && <DataTable rows={data.skills} columns={Object.keys(data.skills[0] ?? {}).map((k) => ({ key: k, label: k }))} />}
      <p className="mt-2 text-xs font-semibold">Find Skills : réutiliser, adapter ou créer</p>
      <div className="flex items-center gap-2"><Input className="h-7 w-96" placeholder="Besoin métier (opportunité validée)" value={need} onChange={(e) => setNeed(e.target.value)} onKeyDown={(e) => e.key === "Enter" && setQ(need)} />
        <Button size="sm" variant="outline" disabled={!need.trim()} onClick={() => setQ(need)}>Chercher</Button></div>
      {p && (
        <div className="mt-1 text-xs">
          <p>Proposition : <b>{DEC[p.decision_proposee] ?? p.decision_proposee}</b> — {p.argument} <span className="text-muted">(provenance : {p.provenance?.nature})</span></p>
          <p className="text-xxs text-muted">{p.validation}</p>
          {p.candidats?.length > 0 && <DataTable rows={p.candidats} columns={Object.keys(p.candidats[0]).map((k) => ({ key: k, label: k }))} />}
        </div>
      )}
    </Section>
  );
}

function EiaDesign({ x }: { x: Ctx }) {
  const a = x.v.architecture as R | null;
  const ref = useApi(() => api.get<{ filieres: string[]; mutualisables: { code: string; nom: string }[] }>("tc/eia-ref"));
  const eia = (a?.eia ?? {}) as R;
  const [f, setF] = useState<R>({ filiere: eia.filiere ?? "Transverse", mutualiser: eia.mutualisation ?? null, reutiliser: true });
  const [agent, setAgent] = useState("");
  const fiche = useApi(() => (agent ? api.get<{ agent: R; instructions: string }>(`tc/plans/${x.pid}/eia/agents/${encodeURIComponent(agent)}`) : Promise.resolve(null)), [agent]);
  if (!a || a.status === "brouillon") return <Note>Validez d'abord le découpage (onglet Data Mesh Architecture).</Note>;
  const mut: string[] = f.mutualiser ?? (ref.data?.mutualisables ?? []).map((m) => m.code);
  const o = eia.optimisation as R | undefined;
  const ag = (eia.agents ?? {}) as Record<string, R>;
  return (
    <Section title="EIA Architecture" accent="purple">
      <p className="mb-1 text-xxs text-muted">L'Enterprise Architect (AG10) conçoit une EIA par domaine validé (cycle CAPTER, COMPRENDRE, PRÉDIRE, ARBITRER, DÉCIDER (humain), EXÉCUTER, APPRENDRE), puis optimise l'organisation globale sous HAKIM : capacités transverses mutualisées, réutilisation des agents publiés.</p>
      {x.owner && a.status === "mesh_valide" && ref.data && (
        <div className="rounded-md border border-hair p-2 text-xs">
          <label>Filière des équipes <select className={SEL} value={f.filiere} onChange={(e) => setF({ ...f, filiere: e.target.value })}>{ref.data.filieres.map((k) => <option key={k} value={k}>{k}</option>)}</select></label>
          <p className="mt-1">Capacités à mutualiser entre domaines</p>
          <div className="flex flex-wrap gap-2">{ref.data.mutualisables.map((m) => <label key={m.code} className="flex items-center gap-1"><input type="checkbox" className="accent-brand-green" checked={mut.includes(m.code)} onChange={(e) => setF({ ...f, mutualiser: e.target.checked ? [...mut, m.code] : mut.filter((c) => c !== m.code) })} />{m.code} {m.nom}</label>)}</div>
          <label className="mt-1 flex items-center gap-1"><input type="checkbox" className="accent-brand-green" checked={f.reutiliser} onChange={(e) => setF({ ...f, reutiliser: e.target.checked })} />Réutiliser les agents publiés de même catégorie couvrant les mêmes tables</label>
          <div className="mt-1"><Confirm label="Concevoir et optimiser l'EIA (AG10)" ask="Enregistrer la conception d'AG10 ?" onOk={() => x.act(api.post(`tc/plans/${x.pid}/eia/design`, { ...f, mutualiser: mut }), "Architecture EIA conçue et optimisée.")} /></div>
        </div>
      )}
      {!o ? <p className="mt-2 text-xs text-muted">Aucune architecture EIA : lancez la conception.</p> : (
        <>
          <p className="mt-2 text-xs">Équipes (chefs) : {o.chefs} · agents : {o.agents_optimises} (sans optimisation : {o.agents_sans_optimisation}) · mutualisés : {o.mutualises.length} · réutilisés : {o.reutilises.length} · composants à créer : {o.a_creer}</p>
          <p className="text-xxs text-muted">{(o.notes ?? []).join(" ")}</p>
          <Art sa={x.v.eia_graphe} />
          <DataTable rows={Object.entries(ag).map(([k, y]) => ({ _k: k, Agent: y.nom, Catégorie: `${y.categorie} ${y.categorie_nom ?? ""}`, Appel: "@" + (y.reutilise?.handle ?? y.handle), Mutualisé: y.mutualise ? "oui" : "", Réutilisé: y.reutilise ? "oui" : "" }))} onRow={(r) => setAgent(String(r._k))}
            columns={["Agent", "Catégorie", "Appel", "Mutualisé", "Réutilisé"].map((k) => ({ key: k, label: k }))} />
          <p className="text-xxs text-muted">Cliquez un agent pour ouvrir sa fiche.</p>
          {fiche.data && (
            <div className="mt-1 rounded-md border border-hair p-2 text-xs">
              <p><b>{fiche.data.agent.nom}</b> · {fiche.data.agent.categorie} {fiche.data.agent.categorie_nom} · @{fiche.data.agent.handle} · modèle {fiche.data.agent.statut_modele}{fiche.data.agent.mutualise ? " · mutualisé" : ""}</p>
              <p>Mission : {fiche.data.agent.mission}</p><p>Autonomie : {fiche.data.agent.autonomie}</p><p>Justification : {fiche.data.agent.justification}</p>
              <p>Outils : {(fiche.data.agent.outils ?? []).join(", ") || "aucun"}</p><p>Données : {(fiche.data.agent.tables ?? []).map((t: string) => t.split(".").pop()).join(", ")}</p>
              {fiche.data.agent.reutilise && <Note>Agent publié réutilisé : @{fiche.data.agent.reutilise.handle} (non recréé).</Note>}
              <details><summary className="cursor-pointer">Instructions générées</summary><pre className="whitespace-pre-wrap text-xxs">{fiche.data.instructions}</pre></details>
            </div>
          )}
          {(eia.domaines as R[] ?? []).map((d) => (
            <details key={d.domaine} className="mt-1 text-xs"><summary className="cursor-pointer">Cycle d'intelligence et flux : {d.nom}</summary>
              <DataTable rows={(d.cycle as R[]).map((s) => ({ Étape: s.etape, Porteur: ag[s.porteur]?.nom ?? (s.porteur || "—"), Couvert: s.couvert ? "oui" : "non", Motif: s.motif }))} columns={["Étape", "Porteur", "Couvert", "Motif"].map((k) => ({ key: k, label: k }))} />
              <ul className="list-disc pl-4">{(d.flux as R[]).map((y, n) => <li key={n}>{ag[y.de]?.nom ?? "Humain"} → {ag[y.vers]?.nom ?? "Humain"} : {y.objet}</li>)}</ul>
            </details>
          ))}
          <details className="mt-1 text-xs"><summary className="cursor-pointer">Optimisation globale : capacités et décisions</summary>
            <DataTable rows={(o.capacites as R[]).map((c) => ({ Capacité: c.capacite, Catégorie: c.categorie, Décision: c.decision, Justification: c.justification }))} columns={["Capacité", "Catégorie", "Décision", "Justification"].map((k) => ({ key: k, label: k }))} /></details>
          <details className="mt-1 text-xs"><summary className="cursor-pointer">Points de validation humaine et avertissements</summary>
            <ul className="list-disc pl-4">{[...(eia.validations_humaines ?? []), ...(eia.avertissements ?? [])].map((t: string, n: number) => <li key={n}>{t}</li>)}</ul></details>
        </>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        {x.owner && a.status === "mesh_valide" && o && <Confirm label="Valider l'architecture EIA" ask="Valider cette architecture ?" onOk={() => setStatus(x, "eia_valide", "Architecture EIA validée : passez à l'onglet Deployment.")} />}
        {x.owner && a.status === "mesh_valide" && <Confirm variant="outline" label="Rouvrir le découpage Data Mesh" ask="Rouvrir le découpage ?" onOk={() => setStatus(x, "brouillon", "Découpage rouvert.")} />}
        {x.owner && a.status === "eia_valide" && <Confirm variant="outline" label="Rouvrir l'architecture EIA pour la modifier" ask="Rouvrir l'architecture EIA ?" onOk={() => setStatus(x, "mesh_valide", "Architecture EIA rouverte.")} />}
      </div>
    </Section>
  );
}

function EiaTab({ x }: { x: Ctx }) {
  const ref = x.v.ref;
  const gaps = x.v.ecarts as R[];
  const none = Array.from(new Set(gaps.filter((g) => !g.element).map((g) => g.cas_usage)));
  return (
    <>
      <Section title="Cible (TO BE)" accent="green">
        <Art sa={x.v.cible} />
        <Items x={x} kinds={ref.cible} empty="Aucun élément de la cible. Validez des cas d'usage (Opportunités IA), puis demandez à HAKIM de concevoir la cible. Rien n'est créé dans la plateforme à cette étape." />
      </Section>
      <Section title="Écarts AS IS / TO BE" accent="orange">
        {gaps.length === 0 ? <p className="text-xs text-muted">Aucun cas d'usage. Les écarts apparaissent après les opportunités IA.</p> : (
          <>
            <p className="text-xs">Cas d'usage : {new Set(gaps.map((g) => g.cas_usage)).size} · éléments de cible : {new Set(gaps.filter((g) => g.element).map((g) => `${g.type}:${g.element}`)).size} · cas sans cible : {none.length}</p>
            <DataTable rows={gaps.map((g) => ({ "Cas d'usage": g.cas_usage, "Statut du cas": ref.statuts[g.statut_cas], "Données (AS IS)": (g.tables ?? []).map((t: string) => t.split(".").pop()).join(", "), "Élément cible": g.element ?? "—", Type: g.type ? ref.types[g.type] ?? g.type : "—", Changement: g.changement, "Statut de l'élément": g.statut_element ? ref.statuts[g.statut_element] : "—", "Objet réel": g.objet ?? "—", "Statut de l'objet": g.statut_objet ?? "—" }))}
              columns={["Cas d'usage", "Statut du cas", "Données (AS IS)", "Élément cible", "Type", "Changement", "Statut de l'élément", "Objet réel", "Statut de l'objet"].map((k) => ({ key: k, label: k }))} />
            {none.length > 0 && <Note tone="warn">Sans élément de cible : {none.join(", ")}. Validez ces cas, puis demandez à HAKIM de concevoir la cible.</Note>}
          </>
        )}
      </Section>
      <EiaDesign x={x} />
      <FindSkills />
    </>
  );
}

/* ---------------------------------------------- 4. Deployment ---------------------------------------------------- */
function Deploy({ x }: { x: Ctx }) {
  const a = x.v.architecture as R | null;
  const eia = (a?.eia ?? {}) as R;
  const dep = (a?.deployment ?? {}) as R;
  const ag = (eia.agents ?? {}) as Record<string, R>;
  const deployable = Object.keys(ag).filter((k) => ag[k].deployable);
  const [sel, setSel] = useState<string[]>(() => dep.selection ?? deployable);
  if (!a || !["eia_valide", "deployee"].includes(a.status)) return <Note>Validez d'abord l'architecture EIA (onglet EIA Architecture).</Note>;
  const dn: Record<string, string> = Object.fromEntries((eia.domaines as R[]).map((d) => [d.domaine, d.nom]));
  const can = a.status === "eia_valide" && x.owner;
  const chosen: string[] = can ? sel : ((dep.selection as string[] | undefined) ?? deployable);
  const teams = (eia.equipes as R[]).filter((e) => e.membres.some((k: string) => chosen.includes(k)));
  const checks = (dep.controles ?? []) as R[];
  return (
    <Section title="Deployment" accent="green">
      <p className="mb-1 text-xxs text-muted">L'Engineering & Builder Agent (AG09) construit, configure et déploie l'organisation validée : agents, chefs et équipes, en brouillon, après votre confirmation. La publication reste réservée à un administrateur.</p>
      <p className="text-xs"><b>Architecture finale</b> : {(eia.equipes as R[]).map((e) => `${dn[e.domaine] ?? e.domaine} (${e.membres.length} agents, chef @${e.chef_handle})`).join(", ")}</p>
      {can && <div className="mt-1 flex flex-wrap gap-2 text-xs">{deployable.map((k) => <label key={k} className="flex items-center gap-1"><input type="checkbox" className="accent-brand-green" checked={sel.includes(k)} onChange={(e) => setSel(e.target.checked ? [...sel, k] : sel.filter((y) => y !== k))} />{ag[k].nom} (@{ag[k].handle})</label>)}</div>}
      <DataTable rows={[...chosen.filter((k: string) => ag[k]).map((k: string) => ({ Composant: ag[k].nom, Type: "agent", Appel: "@" + ag[k].handle, "Action AG09": ag[k].reutilise ? "réutiliser" : "créer (brouillon)", Outils: (ag[k].outils ?? []).join(", "), Données: (ag[k].tables ?? []).length })),
        ...teams.map((e) => ({ Composant: e.nom, Type: "équipe + chef", Appel: `@${e.handle} / @${e.chef_handle}`, "Action AG09": "créer (brouillon)", Outils: "délégation aux membres", Données: 0 }))]}
        columns={["Composant", "Type", "Appel", "Action AG09", "Outils", "Données"].map((k) => ({ key: k, label: k }))} />
      {can && <div className="mt-2"><Confirm label={`Construire et déployer ${sel.length} agent(s) et ${teams.length} équipe(s) (AG09)`} disabled={!sel.length || x.busy} ask="AG09 crée les agents, chefs et équipes en brouillon, à votre nom. Confirmer le déploiement ?" onOk={() => x.act(api.post(`tc/plans/${x.pid}/deploy`, { selection: sel }), "Organisation déployée en brouillon ; contrôles enregistrés.")} /></div>}
      {(dep.agents?.length || dep.equipes?.length) ? (
        <div className="mt-3 text-xs">
          <p><b>Résultat du déploiement</b> : {dep.statut}{dep.erreur ? ` — ${dep.erreur}` : ""}</p>
          <DataTable rows={(dep.agents ?? []).map((y: R) => ({ Composant: y.nom, Appel: "@" + y.handle, Identifiant: y.agent_id, Réutilisé: y.reutilise ? "oui" : "" }))} columns={["Composant", "Appel", "Identifiant", "Réutilisé"].map((k) => ({ key: k, label: k }))} />
          {checks.length > 0 && <Note tone={checks.every((c) => c.ok) ? "ok" : "warn"}>Interactions contrôlées : {checks.filter((c) => c.ok).length} / {checks.length} réussies.</Note>}
          {checks.length > 0 && <DataTable rows={checks.map((c) => ({ Contrôle: c.controle, Résultat: c.ok ? "OK" : "Échec", Détail: c.detail }))} columns={["Contrôle", "Résultat", "Détail"].map((k) => ({ key: k, label: k }))} />}
          <p className="text-xxs text-muted">{dep.suite ?? ""} Une fois publiés, HAKIM sollicite les équipes et agents par leur nom d'appel (@).</p>
        </div>
      ) : null}
      {x.owner && <div className="mt-3"><Confirm variant="outline" label="Retirer cette architecture" ask="L'architecture passe au statut retiré ; les agents et équipes déjà créés restent à archiver depuis Mes agents et Équipes. Confirmer le retrait ?" onOk={() => setStatus(x, "retiree", "Architecture retirée.")} /></div>}
    </Section>
  );
}

function DeployTab({ x }: { x: Ctx }) {
  const ref = x.v.ref;
  const tr = x.v.suivi as R[];
  return (
    <>
      <Section title="Feuille de route" accent="ink">
        <Items x={x} kinds={["vague"]} empty="Aucune vague. Validez des éléments de cible, puis demandez à HAKIM de proposer la feuille de route." />
      </Section>
      <Section title="Suivi de la réalisation" accent="orange">
        <p className="mb-1 text-xxs text-muted">Suivi des objets réels liés au plan. Aucune publication automatique : créez ou modifiez les brouillons avec HAKIM, puis reliez-les au plan.</p>
        {tr.length === 0 ? <p className="text-xs text-muted">Aucun élément planifié en vague validée.</p> : (
          <>
            <DataTable rows={tr.map((t) => ({ Vague: t.vague, Ordre: t.ordre, Type: ref.types[t.type] ?? t.type, Élément: t.nom, Mode: ref.modes[t.mode] ?? t.mode, "Objet réel": t.objet_nom || t.objet_id || "—", Statut: ref.suivi[t.statut] ?? t.statut, Action: t.prochaine_action }))}
              columns={["Vague", "Ordre", "Type", "Élément", "Mode", "Objet réel", "Statut", "Action"].map((k) => ({ key: k, label: k }))} />
            {tr.filter((t) => t.statut === "introuvable").map((t) => <Note key={t.nom} tone="warn">{t.nom} : l'objet lié n'est plus visible ({t.objet_id}).</Note>)}
          </>
        )}
      </Section>
      <Deploy x={x} />
    </>
  );
}

/* ---------------------------------------------- Page ------------------------------------------------------------ */
export function TransformationPlan() {
  const { id = "" } = useParams();
  const pid = encodeURIComponent(id);
  const { data, error, loading, reload } = useApi(() => api.get<R>(`tc/plans/${pid}`), [pid]);
  usePageContext({ page: "Transformation Center", ressource: data?.plan?.name }, ["Quelle est la prochaine étape de ce plan ?", "Proposer des opportunités IA pour ce plan"]);
  const [tab, setTab] = useState(0);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const act = (p: Promise<unknown>, okMsg: string) => {
    setBusy(true); setErr(""); setMsg("");
    p.then(() => { setMsg(okMsg); reload(); }).catch((e: Error) => setErr(e.message)).finally(() => setBusy(false));
  };
  const v = data as R | undefined;
  const x: Ctx | null = v ? { v, pid, owner: !!v.proprietaire, act, busy } : null;
  const tabs = (v?.onglets ?? []) as R[];
  const body = [DiscoveryTab, MeshTab, EiaTab, DeployTab];
  const prov = [v?.provenance_decouverte, null, null, null];
  const Body = body[tab];
  return (
    <div>
      <PageHeader crumbs={[{ label: "Accueil", to: "/" }, { label: "TRANSFORM" }, { label: "Transformation Center", to: "/transform/plans" }, { label: v?.plan?.name ?? id }]} title={v?.plan?.name ?? "Plan"}
        subtitle="Du patrimoine de données à l'architecture cible. HAKIM propose, vous décidez ici. Rien n'est créé sans votre validation."
        actions={<Link to={`/transform/plans/${pid}/workforce`}><Button size="sm" variant="outline">AI Workforce</Button></Link>} />
      <Status loading={loading} error={error} />
      {msg && <Note tone="ok">{msg}</Note>}
      {err && <Note tone="warn">{err}</Note>}
      {x && v && (
        <>
          {!x.owner && <Note>Plan de {v.plan.owner} : consultation seule (seul le propriétaire le modifie et décide).</Note>}
          <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
            {(v.etapes as R[]).map((s, n) => <div key={n} className="rounded-md border border-hair p-2 text-xs"><p className="text-xxs text-muted">{n + 1} · {s.libelle}</p><p className="font-semibold">{s.statut_libelle}</p></div>)}
          </div>
          <p className="mt-1 text-xxs text-muted">Démarche : Data Discovery, Data Mesh Architecture, EIA Architecture, Deployment. L'Enterprise Architect (AG10) conçoit, l'Engineering & Builder (AG09) déploie, HAKIM supervise, vous validez.</p>
          <Note tone="ai"><b>Prochaine action</b> : {v.prochaine_action}</Note>
          {(v.coherence as string[]).map((w, n) => <Note key={n} tone="warn">{w}</Note>)}
          <div className="mt-2 flex flex-wrap gap-1 border-b border-hair">
            {tabs.map((t, n) => <button key={n} type="button" onClick={() => setTab(n)} className={`rounded-t-md px-3 py-1.5 text-xs ${tab === n ? "border border-b-0 border-hair bg-white font-semibold" : "text-muted"}`}>{t.index} · {t.label}{t.valide ? " (validé)" : ""}</button>)}
          </div>
          <div className="mt-2">
            {tabs[tab] && <TabHeader tab={tabs[tab]} x={x} prov={prov[tab]} />}
            <Body x={x} />
          </div>
        </>
      )}
    </div>
  );
}
