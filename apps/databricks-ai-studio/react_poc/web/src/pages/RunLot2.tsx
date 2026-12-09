/** Lot 2 (RUN) : validation par lot, relance dans HAKIM, politiques, classes d'écriture, nouvelle action, mission,
 *  bilans et enseignements. Toutes les règles restent dans le Core ; chaque écriture est confirmée explicitement. */
import { useState } from "react";
import { DataTable, Note, Section, useApi } from "@/components/common/kit";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useStore } from "@/lib/store";

type Row = Record<string, unknown>;
const SELECT = "rounded-md border border-hair px-2 py-1 text-xs";

/** Pré-remplit la saisie de HAKIM sans envoyer (l'utilisateur relit, envoie, puis confirme l'action dans HAKIM). */
export function prefillHakim(text: string) {
  window.dispatchEvent(new CustomEvent("discovery:hakim-prefill", { detail: text }));
}

function useWrite() {
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const run = (p: Promise<unknown>, ok: string | ((r: never) => string)) => {
    setBusy(true);
    setErr("");
    setMsg("");
    p.then((r) => setMsg(typeof ok === "string" ? ok : ok(r as never)))
      .catch((e: Error) => setErr(e.message))
      .finally(() => setBusy(false));
  };
  const notes = (
    <>
      {msg && <Note tone="ok">{msg}</Note>}
      {err && <Note tone="warn">{err}</Note>}
    </>
  );
  return { run, busy, notes };
}

/* ----------------------------------------------- Centre de décisions ----------------------------------------------- */
export function DecisionExtras({ rows, valideur, onChange }: { rows: Row[]; valideur: boolean; onChange: () => void }) {
  const { setHakimOpen } = useStore();
  const w = useWrite();
  const [sel, setSel] = useState<string[]>([]);
  const [confirm, setConfirm] = useState(false);
  const m1 = rows.filter((r) => r.write_class === "M1" && r.je_peux_valider);
  const relaunch = rows.filter((r) => r.moi_demandeur && (r.status === "validee" || r.status === "variante"));
  const toHakim = (id: string) =>
    api
      .get<{ texte: string }>(`decisions/${encodeURIComponent(id)}/hakim`)
      .then((r) => {
        setHakimOpen(true);
        prefillHakim(r.texte);
      })
      .catch(() => undefined);
  return (
    <>
      {w.notes}
      {valideur && m1.length > 1 && (
        <Section title={`Validation par lot (${m1.length} décisions M1 de faible risque)`} accent="green">
          <div className="flex flex-wrap gap-3 text-xs">
            {m1.map((r) => {
              const id = String(r.decision_id);
              return (
                <label key={id} className="flex items-center gap-1.5">
                  <input type="checkbox" className="accent-brand-green" checked={sel.includes(id)} onChange={(e) => { setConfirm(false); setSel(e.target.checked ? [...sel, id] : sel.filter((x) => x !== id)); }} />
                  {String(r.title)} <span className="text-muted">{id}</span>
                </label>
              );
            })}
          </div>
          <div className="mt-2 flex items-center gap-2">
            {!confirm ? (
              <Button size="sm" disabled={!sel.length || w.busy} onClick={() => setConfirm(true)}>Valider le lot ({sel.length})</Button>
            ) : (
              <>
                <span className="text-xs">Valider {sel.length} décision(s) ?</span>
                <Button size="sm" disabled={w.busy} onClick={() => { setConfirm(false); w.run(api.post("decisions-batch", { ids: sel }).then((r) => { setSel([]); onChange(); return r; }), (r: { validees: number }) => `${r.validees} décision(s) validée(s).`); }}>Confirmer</Button>
                <Button size="sm" variant="ghost" onClick={() => setConfirm(false)}>Annuler</Button>
              </>
            )}
          </div>
        </Section>
      )}
      {relaunch.length > 0 && (
        <Section title="À reprendre dans HAKIM" accent="purple">
          <p className="mb-1 text-xxs text-muted">La demande est pré-remplie dans HAKIM : relisez-la, envoyez-la, puis confirmez. L'action est exécutée une fois, sous votre identité.</p>
          {relaunch.map((r) => (
            <div key={String(r.decision_id)} className="mt-1 flex items-center gap-2 text-xs">
              <span className="flex-1"><b>{String(r.title)}</b> · {String(r.decision_id)}{r.status === "variante" && r.decision_comment ? ` · variante : ${String(r.decision_comment)}` : ""}</span>
              <Button size="sm" variant="outline" onClick={() => void toHakim(String(r.decision_id))}>{r.status === "validee" ? "Relancer dans HAKIM" : "Renvoyer à HAKIM avec le commentaire"}</Button>
            </div>
          ))}
        </Section>
      )}
      {valideur && <PolicyLog />}
      <WriteClasses />
    </>
  );
}

function PolicyLog() {
  const { data, error } = useApi(() => api.get<{ mode: string; decisions: Row[] }>("decisions-policy"));
  return (
    <Section title="Décisions de politique" accent="ink">
      {error && <Note tone="warn">{error}</Note>}
      {data && (
        <>
          <p className="mb-1 text-xxs text-muted">Moteur de politiques : mode « {data.mode} ». Les refus et les actions M sont journalisés.</p>
          <DataTable rows={data.decisions} empty="Aucune décision de politique journalisée." columns={[{ key: "decided_at", label: "Date" }, { key: "principal", label: "Principal" }, { key: "action", label: "Action" }, { key: "resource", label: "Ressource" }, { key: "allowed", label: "Autorisé", render: (r) => (r.allowed ? "oui" : "non") }, { key: "enforced", label: "Appliqué", render: (r) => (r.enforced ? "oui" : "non") }, { key: "policy_id", label: "Politique" }, { key: "reason", label: "Motif" }]} />
        </>
      )}
    </Section>
  );
}

function WriteClasses() {
  const { data, error } = useApi(() => api.get<{ classes: Row[]; outils: Row[] }>("write-classes"));
  const [all, setAll] = useState(false);
  return (
    <Section title="Classes d'écriture" accent="ink" right={<button type="button" className="text-xs underline" onClick={() => setAll(!all)}>{all ? "Masquer les outils" : "Classe de chaque outil"}</button>}>
      {error && <Note tone="warn">{error}</Note>}
      {data && <DataTable rows={data.classes} columns={Object.keys(data.classes[0] ?? {}).map((k) => ({ key: k, label: k }))} />}
      {data && all && <div className="mt-2"><DataTable rows={data.outils} columns={[{ key: "outil", label: "Outil" }, { key: "classe", label: "Classe" }]} /></div>}
    </Section>
  );
}

/* ----------------------------------------------- Action Center ----------------------------------------------------- */
type Form = { decisions: Row[]; validees: Row[]; flux: string[]; workspace: string };

export function ActionForms({ niveaux, types, onChange }: { niveaux: Record<string, string>; types: Record<string, string>; onChange: () => void }) {
  const { data } = useApi(() => api.get<Form>("actions-form"));
  const w = useWrite();
  const [a, setA] = useState({ titre: "", type: Object.keys(types)[0] ?? "", niveau: "N2", decision_id: "", flux_id: "", job_id: 0, parametres: "{}" });
  const [m, setM] = useState({ decision_id: "", titre: "", objectif: "", taches: "" });
  const createAction = () => {
    let parametres: unknown;
    try {
      parametres = JSON.parse(a.parametres || "{}");
    } catch {
      w.run(Promise.reject(new Error("Paramètres : JSON invalide.")), "");
      return;
    }
    w.run(api.post<{ action_id: string; status: string }>("actions", { ...a, parametres }).then((r) => { onChange(); return r; }),
      (r: { action_id: string; status: string }) => `Action ${r.action_id} créée (${r.status})${a.niveau === "N3" ? ", décision à valider dans le Decision Center." : "."}`);
  };
  const createMission = () =>
    w.run(api.post<{ mission_id: string; actions: unknown[] }>("missions", { ...m, decision_id: m.decision_id || String(data?.validees[0]?.decision_id ?? ""), taches: m.taches.split("\n") }).then((r) => { onChange(); return r; }),
      (r: { mission_id: string; actions: unknown[] }) => `Mission ${r.mission_id} créée avec ${r.actions.length} tâche(s) préparée(s).`);
  const dlabel = (d: Row) => `${String(d.decision_id)} · ${String(d.titre ?? "")} (${String(d.statut ?? "")})`;
  return (
    <>
      {w.notes}
      <Section title="Nouvelle action" accent="green">
        <div className="grid gap-2 text-xs md:grid-cols-2">
          <label>Action<Input maxLength={300} value={a.titre} onChange={(e) => setA({ ...a, titre: e.target.value })} /></label>
          <label>Décision d'origine
            <select className={`${SELECT} block w-full`} value={a.decision_id} onChange={(e) => setA({ ...a, decision_id: e.target.value })}>
              <option value="">— aucune (N0 ou N3) —</option>
              {(data?.decisions ?? []).map((d) => <option key={String(d.decision_id)} value={String(d.decision_id)}>{dlabel(d)}</option>)}
            </select>
          </label>
          <label>Type
            <select className={`${SELECT} block w-full`} value={a.type} onChange={(e) => setA({ ...a, type: e.target.value })}>
              {Object.entries(types).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <label>Niveau d'autonomie
            <select className={`${SELECT} block w-full`} value={a.niveau} onChange={(e) => setA({ ...a, niveau: e.target.value })}>
              {Object.entries(niveaux).map(([k, v]) => <option key={k} value={k}>{k} — {v}</option>)}
            </select>
          </label>
          {a.type === "flux" && (
            <label>Flux publié
              <select className={`${SELECT} block w-full`} value={a.flux_id} onChange={(e) => setA({ ...a, flux_id: e.target.value })}>
                <option value="" />
                {(data?.flux ?? []).map((f) => <option key={f} value={f}>{f}</option>)}
              </select>
            </label>
          )}
          {a.type === "job" && <label>Job (liste blanche)<Input type="number" min={0} value={a.job_id} onChange={(e) => setA({ ...a, job_id: Number(e.target.value) })} /></label>}
          <label className="md:col-span-2">Paramètres (JSON)<Textarea value={a.parametres} onChange={(e) => setA({ ...a, parametres: e.target.value })} /></label>
        </div>
        <Button className="mt-2" size="sm" disabled={!a.titre.trim() || w.busy} onClick={createAction}>Créer l'action</Button>
        <p className="mt-1 text-xxs text-muted">Flux et jobs : jamais sans validation. N4 (autonomie encadrée) n'est pas ouvert en V1.</p>
      </Section>
      <Section title="Nouvelle mission" accent="purple">
        <p className="mb-1 text-xxs text-muted">Une décision validée devient une mission ; ses tâches sont préparées (N2) puis soumises une à une.</p>
        {(data?.validees ?? []).length === 0 ? <p className="text-xs text-muted">Aucune décision validée.</p> : (
          <div className="grid gap-2 text-xs md:grid-cols-2">
            <label>Décision validée
              <select className={`${SELECT} block w-full`} value={m.decision_id} onChange={(e) => setM({ ...m, decision_id: e.target.value })}>
                {(data?.validees ?? []).map((d) => <option key={String(d.decision_id)} value={String(d.decision_id)}>{dlabel(d)}</option>)}
              </select>
            </label>
            <label>Mission<Input maxLength={300} value={m.titre} onChange={(e) => setM({ ...m, titre: e.target.value })} /></label>
            <label>Objectif<Textarea value={m.objectif} onChange={(e) => setM({ ...m, objectif: e.target.value })} /></label>
            <label>Tâches (une par ligne)<Textarea value={m.taches} onChange={(e) => setM({ ...m, taches: e.target.value })} /></label>
            <Button size="sm" className="md:col-span-2 justify-self-start" disabled={w.busy} onClick={createMission}>Créer la mission</Button>
          </div>
        )}
      </Section>
    </>
  );
}

/* ----------------------------------------------- Apprentissage ----------------------------------------------------- */
type Bilan = Row & { mission?: string; titre?: string; source_id?: string; evaluable?: boolean; constats?: string[]; prevu?: number; realise?: number; limite?: string };

function ProposeLesson({ bilan, source, types, portees, defaultScope }: { bilan: Bilan; source: "action" | "eia"; types: Record<string, string>; portees: string[]; defaultScope: string }) {
  const w = useWrite();
  const [f, setF] = useState({ titre: String(bilan.titre ?? ""), enseignement: "", type: Object.keys(types)[0] ?? "", portee: defaultScope });
  return (
    <div className="mt-2 grid gap-2 text-xs md:grid-cols-2">
      <label>Titre<Input maxLength={300} value={f.titre} onChange={(e) => setF({ ...f, titre: e.target.value })} /></label>
      <label>Enseignement (une phrase réutilisable)<Input value={f.enseignement} onChange={(e) => setF({ ...f, enseignement: e.target.value })} /></label>
      <label>Type
        <select className={`${SELECT} block w-full`} value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}>
          {Object.entries(types).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </label>
      <label>Portée
        <select className={`${SELECT} block w-full`} value={f.portee} onChange={(e) => setF({ ...f, portee: e.target.value })}>
          {portees.map((p) => <option key={p} value={p}>{p}</option>)}
        </select>
      </label>
      <div className="md:col-span-2">
        <Button size="sm" disabled={!f.enseignement.trim() || w.busy} onClick={() => w.run(api.post<{ lesson_id: string }>("learning-propose", { ...f, source, mission_id: String(bilan.source_id ?? "") }), (r: { lesson_id: string }) => `Enseignement ${r.lesson_id} proposé : il sera validé par un valideur.`)}>Proposer l'enseignement</Button>
        {w.notes}
      </div>
    </div>
  );
}

export function LearningBilans() {
  const { data, error } = useApi(() => api.get<{ bilans: Bilan[]; types: Record<string, string>; portees: string[]; limite: string; workspace: string }>("learning-bilans"));
  const [open, setOpen] = useState<string | null>(null);
  const [mid, setMid] = useState("");
  const [eia, setEia] = useState<Bilan | null>(null);
  const w = useWrite();
  const scope = data ? (data.workspace ? data.portees[0] : data.portees[2] ?? data.portees[0]) : "projet";
  return (
    <Section title="Bilans" accent="green">
      {error && <Note tone="warn">{error}</Note>}
      {data && (
        <>
          <p className="mb-1 text-xxs text-muted">{data.limite}</p>
          <p className="text-xs font-semibold">Missions de l'Action Center</p>
          {data.bilans.length === 0 && <p className="text-xs text-muted">Aucune mission de l'Action Center.</p>}
          {data.bilans.map((b) => {
            const id = String(b.source_id);
            return (
              <div key={id} className="mt-1 rounded-md border border-hair px-2 py-1.5 text-xs">
                <button type="button" className="w-full text-left" onClick={() => setOpen(open === id ? null : id)}>
                  <b>{b.mission}</b> · prévu {String(b.prevu)} · réalisé {String(b.realise)} · {b.evaluable ? "évaluable" : "non terminée"}
                </button>
                {open === id && (
                  <>
                    <p className="mt-1">{(b.constats ?? []).join(" ") || "Aucun constat."}</p>
                    <p className="text-xxs text-muted">Taux de réalisation : {String(b.taux_realisation ?? "—")} · délai moyen : {String(b.delai_moyen_h ?? "—")} h · décision {String(b.decision_id ?? "—")}</p>
                    {b.evaluable && <ProposeLesson bilan={b} source="action" types={data.types} portees={data.portees} defaultScope={scope} />}
                  </>
                )}
              </div>
            );
          })}
          <p className="mt-3 text-xs font-semibold">Missions EIA (bilan LEARN : référence figée vs observation)</p>
          <div className="mt-1 flex items-center gap-2">
            <Input className="h-7 w-72" placeholder="Identifiant de mission EIA clôturée" value={mid} onChange={(e) => setMid(e.target.value)} />
            <Button size="sm" variant="outline" disabled={!mid.trim() || w.busy} onClick={() => w.run(api.post<Bilan>(`eia/missions/${encodeURIComponent(mid.trim())}/bilan`).then((r) => { setEia(r); return r; }), "Bilan calculé.")}>Calculer le bilan</Button>
          </div>
          {w.notes}
          {eia && (
            <div className="mt-1 text-xs">
              <p>{(eia.constats ?? []).join(" ")}</p>
              <p className="text-xxs text-muted">{String(eia.limite ?? "")}</p>
              <ProposeLesson bilan={eia} source="eia" types={data.types} portees={data.portees} defaultScope={scope} />
            </div>
          )}
        </>
      )}
    </Section>
  );
}
