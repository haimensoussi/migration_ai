/** C03-C04 : EIA Factory native du Workspace. Le Workspace porte ses étapes (Discovery, AI Workforce Architecture,
 *  Simulation & Validation, Build & Deploy) ; les composants existants (AiWorkforceView, routes /api/tc) sont montés
 *  sur son moteur technique (`factory_id`), jamais présenté comme un plan. C06 : panneau GROW de l'AI Strategy & Growth
 *  Manager (7 livrables calculés, nature affichée). Aucune règle ni valeur n'est calculée ici. */
/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from "react";
import { DataTable, Note, Section, Status, useApi } from "@/components/common/kit";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { AiWorkforceView } from "@/pages/AiWorkforce";
import { Confirm } from "@/pages/TransformationPlan";

type R = Record<string, any>;
export type FactoryTab = "BUILD" | "WORK" | "MANAGE" | "GROW";
const enc = encodeURIComponent;
const STATUT: Record<string, string> = { fait: "fait", en_cours: "en cours", a_faire: "à faire" };
const NATURE: Record<string, string> = { observe: "Observé", calcule: "Calculé", simulation: "Simulation", recommandation: "Recommandation" };
const cols = (keys: string[]) => keys.map((k) => ({ key: k, label: k }));

function InitCard({ wid, onDone }: { wid: string; onDone: () => void }) {
  const conns = useApi(() => api.get<R>("workspace-factory/connexions"), []);
  const [cx, setCx] = useState("databricks-uc");
  const [err, setErr] = useState("");
  const list = ((conns.data?.connexions ?? []) as R[]);
  return (
    <Section title="EIA Factory du Workspace" accent="green">
      <p className="text-xs">Choisissez la connexion utilisée pour découvrir le domaine de données de ce Workspace.</p>
      <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
        <select value={cx} onChange={(e) => setCx(e.target.value)} className="rounded border border-hair px-1 py-0.5">
          {list.map((c) => <option key={c.id} value={c.id} disabled={!c.decouverte}>{c.nom}{c.decouverte ? "" : " (affichage seul en v1)"}</option>)}
        </select>
        <Confirm label="Initialiser l'EIA Factory" ask="Créer l'espace de conception de ce Workspace ?"
          onOk={() => { setErr(""); api.post(`workspaces/${enc(wid)}/factory/init`, { connexion: cx }).then(onDone).catch((e: Error) => setErr(e.message)); }} />
      </div>
      {list.filter((c) => !c.decouverte).map((c) => <p key={c.id} className="text-xxs text-muted">{c.nom} : {c.detail}</p>)}
      {err && <Note tone="warn">{err}</Note>}
    </Section>
  );
}

/** Les 4 étapes : chaque action appelle le moteur existant, avec confirmation (décision humaine). */
function Steps({ d, reload }: { d: R; reload: () => void }) {
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const fid = enc(d.factory_id);
  const st: Record<string, string> = Object.fromEntries((d.etapes as R[]).map((e) => [e.id, e.statut]));
  const arch = (d.architecture ?? {}) as R;
  const act = (p: Promise<unknown>, ok: string) => {
    setBusy(true); setErr(""); setMsg("");
    p.then(() => { setMsg(ok); reload(); }).catch((e: Error) => setErr(e.message)).finally(() => setBusy(false));
  };
  const owner = !!d.proprietaire;
  return (
    <Section title="EIA Factory du Workspace" accent="green" right={<span className="text-xxs text-muted">Rien n'est créé, activé ou exécuté sans votre validation · N4 fermé · N5 désactivé</span>}>
      <div className="grid grid-cols-1 gap-2 md:grid-cols-4">
        {(d.etapes as R[]).map((e, n) => (
          <div key={e.id} className={`rounded-md border p-2 text-xs ${e.statut === "fait" ? "border-brand-green" : e.id === d.prochaine_etape ? "border-ink" : "border-hair"}`}>
            <b>{n + 1} · {e.titre}</b> <span className="text-muted">· {STATUT[e.statut] ?? e.statut}</span>
          </div>
        ))}
      </div>
      <div className="mt-2 space-y-1 text-xs">
        <p>Domaine : {(d.sources as string[]).length} table(s) · {d.decouverte ? `découverte du ${d.decouverte.date ?? "—"} : ${d.decouverte.tables} table(s), ${d.decouverte.liens} lien(s) probable(s)` : "Discovery à lancer"}</p>
        {d.workforce && <p>AI Workforce : {d.workforce.employes} AI Employees · {d.workforce.managers} AI Manager(s) · {d.workforce.missions} missions · {d.workforce.livrables} livrables · version {d.workforce.version} ({d.workforce.statut})</p>}
      </div>
      {owner && (
        <div className="mt-2 flex flex-wrap gap-2">
          <Confirm label={d.decouverte ? "Relancer la Discovery" : "Lancer la Discovery"} disabled={busy} variant={d.decouverte ? "outline" : undefined}
            ask="Découvrir les tables du domaine avec vos droits (lecture seule) ?"
            onOk={() => act(api.post(`workspaces/${enc(d.workspace_id)}/factory/discover`), "Discovery terminée.")} />
          {st.discovery === "fait" && (!arch.statut || arch.statut === "brouillon") && (
            <Confirm label={arch.statut ? "Recalculer le découpage" : "Proposer l'architecture (AG10)"} disabled={busy} variant="outline"
              ask="AG10 propose le découpage des données en domaines ?"
              onOk={() => act(api.post(`tc/plans/${fid}/mesh`, { entreprise: d.nom }), "Découpage proposé.")} />
          )}
          {arch.statut === "brouillon" && (
            <Confirm label="Valider le découpage" disabled={busy} ask="Valider le découpage des données ?"
              onOk={() => act(api.post(`tc/plans/${fid}/arch/status`, { status: "mesh_valide" }), "Découpage validé.")} />
          )}
          {arch.statut === "mesh_valide" && (
            <Confirm label={st.architecture === "fait" ? "Reconcevoir l'AI Workforce" : "Concevoir l'AI Workforce (AG10)"} disabled={busy}
              variant={st.architecture === "fait" ? "outline" : undefined}
              ask="Concevoir les AI Employees propres à ce Workspace (un AI Strategy & Growth Manager mutualisé) ?"
              onOk={() => act(api.post(`tc/plans/${fid}/eia/design`, { filiere: "Transverse", mutualiser: ["AG03"], reutiliser: false }), "AI Workforce conçue : construisez la WorkforceSpec ci-dessous.")} />
          )}
          {arch.statut === "mesh_valide" && d.workforce && (
            <Confirm label="Valider l'organisation" disabled={busy} ask="Valider l'organisation (Simulation & Validation) ?"
              onOk={() => act(api.post(`tc/plans/${fid}/arch/status`, { status: "eia_valide" }), "Organisation validée.")} />
          )}
          {arch.statut === "eia_valide" && (
            <Confirm label="Construire les AI Employees (brouillons)" disabled={busy || !(d.agents_deployables ?? []).length}
              ask="Créer en brouillon les AI Employees et AI Teams de ce Workspace ? Ils ne seront actifs qu'après activation autorisée."
              onOk={() => act(api.post(`tc/plans/${fid}/deploy`, { selection: d.agents_deployables }), "AI Employees construits en brouillon.")} />
          )}
        </div>
      )}
      {msg && <Note tone="ok">{msg}</Note>}
      {err && <Note tone="warn">{err}</Note>}
    </Section>
  );
}

/** C06 : 7 livrables de l'AI Strategy & Growth Manager, calculés à la demande (lecture seule). */
function StrategyPanel({ wid }: { wid: string }) {
  const [kpi, setKpi] = useState("");
  const [horizon, setHorizon] = useState(6);
  const [res, setRes] = useState<R | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState("");
  const run = () => {
    setBusy(true); setErr("");
    api.post<R>(`workspaces/${enc(wid)}/factory/strategy`, { kpi, horizon }).then(setRes).catch((e: Error) => setErr(e.message)).finally(() => setBusy(false));
  };
  const liv = ((res?.livrables ?? []) as R[]);
  return (
    <Section title="AI Strategy & Growth Manager" accent="purple" right={<span className="text-xxs text-muted">Valeurs calculées sur vos données · recommandations soumises à décision humaine</span>}>
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <select value={kpi} onChange={(e) => setKpi(e.target.value)} className="rounded border border-hair px-1 py-0.5">
          <option value="">KPI le plus pertinent (automatique)</option>
          {((res?.kpi_disponibles ?? []) as R[]).map((k) => <option key={k.id} value={k.id}>{k.libelle}</option>)}
        </select>
        <label className="flex items-center gap-1">Horizon
          <select value={horizon} onChange={(e) => setHorizon(Number(e.target.value))} className="rounded border border-hair px-1 py-0.5">
            {[3, 6, 12].map((h) => <option key={h} value={h}>{h} mois</option>)}
          </select>
        </label>
        <Button size="sm" disabled={busy} onClick={run}>{res ? "Recalculer" : "Produire les 7 livrables"}</Button>
      </div>
      <Status loading={busy} error={err} />
      {res && (
        <>
          <p className="mt-2 text-xxs text-muted">KPI : {res.kpi?.label} ({res.kpi?.table}) · {res.kpi?.statut === "a_valider" ? "définition à valider par le métier" : res.kpi?.statut} · {res.autonomie}</p>
          <DataTable rows={(res.resume as R[]).map((r) => ({ ...r, Nature: NATURE[r.Nature] ?? r.Nature }))} columns={cols(["Livrable", "Nature", "Preuve", "Statut", "Producteur", "Collaborateur"])}
            onRow={(r) => setOpen(open === r.Livrable ? "" : String(r.Livrable))} />
          {liv.filter((x) => x.nom === open).map((x) => (
            <div key={x.cle} className="mt-2 rounded-md border border-hair p-2 text-xs">
              <b>{x.nom}</b> · {NATURE[x.nature]} · {res.natures?.[x.nature]}
              <pre className="mt-1 max-h-96 overflow-auto whitespace-pre-wrap text-xxs">{JSON.stringify(x.contenu, null, 2)}</pre>
              {(x.limites as string[]).map((l) => <p key={l} className="text-xxs text-muted">{l}</p>)}
            </div>
          ))}
        </>
      )}
    </Section>
  );
}

export function WorkspaceFactory({ wid, tab }: { wid: string; tab: FactoryTab }) {
  const [n, setN] = useState(0);
  const f = useApi(() => api.get<R>(`workspaces/${enc(wid)}/factory`), [wid, n]);
  const reload = () => setN(n + 1);
  const d = f.data as R | null;
  if (f.loading && !d) return <Status loading />;
  if (f.error) return <Note tone="warn">EIA Factory indisponible : {f.error}</Note>;
  if (!d) return null;
  if (!d.factory_id) {
    if (tab === "BUILD" && d.proprietaire) return <InitCard wid={wid} onDone={reload} />;
    return <Note>EIA Factory non initialisée : onglet BUILD{d.proprietaire ? "" : " (propriétaire du Workspace)"}.</Note>;
  }
  const view = (initialTab: number) => (
    <AiWorkforceView key={`${tab}-${n}`} planId={d.factory_id} embedded initialTab={initialTab} onChanged={reload}
      prelude={<Note>Domaine du Workspace : {(d.sources as string[]).join(", ")}</Note>} />
  );
  if (tab === "BUILD") return <><Steps d={d} reload={reload} />{d.etapes?.[1]?.statut === "fait" && view(0)}</>;
  if (!d.workforce) return <Note>AI Workforce non construite : onglet BUILD, étapes Discovery puis AI Workforce Architecture.</Note>;
  if (tab === "WORK") return view(1);
  if (tab === "MANAGE") return view(3);
  return <><StrategyPanel wid={wid} />{view(2)}</>;
}
