/** Lot 4 : Knowledge Center en six onglets (Collections, Documents, Recherche citée, Analyse documentaire,
 *  Évaluation, Knowledge Agent). Droits, citations et anti-fuite restent dans le Core. */
/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from "react";
import { DataTable, Note, PageHeader, Section, Status, useApi } from "@/components/common/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { usePageContext, useStore } from "@/lib/store";
import { prefillHakim } from "@/pages/RunLot2";
import { Confirm, SEL } from "@/pages/TransformationPlan";

type R = Record<string, any>;
const STATUS: Record<string, string> = { depose: "Déposé", indexe: "Indexé", erreur: "Erreur", supprime: "Supprimé", inchange: "Inchangé", echec: "Échec" };
const TABS = ["Collections", "Documents", "Recherche citée", "Analyse documentaire", "Évaluation", "Knowledge Agent"];
type X = { v: R; act: (p: Promise<unknown>, ok: string | ((r: any) => string)) => void; busy: boolean };

function Picker({ cols, value, onChange }: { cols: R[]; value: string[]; onChange: (v: string[]) => void }) {
  return (
    <div className="flex flex-wrap gap-2 text-xs">
      {cols.map((c) => <label key={c.collection_id} className="flex items-center gap-1"><input type="checkbox" className="accent-brand-green" checked={value.includes(c.collection_id)} onChange={(e) => onChange(e.target.checked ? [...value, c.collection_id] : value.filter((y) => y !== c.collection_id))} />{c.name}</label>)}
    </div>
  );
}

function toHakim(setOpen: (b: boolean) => void, text: string) {
  setOpen(true);
  prefillHakim(text);
}

/* F110 */
function Collections({ x }: { x: X }) {
  const [f, setF] = useState({ name: "", description: "", visibility: x.v.workspace ? "workspace" : "prive" });
  const cols = x.v.collections as R[];
  return (
    <>
      <Section title={`Collections (${cols.length})`} accent="green">
        <DataTable rows={cols.map((c) => ({ Collection: c.name, Visibilité: x.v.visibilites[c.visibility] ?? c.visibility, Workspace: c.workspace_key || "—", Propriétaire: c.owner, Identifiant: c.collection_id }))} empty="Aucune collection accessible." columns={["Collection", "Visibilité", "Workspace", "Propriétaire", "Identifiant"].map((k) => ({ key: k, label: k }))} />
      </Section>
      <Section title="Nouvelle collection" accent="purple">
        <div className="grid gap-2 text-xs md:grid-cols-3">
          <label>Nom<Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
          <label>Description<Input value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></label>
          <label>Visibilité<select className={`${SEL} block w-full`} value={f.visibility} onChange={(e) => setF({ ...f, visibility: e.target.value })}>{Object.entries(x.v.visibilites as Record<string, string>).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
        </div>
        <p className="mt-1 text-xxs text-muted">Workspace : membres du Workspace actif ; Entreprise : tous les utilisateurs.</p>
        <Button className="mt-2" size="sm" disabled={!f.name.trim() || x.busy} onClick={() => x.act(api.post("kc/collections", f), `Collection créée : ${f.name}.`)}>Créer</Button>
      </Section>
    </>
  );
}

/* F111 */
const readB64 = (file: File) => new Promise<string>((ok, ko) => {
  const r = new FileReader();
  r.onload = () => ok(String(r.result).split(",")[1] ?? "");
  r.onerror = () => ko(r.error);
  r.readAsDataURL(file);
});

function Documents({ x }: { x: X }) {
  const cols = x.v.collections as R[];
  const [cid, setCid] = useState<string>(cols[0]?.collection_id ?? "");
  const [files, setFiles] = useState<File[]>([]);
  const [sel, setSel] = useState("");
  const docs = useApi(() => (cid ? api.get<R[]>(`kc/collections/${encodeURIComponent(cid)}/documents`) : Promise.resolve([] as R[])), [cid, x.busy]);
  if (!cols.length) return <Note>Créez d'abord une collection.</Note>;
  const col = cols.find((c) => c.collection_id === cid);
  const list = (docs.data ?? []) as R[];
  const base = `kc/collections/${encodeURIComponent(cid)}`;
  const upload = () => x.act(Promise.all(files.map(async (f) => ({ name: f.name, content_b64: await readB64(f) }))).then((fs) => api.post<{ resultats: R[] }>(`${base}/upload`, { files: fs })).then((r) => { setFiles([]); return r; }),
    (r: { resultats: R[] }) => r.resultats.map((y) => `${y.fichier} : ${STATUS[y.statut] ?? y.statut}${y.passages ? ` (${y.passages} passages)` : y.detail ? ` — ${y.detail}` : ""}`).join(" · "));
  return (
    <Section title="Documents" accent="green">
      <select className={SEL} value={cid} onChange={(e) => { setCid(e.target.value); setSel(""); }}>{cols.map((c) => <option key={c.collection_id} value={c.collection_id}>{c.name}</option>)}</select>
      {docs.error && <Note tone="warn">{docs.error}</Note>}
      <div className="mt-2"><DataTable rows={list.map((d) => ({ Document: d.file_name, Format: d.format, Statut: STATUS[d.status] ?? d.status, Passages: d.chunks, Erreur: d.error ?? "", "Déposé par": d.uploaded_by, Identifiant: d.doc_id }))} empty="Aucun document." columns={["Document", "Format", "Statut", "Passages", "Erreur", "Déposé par", "Identifiant"].map((k) => ({ key: k, label: k }))} /></div>
      {col?.modifiable ? (
        <div className="mt-2 text-xs">
          <input type="file" multiple accept={(x.v.formats as string[]).join(",")} onChange={(e) => setFiles(Array.from(e.target.files ?? []))} />
          <Button className="ml-2" size="sm" disabled={!files.length || x.busy} onClick={upload}>Déposer et indexer ({files.length})</Button>
          {list.length > 0 && (
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <select className={SEL} value={sel} onChange={(e) => setSel(e.target.value)}><option value="">— document —</option>{list.map((d) => <option key={d.doc_id} value={d.doc_id}>{d.file_name}</option>)}</select>
              <Button size="sm" variant="outline" disabled={!sel || x.busy} onClick={() => x.act(api.post<R>(`${base}/documents/${encodeURIComponent(sel)}/reindex`), (r: R) => `Réindexation : ${STATUS[r.status] ?? r.status} ${r.error ?? ""}`)}>Réindexer</Button>
              <Confirm variant="outline" label="Supprimer (fichier et passages)" disabled={!sel || x.busy} ask="Supprimer ce document ? Ses passages ne seront plus servis." onOk={() => x.act(fetch(`/api/${base}/documents/${encodeURIComponent(sel)}`, { method: "DELETE" }).then(async (r) => { if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? r.statusText); setSel(""); }), "Document supprimé ; ses passages ne sont plus servis.")} />
            </div>
          )}
        </div>
      ) : <p className="mt-2 text-xxs text-muted">Lecture seule : dépôt réservé au propriétaire et aux membres du Workspace de la collection.</p>}
    </Section>
  );
}

/* F112 */
function Search({ x }: { x: X }) {
  const { setHakimOpen } = useStore();
  const [q, setQ] = useState("");
  const [pick, setPick] = useState<string[]>([]);
  const [k, setK] = useState(5);
  const [rr, setRr] = useState(true);
  const [res, setRes] = useState<R[] | null>(null);
  const [err, setErr] = useState("");
  const go = () => { setErr(""); api.post<{ resultats: R[] }>("kc/search", { question: q, collections: pick, k, rerank: rr }).then((r) => setRes(r.resultats)).catch((e: Error) => setErr(e.message)); };
  return (
    <Section title="Recherche citée" accent="green">
      <div className="flex items-center gap-2"><Input className="h-8 flex-1" placeholder="Question" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && q.trim() && go()} /><Button size="sm" disabled={!q.trim()} onClick={go}>Rechercher</Button></div>
      <p className="mt-1 text-xxs text-muted">Collections (aucune cochée : toutes celles accessibles)</p>
      <Picker cols={x.v.collections} value={pick} onChange={setPick} />
      <div className="mt-1 flex items-center gap-3 text-xs"><label>Nombre d'extraits <input type="range" min={1} max={10} value={k} onChange={(e) => setK(Number(e.target.value))} /> {k}</label><label className="flex items-center gap-1"><input type="checkbox" className="accent-brand-green" checked={rr} onChange={(e) => setRr(e.target.checked)} />Reranking</label></div>
      {err && <Note tone="warn">{err}</Note>}
      {res && res.length === 0 && <p className="mt-2 text-xs text-muted">Aucun extrait pertinent dans les collections accessibles.</p>}
      {res?.map((r) => <div key={r.ref} className="mt-2 rounded-md border border-hair px-2 py-1.5 text-xs"><b>[{r.ref}] {r.citation}</b> · {r.collection} · score {r.score}<p>{r.extrait}</p>{r.lien && <p className="text-xxs text-muted">{r.lien}</p>}</div>)}
      {res && res.length > 0 && <Button className="mt-2" size="sm" variant="outline" onClick={() => toHakim(setHakimOpen, `Réponds à partir du Knowledge Center, avec citations : ${q}`)}>Répondre avec HAKIM (réponse citée)</Button>}
    </Section>
  );
}

/* F113 */
function Analysis() {
  const { setHakimOpen } = useStore();
  const docs = useApi(() => api.get<R[]>("kc/indexed"));
  const [mode, setMode] = useState<"resume" | "comparaison">("resume");
  const [chosen, setChosen] = useState<string[]>([]);
  const list = (docs.data ?? []) as R[];
  const run = () => {
    const names = chosen.map((id) => list.find((d) => d.doc_id === id)?.file_name).join(", ");
    toHakim(setHakimOpen, `${mode === "resume" ? "Résume" : "Compare"} les documents ${names} (${chosen.join(", ")}) avec analyser_documents, chaque point cité.`);
  };
  return (
    <Section title="Analyse documentaire" accent="purple">
      {docs.error && <Note tone="warn">{docs.error}</Note>}
      <div className="flex gap-3 text-xs">{([["resume", "Résumé"], ["comparaison", "Comparaison"]] as const).map(([k, l]) => <label key={k} className="flex items-center gap-1"><input type="radio" className="accent-brand-green" checked={mode === k} onChange={() => setMode(k)} />{l}</label>)}</div>
      <p className="mt-1 text-xxs text-muted">Documents indexés (5 au maximum)</p>
      <div className="flex flex-wrap gap-2 text-xs">{list.length === 0 && <span className="text-muted">Aucun document indexé.</span>}{list.map((d) => <label key={d.doc_id} className="flex items-center gap-1"><input type="checkbox" className="accent-brand-green" disabled={!chosen.includes(d.doc_id) && chosen.length >= 5} checked={chosen.includes(d.doc_id)} onChange={(e) => setChosen(e.target.checked ? [...chosen, d.doc_id] : chosen.filter((y) => y !== d.doc_id))} />{d.file_name} <span className="text-muted">({d.collection})</span></label>)}</div>
      <Button className="mt-2" size="sm" disabled={!chosen.length} onClick={run}>Analyser avec HAKIM</Button>
      <p className="mt-1 text-xxs text-muted">La demande est pré-remplie dans HAKIM : relisez-la puis envoyez-la.</p>
    </Section>
  );
}

/* F114 */
function Evaluation({ x }: { x: X }) {
  const [jeu, setJeu] = useState<string>((x.v.jeux as string[])[0] ?? "");
  const [cols, setCols] = useState<string[]>([]);
  const [k, setK] = useState(5);
  const [rep, setRep] = useState<R | null>(null);
  const m = rep?.metriques as R | undefined;
  return (
    <Section title="Évaluation" accent="orange">
      <p className="mb-1 text-xxs text-muted">Mesure la qualité de la recherche sur un jeu de référence (question, document et page attendus) : rang du bon passage, citation exacte, couverture, et absence de fuite hors droits. Seuils proposés (à valider par le Data Office) : {JSON.stringify(x.v.seuils)}.</p>
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <label>Jeu de référence <select className={SEL} value={jeu} onChange={(e) => setJeu(e.target.value)}>{(x.v.jeux as string[]).map((s) => <option key={s} value={s}>{s}</option>)}</select></label>
        <label>k <Input className="inline h-7 w-16" type="number" min={1} max={10} value={k} onChange={(e) => setK(Number(e.target.value))} /></label>
      </div>
      <Picker cols={x.v.collections} value={cols} onChange={setCols} />
      <Button className="mt-2" size="sm" disabled={!jeu || !cols.length || x.busy} onClick={() => x.act(api.post<R>("kc/evaluate", { jeu, collections: cols, k }).then((r) => { setRep(r); return r; }), (r: R) => r.evaluation_id ? `Évaluation ${r.evaluation_id} enregistrée.` : `Évaluation non enregistrée : ${r.journal_erreur}`)}>Lancer l'évaluation</Button>
      {m && (
        <div className="mt-2 text-xs">
          {rep?.description && <p className="text-xxs text-muted">{rep.description}</p>}
          <div className="grid grid-cols-5 gap-2">{[["hit@1", m.hit_at_1], [`hit@${m.k}`, m.hit_at_k], ["MRR", m.mrr], ["Couverture", m.couverture_mots], ["Fuites", m.fuites]].map(([l, val]) => <div key={String(l)} className="rounded-md border border-hair p-2"><p className="text-xxs text-muted">{l}</p><p className="font-semibold">{String(val)}</p></div>)}</div>
          <Note tone={m.conforme_aux_seuils_proposes ? "ok" : "warn"}>{m.conforme_aux_seuils_proposes ? "Conforme aux seuils proposés" : "En dessous des seuils proposés"}</Note>
          {(rep?.cas as R[] | undefined)?.length ? <DataTable rows={rep!.cas} columns={Object.keys(rep!.cas[0]).map((key) => ({ key, label: key }))} /> : null}
        </div>
      )}
      {(x.v.historique as R[]).length > 0 && <><p className="mt-3 text-xs font-semibold">Historique</p><DataTable rows={x.v.historique} columns={Object.keys(x.v.historique[0]).map((key) => ({ key, label: key }))} /></>}
    </Section>
  );
}

/* F115 */
function KnowledgeAgent({ x }: { x: X }) {
  const [nom, setNom] = useState("Agent documentaire");
  const [cols, setCols] = useState<string[]>([]);
  return (
    <Section title="Knowledge Agent" accent="purple">
      <p className="mb-1 text-xxs text-muted">Crée en brouillon un agent documentaire relié à vos collections : un seul outil en lecture, réponses citées [document, page], extraits traités comme des données (anti-injection). Il ne voit jamais plus que l'utilisateur qui l'interroge. Publication : circuit de validation habituel.</p>
      <label className="text-xs">Prénom de l'agent <Input className="inline h-7 w-64" maxLength={80} value={nom} onChange={(e) => setNom(e.target.value)} /></label>
      <Picker cols={x.v.collections} value={cols} onChange={setCols} />
      <div className="mt-2"><Confirm label="Créer le Knowledge Agent (brouillon)" disabled={!cols.length || !nom.trim() || x.busy} ask={`Créer « ${nom} » en brouillon ?`} onOk={() => x.act(api.post<R>("kc/agent", { nom, collections: cols }), (r: R) => `Agent ${r.nom} créé en brouillon (${r.agent_id}). Testez-le, puis soumettez-le depuis Agent Builder.`)} /></div>
    </Section>
  );
}

export function KnowledgeCenter() {
  usePageContext({ page: "Knowledge Center" }, ["Quelles collections documentaires puis-je consulter ?", "Résume les documents indexés"]);
  const { data, error, loading, reload } = useApi(() => api.get<R>("kc"));
  const [tab, setTab] = useState(0);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const act: X["act"] = (p, okMsg) => {
    setBusy(true); setErr(""); setMsg("");
    p.then((r) => { setMsg(typeof okMsg === "string" ? okMsg : okMsg(r)); reload(); }).catch((e: Error) => setErr(e.message)).finally(() => setBusy(false));
  };
  const x: X | null = data ? { v: data, act, busy } : null;
  return (
    <div>
      <PageHeader crumbs={[{ label: "Accueil", to: "/" }, { label: "Ressources partagées" }, { label: "Knowledge Center" }]} title="Knowledge Center"
        subtitle="Documents de référence (PDF, Word, PowerPoint, Excel, texte) déposés par collection. Chaque réponse cite ses sources [document, page] ; aucun extrait n'est servi hors des collections auxquelles vous avez accès." />
      <Status loading={loading} error={error} />
      {msg && <Note tone="ok">{msg}</Note>}
      {err && <Note tone="warn">{err}</Note>}
      {x && (
        <>
          <p className="text-xxs text-muted">Moteur de recherche : {x.v.moteur}</p>
          <div className="mt-2 flex flex-wrap gap-1 border-b border-hair">{TABS.map((t, n) => <button key={t} type="button" onClick={() => setTab(n)} className={`rounded-t-md px-3 py-1.5 text-xs ${tab === n ? "border border-b-0 border-hair bg-white font-semibold" : "text-muted"}`}>{t}</button>)}</div>
          <div className="mt-2">
            {tab === 0 && <Collections x={x} />}
            {tab === 1 && <Documents x={x} />}
            {tab === 2 && <Search x={x} />}
            {tab === 3 && <Analysis />}
            {tab === 4 && <Evaluation x={x} />}
            {tab === 5 && <KnowledgeAgent x={x} />}
          </div>
        </>
      )}
    </div>
  );
}
