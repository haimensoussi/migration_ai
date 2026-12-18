/** Universal Workspace — BUILD (A1, A9, A10.1). Composants communs à tous les Workspaces.
 *  - BackendActions : boutons décidés par le backend (`actions` de /api/workspaces/{wid}/factory), aucun calcul ici.
 *  - PerimeterPanel : modification du périmètre par le propriétaire après analyse d'impact.
 *  - WorkforceBuilderPanel : évolution de l'organisation sur une version en préparation (l'active continue de servir). */
/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from "react";
import { Link } from "react-router-dom";
import { Note, Section, Status, useApi } from "@/components/common/kit";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { Confirm } from "@/pages/TransformationPlan";

type R = Record<string, any>;
const enc = encodeURIComponent;
const sel = "rounded border border-hair px-1 py-0.5 text-xs";

/** A10.1 : une action = une route existante, avec confirmation ; désactivée avec motif si le rôle ne le permet pas. */
export function BackendActions({ actions, busy, run }: { actions: R[]; busy: boolean; run: (p: Promise<unknown>, ok: string) => void }) {
  if (!actions.length) return null;
  return (
    <div className="mt-2 flex flex-wrap items-center gap-2">
      {actions.map((a) => a.autorise
        ? <Confirm key={a.code} label={a.libelle} ask={a.question} disabled={busy} variant={a.principal ? undefined : "outline"}
            onOk={() => run(api.post(a.chemin, a.corps), a.succes)} />
        : <span key={a.code} className="flex items-center gap-1"><Button size="sm" variant="outline" disabled>{a.libelle}</Button>
            <span className="text-xxs text-muted">{a.motif}</span></span>)}
    </div>
  );
}

/** A1 : périmètre des données (étape 1). Lecture pour tous ; modification par le propriétaire après analyse d'impact. */
export function PerimeterPanel({ d, reload }: { d: R; reload: () => void }) {
  const cur = (d.sources ?? []) as string[];
  const [open, setOpen] = useState(false);
  const [txt, setTxt] = useState(cur.join("\n"));
  const [imp, setImp] = useState<R | null>(null);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  const can = !!d.droits?.valider;
  const list = () => txt.split(/[\n,;]+/).map((s) => s.trim()).filter(Boolean);
  const path = `workspaces/${enc(d.workspace_id)}/perimetre`;
  const analyse = () => { setErr(""); setMsg(""); api.post<R>(`${path}/impact`, { sources: list() }).then(setImp).catch((e: Error) => { setImp(null); setErr(e.message); }); };
  const save = () => { setErr(""); api.post<R>(path, { sources: list(), confirme: true }).then((r) => { setMsg(r.enregistre ? "Périmètre enregistré : relancez la Découverte IA." : "Périmètre inchangé."); setImp(null); setOpen(false); reload(); }).catch((e: Error) => setErr(e.message)); };
  return (
    <div className="mt-2 rounded-md border border-hair p-2 text-xs">
      <p><b>1 · Périmètre des données</b> : {cur.length} table(s) — {cur.slice(0, 6).join(", ")}{cur.length > 6 ? "…" : ""}</p>
      {can && !open && <button type="button" className="mt-1 underline" onClick={() => setOpen(true)}>Modifier le périmètre</button>}
      {!can && <p className="text-xxs text-muted">Modification réservée au propriétaire du Workspace.</p>}
      {open && (
        <div className="mt-1 space-y-1">
          <textarea value={txt} onChange={(e) => { setTxt(e.target.value); setImp(null); }} rows={5}
            className="w-full rounded border border-hair p-1 font-mono text-xxs" aria-label="Tables du périmètre (catalogue.schéma.table)" />
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="outline" onClick={analyse}>Analyser l'impact</Button>
            {imp && !imp.inchange && <Confirm label="Enregistrer le nouveau périmètre" ask="Enregistrer ce périmètre ? L'organisation active continue de servir ; la Découverte IA sera à relancer." onOk={save} />}
            <Button size="sm" variant="ghost" onClick={() => { setOpen(false); setImp(null); setTxt(cur.join("\n")); }}>Annuler</Button>
          </div>
          {imp && (
            <div className="rounded border border-hair p-1">
              {imp.inchange ? <p>Aucun changement.</p> : <>
                <p>Ajoutées : {(imp.ajoutees as string[]).join(", ") || "aucune"}</p>
                <p>Retirées : {(imp.retirees as string[]).join(", ") || "aucune"}</p>
                <p>AI Employees touchés : {(imp.employes as R[]).map((e) => e.nom || e.id).join(", ") || "aucun"} · missions : {(imp.missions as string[]).length} · KPI : {(imp.kpi as string[]).join(", ") || "aucun"}</p>
                {(imp.consequences as string[]).map((c) => <p key={c} className="text-muted">{c}</p>)}
              </>}
            </div>
          )}
        </div>
      )}
      {msg && <Note tone="ok">{msg}</Note>}
      {err && <Note tone="warn">{err}</Note>}
    </div>
  );
}

/** A9 : AI Workforce Builder — ajouter un AI Employee existant ou nouveau, modifier, déplacer, changer de manager,
 *  retirer ; tests sur la version en préparation ; activation par le propriétaire. */
export function WorkforceBuilderPanel({ fid, rights, wid, reload }: { fid: string; rights: R; wid: string; reload: () => void }) {
  const [n, setN] = useState(0);
  const v = useApi(() => api.get<R>(`tc/plans/${enc(fid)}/workforce/diff`), [fid, n]);
  const ag = useApi(() => api.get<R>("maker/agents"), []);
  const [op, setOp] = useState("ajouter_agent");
  const [f, setF] = useState<R>({});
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  const [test, setTest] = useState<R | null>(null);
  const d = v.data as R | null;
  const can = !!rights?.valider;
  const set = (k: string, val: string) => setF({ ...f, [k]: val });
  const done = (m: string) => { setMsg(m); setErr(""); setN(n + 1); reload(); };
  const fail = (e: Error) => { setErr(e.message); setMsg(""); };
  if (v.loading && !d) return <Status loading />;
  if (v.error) return null;                       // aucune organisation encore construite : rien à faire évoluer
  if (!d) return null;
  const org = d.organisation as R;
  const emps = (org.employes ?? []) as R[];
  const teams = (org.equipes ?? []) as R[];
  const ec = d.ecart as R;
  const used = new Set(emps.map((e) => e.agent_id).filter(Boolean));
  const agents = (((ag.data?.agents ?? []) as R[])).filter((a) => !used.has(a.agent_id));
  const body = (): R => op === "ajouter_agent" ? { op, agent: { agent_id: f.agent, template: f.template }, equipe: f.equipe }
    : op === "modifier" ? { op, employe: f.employe, champs: Object.fromEntries(Object.entries({ nom: f.nom, autonomie: f.autonomie }).filter(([, x]) => x)) }
    : op === "deplacer" ? { op, employe: f.employe, equipe: f.equipe }
    : op === "changer_manager" ? { op, equipe: f.equipe, manager: f.employe }
    : { op, employe: f.employe };
  const ready = op === "ajouter_agent" ? f.agent && f.template && f.equipe : op === "modifier" ? f.employe && (f.nom || f.autonomie)
    : op === "retirer" ? f.employe : f.employe && f.equipe;
  const apply = () => api.post<R>(`tc/plans/${enc(fid)}/workforce/evolve`, { operations: [body()] }).then(() => { setF({}); done("Changement enregistré dans la version en préparation."); }).catch(fail);
  const runTest = () => api.get<R>(`tc/plans/${enc(fid)}/workforce/assessment?version=preparation`).then(setTest).catch(fail);
  const activate = () => api.post<R>(`tc/plans/${enc(fid)}/workforce/activate`).then(() => { setTest(null); done("Nouvelle version activée ; l'ancienne est archivée (retour arrière possible)."); }).catch(fail);
  const empSel = (filter?: (e: R) => boolean) => (
    <select className={sel} value={f.employe ?? ""} onChange={(e) => set("employe", e.target.value)}>
      <option value="">AI Employee…</option>
      {emps.filter(filter ?? (() => true)).map((e) => <option key={e.id} value={e.id}>{e.nom || e.id}{e.role === "manager" ? " (manager)" : ""}</option>)}
    </select>
  );
  const teamSel = (
    <select className={sel} value={f.equipe ?? ""} onChange={(e) => set("equipe", e.target.value)}>
      <option value="">Équipe…</option>
      {teams.map((t) => <option key={t.id} value={t.id}>{t.nom}</option>)}
    </select>
  );
  return (
    <Section title="AI Workforce Builder — faire évoluer l'organisation" accent="purple"
      right={<span className="text-xxs text-muted">Active : v{d.active?.version ?? "—"} · en préparation : {d.preparation ? `v${d.preparation.version}` : "aucune"}</span>}>
      <p className="text-xs">{teams.length} équipe(s) · {emps.length} AI Employees. Les changements vont dans une version en préparation ; l'organisation active continue de servir jusqu'à l'activation.</p>
      {can ? (
        <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
          <select className={sel} value={op} onChange={(e) => { setOp(e.target.value); setF({}); }}>
            <option value="ajouter_agent">Ajouter un AI Employee existant</option>
            <option value="modifier">Modifier un collaborateur</option>
            <option value="deplacer">Déplacer vers une autre équipe</option>
            <option value="changer_manager">Changer le manager d'une équipe</option>
            <option value="retirer">Retirer de la nouvelle version</option>
          </select>
          {op === "ajouter_agent" && <>
            <select className={sel} value={f.agent ?? ""} onChange={(e) => set("agent", e.target.value)}>
              <option value="">AI Employee du catalogue…</option>
              {agents.map((a) => <option key={a.agent_id} value={a.agent_id}>{a.name} ({a.status})</option>)}
            </select>
            <select className={sel} value={f.template ?? ""} onChange={(e) => set("template", e.target.value)}>
              <option value="">Rôle type…</option>
              {((d.modeles ?? []) as R[]).map((m) => <option key={m.code} value={m.code}>{m.code} · {m.nom}</option>)}
            </select>
            {teamSel}
            <Link className="underline" to={`/transform/maker/agents?workspace=${enc(wid)}&from=BUILD`}>Créer un nouvel AI Employee (AI Employee Builder)</Link>
          </>}
          {op === "modifier" && <>
            {empSel()}
            <input className={sel} placeholder="Nouveau nom (optionnel)" value={f.nom ?? ""} onChange={(e) => set("nom", e.target.value)} />
            <select className={sel} value={f.autonomie ?? ""} onChange={(e) => set("autonomie", e.target.value)}>
              <option value="">Autonomie inchangée</option>
              {["N0", "N1", "N2", "N3"].map((x) => <option key={x} value={x}>{x}</option>)}
            </select>
          </>}
          {op === "deplacer" && <>{empSel((e) => e.role !== "manager")}{teamSel}</>}
          {op === "changer_manager" && <>{teamSel}{empSel((e) => e.role !== "manager")}</>}
          {op === "retirer" && empSel((e) => e.role !== "manager" && !e.missions)}
          <Confirm label="Appliquer à la version en préparation" disabled={!ready} ask="Enregistrer ce changement dans la version en préparation (l'active n'est pas modifiée) ?" onOk={apply} />
        </div>
      ) : <p className="mt-1 text-xxs text-muted">Modification réservée au propriétaire du Workspace.</p>}
      {ec?.preparation && (
        <div className="mt-2 rounded border border-hair p-2 text-xs">
          <p><b>Écart avec la version active</b> : {ec.ajoutes.length} ajout(s) · {ec.retires.length} retrait(s) · {ec.modifies.length} modification(s) · {ec.equipes.length} équipe(s) réorganisée(s)</p>
          {((ec.changements ?? []) as R[]).slice(-5).map((c, i) => <p key={i} className="text-xxs text-muted">{String(c.le).slice(0, 16)} · {c.par} · {c.changement}</p>)}
          <div className="mt-1 flex flex-wrap gap-2">
            <Button size="sm" variant="outline" onClick={runTest}>Tester la version en préparation (AI Builder)</Button>
            {rights?.activer && <Confirm label="Activer la nouvelle version" disabled={!test || test.portes_bloquantes_en_echec?.length > 0}
              ask="Activer la version en préparation ? L'actuelle est archivée et peut être restaurée." onOk={activate} />}
          </div>
          {test && <p className="mt-1">Verdict : <b>{test.verdict}</b>{(test.portes_bloquantes_en_echec ?? []).length ? ` · portes bloquantes en échec : ${(test.portes_bloquantes_en_echec as string[]).join(", ")}` : " · aucune porte bloquante en échec"}</p>}
          {!test && rights?.activer && <p className="text-xxs text-muted">L'activation demande d'abord le test de la version en préparation.</p>}
        </div>
      )}
      {msg && <Note tone="ok">{msg}</Note>}
      {err && <Note tone="warn">{err}</Note>}
    </Section>
  );
}
