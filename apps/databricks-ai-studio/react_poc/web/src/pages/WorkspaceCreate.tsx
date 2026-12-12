/** C03 : création d'un Workspace autonome. Nom, domaine métier, connexion, puis tables de plusieurs catalogues et
 *  schémas (sélecteur Unity Catalog existant, droits de l'utilisateur). La Workspace Factory existante propose la
 *  création ; l'utilisateur la valide (décision humaine) ; l'EIA Factory du Workspace est ensuite initialisée. */
/* eslint-disable @typescript-eslint/no-explicit-any */
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Note, PageHeader, Section, Status, useApi } from "@/components/common/kit";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/input";
import { api } from "@/lib/api";
import { usePageContext, useStore } from "@/lib/store";
import { Confirm } from "@/pages/TransformationPlan";

type R = Record<string, any>;
const enc = encodeURIComponent;
const MAX = 30;

export default function WorkspaceCreate() {
  const nav = useNavigate();
  const { reloadShell } = useStore();
  usePageContext({ page: "Nouveau Workspace" }, ["Quelles tables choisir pour mon domaine ?"]);
  const conns = useApi(() => api.get<R>("workspace-factory/connexions"), []);
  const cats = useApi(() => api.get<R>("tc/catalogs"), []);
  const [nom, setNom] = useState("");
  const [domaine, setDomaine] = useState("");
  const [objectifs, setObjectifs] = useState("");
  const [cx, setCx] = useState("databricks-uc");
  const [cat, setCat] = useState("");
  const [sch, setSch] = useState("");
  const [schemas, setSchemas] = useState<string[]>([]);
  const [tables, setTables] = useState<R[]>([]);
  const [sel, setSel] = useState<string[]>([]);
  const [prop, setProp] = useState<R | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setSchemas([]); setSch("");
    if (cat) api.get<string[]>(`tc/catalogs/${enc(cat)}/schemas`).then(setSchemas).catch((e: Error) => setErr(e.message));
  }, [cat]);
  useEffect(() => {
    setTables([]);
    if (cat && sch) api.get<R[]>(`tc/catalogs/${enc(cat)}/schemas/${enc(sch)}/tables`).then(setTables).catch((e: Error) => setErr(e.message));
  }, [cat, sch]);

  const full = (t: string) => `${cat}.${sch}.${t}`;
  const toggle = (f: string) => setSel(sel.includes(f) ? sel.filter((x) => x !== f) : [...sel, f]);
  const conn = ((conns.data?.connexions ?? []) as R[]).find((c) => c.id === cx);
  const ready = nom.trim().length >= 3 && sel.length > 0 && sel.length <= MAX && !!conn?.decouverte;
  const step = async (p: () => Promise<unknown>) => {
    setBusy(true); setErr("");
    try { await p(); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  const propose = () => step(async () => {
    setProp(await api.post<R>("workspaces", { nom: nom.trim(), domaine: domaine.trim(), objectifs, sources: sel.join("\n") }));
  });
  const validate = () => step(async () => {
    const d = await api.post<R>(`proposals/${enc(prop!.proposition)}/decision`, { approuver: true, motif: "Création du Workspace" });
    const wid = d.workspace_id || prop!.workspace_id;
    if (!wid) throw new Error(d.detail || "Workspace non créé.");
    await api.post(`workspaces/${enc(wid)}/factory/init`, { connexion: cx });
    reloadShell();
    nav(`/workspaces/${enc(wid)}?tab=BUILD`);
  });

  return (
    <div>
      <PageHeader crumbs={[{ label: "Accueil", to: "/" }, { label: "Nouveau Workspace" }]} title="Créer un nouveau Workspace"
        subtitle="Un Workspace est autonome : son domaine de données, sa Discovery, son AI Workforce, ses objectifs et ses livrables lui appartiennent." />
      <Section title="1 · Identité" accent="green">
        <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
          <Input placeholder="Nom du Workspace (ex. Sales Intelligence)" value={nom} onChange={(e) => setNom(e.target.value)} />
          <Input placeholder="Domaine métier (ex. Ventes)" value={domaine} onChange={(e) => setDomaine(e.target.value)} />
        </div>
        <Textarea className="mt-2" placeholder="Objectifs (un par ligne, facultatif)" value={objectifs} onChange={(e) => setObjectifs(e.target.value)} />
      </Section>
      <Section title="2 · Connexion">
        <select value={cx} onChange={(e) => setCx(e.target.value)} className="rounded border border-hair px-1 py-0.5 text-xs">
          {((conns.data?.connexions ?? []) as R[]).map((c) => <option key={c.id} value={c.id} disabled={!c.decouverte} className={c.decouverte ? "" : "text-muted"}>{c.nom}{c.decouverte ? "" : " — disponible en v2"}</option>)}
        </select>
        {conn && <p className="mt-1 text-xxs text-muted">{conn.detail}</p>}
      </Section>
      <Section title="3 · Domaine de données" right={<span className="text-xxs text-muted">{sel.length}/{MAX} table(s) · plusieurs catalogues et schémas possibles</span>}>
        <Status loading={cats.loading} error={cats.error} />
        <div className="flex flex-wrap gap-2 text-xs">
          <select value={cat} onChange={(e) => setCat(e.target.value)} className="rounded border border-hair px-1 py-0.5">
            <option value="">Catalogue…</option>
            {Object.keys(cats.data ?? {}).sort().map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
          <select value={sch} onChange={(e) => setSch(e.target.value)} disabled={!cat} className="rounded border border-hair px-1 py-0.5">
            <option value="">Schéma…</option>
            {schemas.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          {tables.length > 0 && <Button size="sm" variant="outline" onClick={() => setSel([...new Set([...sel, ...tables.map((t) => full(t.nom))])].slice(0, MAX))}>Tout ajouter</Button>}
        </div>
        <div className="mt-2 grid max-h-64 grid-cols-1 gap-1 overflow-auto text-xs md:grid-cols-2">
          {tables.map((t) => (
            <label key={t.nom} className="flex items-start gap-1.5" title={t.commentaire}>
              <input type="checkbox" checked={sel.includes(full(t.nom))} onChange={() => toggle(full(t.nom))} className="mt-0.5 accent-brand-green" />
              <span>{t.nom}{t.commentaire ? <span className="text-muted"> · {t.commentaire.slice(0, 80)}</span> : null}</span>
            </label>
          ))}
        </div>
        {sel.length > 0 && (
          <div className="mt-2 text-xxs">
            <b>Sélection :</b>{" "}
            {sel.map((s) => <button key={s} type="button" onClick={() => toggle(s)} className="mr-2 underline" title="Retirer">{s} ×</button>)}
          </div>
        )}
        {sel.length > MAX && <Note tone="warn">{MAX} tables au maximum.</Note>}
      </Section>
      <Section title="4 · Création (validation humaine)" accent="orange">
        {!prop && <Button size="sm" disabled={!ready || busy} onClick={propose}>Proposer la création</Button>}
        {prop && (
          <div className="space-y-1 text-xs">
            <p>Proposition {prop.proposition} · {prop.statut}</p>
            {(prop.blocages ?? []).map((b: string) => <Note key={b} tone="warn">{b}</Note>)}
            {(prop.blocages ?? []).length === 0 && (
              <Confirm label="Valider la création du Workspace" disabled={busy}
                ask="Créer ce Workspace et son EIA Factory ? Seules des métadonnées de l'application sont écrites ; aucune donnée source n'est modifiée."
                onOk={validate} />
            )}
            <Button size="sm" variant="ghost" onClick={() => setProp(null)}>Modifier</Button>
          </div>
        )}
        <Status loading={busy} error={err} />
      </Section>
    </div>
  );
}
