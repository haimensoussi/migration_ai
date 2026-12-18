/** C03-C04 : EIA Factory native du Workspace. Le Workspace porte ses étapes (Discovery, AI Workforce Architecture,
 *  Simulation & Validation, Build & Deploy) ; les composants existants (AiWorkforceView, routes /api/tc) sont montés
 *  sur son moteur technique (`factory_id`), jamais présenté comme un plan. C06 : panneau GROW de l'AI Strategy & Growth
 *  Manager (7 livrables calculés, nature affichée). Aucune règle ni valeur n'est calculée ici. */
/* eslint-disable @typescript-eslint/no-explicit-any */
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { DataTable, Note, Section, Status, scrollToElement, useApi } from "@/components/common/kit";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { AiWorkforceView } from "@/pages/AiWorkforce";
import { WorkspaceMissions } from "@/components/workspace/WorkspaceMissions";
import { Confirm } from "@/pages/TransformationPlan";
import { BackendActions, PerimeterPanel, WorkforceBuilderPanel } from "@/components/workspace/UniversalBuild";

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
          {list.map((c) => <option key={c.id} value={c.id} disabled={!c.decouverte} className={c.decouverte ? "" : "text-muted"}>{c.nom}{c.decouverte ? "" : " — disponible en v2"}</option>)}
        </select>
        <Confirm label="Initialiser l'EIA Factory" ask="Créer l'espace de conception de ce Workspace ?"
          onOk={() => { setErr(""); api.post(`workspaces/${enc(wid)}/factory/init`, { connexion: cx }).then(onDone).catch((e: Error) => setErr(e.message)); }} />
      </div>
      {list.some((c) => !c.decouverte) && <p className="mt-1 text-xxs text-muted">v1 : seule la connexion Unity Catalog permet la découverte. Les autres connexions sont affichées pour information et seront disponibles en v2.</p>}
      {list.filter((c) => !c.decouverte).map((c) => <p key={c.id} className="text-xxs text-muted opacity-70">{c.nom} (v2) : {c.detail}</p>)}
      {err && <Note tone="warn">{err}</Note>}
    </Section>
  );
}

/** G/B : progression des opérations longues (étape en cours et temps écoulé réels, sans pourcentage inventé). */
function Progress({ label, hint }: { label: string; hint: string }) {
  const [s, setS] = useState(0);
  useEffect(() => {
    setS(0);
    const t = window.setInterval(() => setS((x) => x + 1), 1000);
    return () => window.clearInterval(t);
  }, [label]);
  return (
    <p className="mt-2 border-l-2 border-ink pl-2 text-xs" role="status">
      En cours : {label} · {s} s écoulées{hint ? ` · ${hint}` : ""}
    </p>
  );
}

/** B : vue unique de mise en service — étapes restantes, responsable, validation requise, droit d'agir. */
function GoLive({ m, wid, name, onActivate }: { m: R | null; wid: string; name: string; onActivate: () => void }) {
  if (!m) return null;
  // Recette UX (SC05) : chaque étape restante ouvre l'écran où elle se fait, sans contourner la validation.
  const ctx = `workspace=${enc(wid)}&from=BUILD&wsn=${enc(name)}`;
  const go = (r: R) => {
    if (r.etat === "fait") return "—";
    if (r.id === "publication") {
      const bl = (r.blocages ?? []) as string[];
      const needAgents = bl.some((b) => /publié/.test(b));
      const needTest = bl.some((b) => /test/i.test(b));
      return (
        <span className="flex flex-col gap-0.5">
          {needAgents && <Link className="underline" to={`/resources/agents?${ctx}`}>1 · Soumettre puis publier les AI Employees (boutons Soumettre / Publier)</Link>}
          {needAgents && <Link className="underline" to={`/governance/validation?${ctx}`}>2 · Valider les demandes de publication</Link>}
          {needTest && <Link className="underline" to={`/transform/eia-factory?tab=${enc("Team Designer")}&${ctx}`}>3 · Tester l'AI Team (test multi-agents)</Link>}
          <Link className="underline" to={`/governance/validation?${ctx}`}>{bl.length ? "4 · " : ""}Publier l'AI Team (administrateur)</Link>
        </span>
      );
    }
    if (r.id === "activation") return r.etat === "bloque" ? "après la publication" : <button type="button" className="underline" onClick={onActivate}>Ouvrir Versions et activation</button>;
    return "EIA Factory ci-dessus";
  };
  const ETATS: Record<string, string> = { fait: "fait", a_faire: "à faire", bloque: "en attente de l'étape précédente" };
  return (
    <Section title="Mise en service" accent={m.operationnelle ? "green" : "orange"}
      right={<span className="text-xxs text-muted">{m.operationnelle ? "AI Workforce opérationnelle" : `Reste : ${(m.reste as string[]).join(" · ")}`}</span>}>
      <DataTable rows={(m.lignes as R[]).map((r, i) => ({
          Étape: `${i + 1} · ${r.titre}`, État: ETATS[r.etat] ?? r.etat, Responsable: r.responsable,
          "Validation requise": r.validation,
          Vous: r.etat === "fait" ? "—" : r.peut_agir ? "vous pouvez agir" : r.etat === "bloque" ? "—" : `action de : ${r.responsable}`,
          Équipes: (r.equipes as R[]).map((t) => `@${t.handle} (${t.statut})`).join(", "),
          _r: r,
        }))}
        columns={[...cols(["Étape", "État", "Responsable", "Validation requise", "Vous", "Équipes"]),
          { key: "_go", label: "Où agir", render: (row: R) => go(row._r as R) }]} />
      {(m.lignes as R[]).filter((r) => (r.blocages ?? []).length).map((r) => (
        <Note key={r.id} tone="warn">Publication bloquée : {(r.blocages as string[]).join(" · ")}</Note>
      ))}
      {!m.operationnelle && <p className="mt-1 text-xxs text-muted">Tant que ces étapes ne sont pas faites, les missions des AI Employees ne sont pas opérationnelles.</p>}
    </Section>
  );
}

/** G : une seule indication « prochaine action » ; le bouton correspondant reste soumis à confirmation (aucune
 *  validation n'est faite à la place de l'utilisateur). */
function NextAction({ d }: { d: R }) {
  // A10.1 : prochaine action décidée par le backend (WF.next_action) ; aucun calcul de transition dans le navigateur.
  const a = (d.prochaine_action ?? null) as R | null;
  const next = a ? `${a.titre} — ${a.detail}` : "";
  if (!next) return null;
  return <p className="mt-2 border-l-2 border-brand-green pl-2 text-xs"><b>Prochaine action</b> : {next} <span className="text-muted">Chaque étape demande votre confirmation.</span></p>;
}

/** Les 4 étapes : chaque action appelle le moteur existant, avec confirmation (décision humaine). */
function Steps({ d, reload }: { d: R; reload: () => void }) {
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [running, setRunning] = useState<{ label: string; hint: string } | null>(null);
  const fid = enc(d.factory_id);
  const st: Record<string, string> = Object.fromEntries((d.etapes as R[]).map((e) => [e.id, e.statut]));
  const arch = (d.architecture ?? {}) as R;
  const HINTS: Record<string, string> = { "Discovery terminée.": "une lecture par schéma (≈ 20 s observées pour 5 tables)",
    "AI Employees construits en brouillon.": "création puis contrôle de chaque AI Employee (≈ 75 s observées pour 7)" };
  const act = (p: Promise<unknown>, ok: string) => {
    setBusy(true); setErr(""); setMsg(""); setRunning({ label: ok.replace(/\.$/, "").replace(" terminée", ""), hint: HINTS[ok] ?? "" });
    p.then(() => { setMsg(ok); reload(); }).catch((e: Error) => setErr(e.message)).finally(() => { setBusy(false); setRunning(null); });
  };
  const owner = !!d.proprietaire;
  // E : droits du rôle (contributeur : Discovery et architecture ; validations réservées au propriétaire)
  const can = (d.droits ?? { discovery: owner, architecture: owner, valider: owner, construire: owner }) as Record<string, boolean>;
  const role = String(d.mon_role ?? "");
  return (
    <Section title="EIA Factory du Workspace" accent="green" right={<span className="text-xxs text-muted">Rien n'est créé, activé ou exécuté sans votre validation · N4 fermé · N5 désactivé</span>}>
      <div className="grid grid-cols-1 gap-2 md:grid-cols-5">
        {(d.etapes as R[]).map((e, n) => (
          <div key={e.id} className={`rounded-md border p-2 text-xs ${e.statut === "fait" ? "border-brand-green" : e.id === d.prochaine_etape ? "border-ink" : "border-hair"}`}>
            <b>{n + 1} · {e.titre}</b> <span className="text-muted">· {STATUT[e.statut] ?? e.statut}</span>
          </div>
        ))}
      </div>
      {(owner || can.discovery) && <NextAction d={d} />}
      {!owner && <p className="mt-1 text-xxs text-muted">Votre rôle : {role || "lecteur"}. {can.discovery ? "Vous pouvez lancer la Discovery et proposer l'architecture ; la validation, la construction et l'activation restent au propriétaire." : "Consultation seulement."}</p>}
      <div className="mt-2 space-y-1 text-xs">
        <p>Domaine : {(d.sources as string[]).length} table(s) · {d.decouverte ? `découverte du ${d.decouverte.date ?? "—"} : ${d.decouverte.tables} table(s), ${d.decouverte.liens} lien(s) probable(s)` : "Discovery à lancer"}</p>
        {d.workforce && <p>AI Workforce : {d.workforce.employes} AI Employees · {d.workforce.managers} AI Manager(s) · {d.workforce.missions} missions · {d.workforce.livrables} livrables · version {d.workforce.version} ({d.workforce.statut})</p>}
      </div>
      <PerimeterPanel d={d} reload={reload} />
      {/* A10.1 : boutons renvoyés par le backend (état réel + droits). Ancien rendu conservé en repli si `actions` absent. */}
      {Array.isArray(d.actions) && <BackendActions actions={d.actions as R[]} busy={busy} run={act} />}
      {!Array.isArray(d.actions) && (owner || can.discovery || can.architecture) && (
        <div className="mt-2 flex flex-wrap gap-2">
          {can.discovery && <Confirm label={d.decouverte ? "Relancer la Discovery" : "Lancer la Discovery"} disabled={busy} variant={d.decouverte ? "outline" : undefined}
            ask="Découvrir les tables du domaine avec vos droits (lecture seule) ?"
            onOk={() => act(api.post(`workspaces/${enc(d.workspace_id)}/factory/discover`), "Discovery terminée.")} />}
          {can.architecture && st.discovery === "fait" && (!arch.statut || arch.statut === "brouillon") && (
            <Confirm label={arch.statut ? "Recalculer le découpage" : "Proposer l'architecture (AG10)"} disabled={busy} variant="outline"
              ask="AG10 propose le découpage des données en domaines ?"
              onOk={() => act(api.post(`tc/plans/${fid}/mesh`, { entreprise: d.nom }), "Découpage proposé.")} />
          )}
          {can.valider && arch.statut === "brouillon" && (
            <Confirm label="Valider le découpage" disabled={busy} ask="Valider le découpage des données ?"
              onOk={() => act(api.post(`tc/plans/${fid}/arch/status`, { status: "mesh_valide" }), "Découpage validé.")} />
          )}
          {can.architecture && arch.statut === "mesh_valide" && (
            <Confirm label={st.architecture === "fait" ? "Reconcevoir l'AI Workforce" : "Concevoir l'AI Workforce (AG10)"} disabled={busy}
              variant={st.architecture === "fait" ? "outline" : undefined}
              ask="Concevoir les AI Employees propres à ce Workspace (un AI Strategy & Growth Manager mutualisé) ?"
              onOk={() => act(api.post(`tc/plans/${fid}/eia/design`, { filiere: "Transverse", mutualiser: ["AG03"], reutiliser: false }), "AI Workforce conçue : construisez la WorkforceSpec ci-dessous.")} />
          )}
          {can.valider && arch.statut === "mesh_valide" && d.workforce && (
            <Confirm label="Valider l'organisation" disabled={busy} ask="Valider l'organisation (Simulation & Validation) ?"
              onOk={() => act(api.post(`tc/plans/${fid}/arch/status`, { status: "eia_valide" }), "Organisation validée.")} />
          )}
          {can.construire && arch.statut === "eia_valide" && (
            <Confirm label="Construire les AI Employees (brouillons)" disabled={busy || !(d.agents_deployables ?? []).length}
              ask="Créer en brouillon les AI Employees et AI Teams de ce Workspace ? Ils ne seront actifs qu'après activation autorisée."
              onOk={() => act(api.post(`tc/plans/${fid}/deploy`, { selection: d.agents_deployables }), "AI Employees construits en brouillon.")} />
          )}
        </div>
      )}
      {running && <Progress label={running.label} hint={running.hint} />}
      {msg && <Note tone="ok">{msg}</Note>}
      {err && <Note tone="warn">{err}</Note>}
    </Section>
  );
}

/** C : KPI principal du Workspace, choisi parmi les candidats et validé par le propriétaire (jamais automatique). */
export function KpiPrincipal({ wid, onChange }: { wid: string; onChange?: () => void }) {
  const [n, setN] = useState(0);
  const k = useApi(() => api.get<R>(`workspaces/${enc(wid)}/kpi`), [wid, n]);
  const [pick, setPick] = useState("");
  const [res, setRes] = useState<R | null>(null);
  const [err, setErr] = useState("");
  const d = k.data as R | null;
  const p = d?.principal as R | null;
  const cands = ((d?.candidats ?? []) as R[]);
  const alt = (res?.alternatives ?? d?.alternatives) as R | undefined;
  const save = () => {
    setErr(""); setRes(null);
    api.post<R>(`workspaces/${enc(wid)}/kpi`, { kpi: pick }).then((r) => { setRes(r); if (r.valide) { setN(n + 1); onChange?.(); } }).catch((e: Error) => setErr(e.message));
  };
  return (
    <div className="rounded-md border border-hair p-2 text-xs">
      <Status loading={k.loading && !d} error={k.error} />
      {d && (
        <>
          <p><b>KPI principal du Workspace</b> : {p ? `${p.label} · validé par ${p.valide_par} le ${String(p.valide_le).slice(0, 10)} · ${p.historique_mois} mois d'historique` : "non choisi — GROW reste bloqué tant qu'il n'est pas validé."}</p>
          {d.info && <p className="text-muted">{d.info}</p>}
          {d.modifiable && cands.length > 0 && (
            <div className="mt-1 flex flex-wrap items-center gap-2">
              <select value={pick} onChange={(e) => setPick(e.target.value)} className="rounded border border-hair px-1 py-0.5">
                <option value="">Choisir un KPI candidat…</option>
                {cands.map((c) => <option key={c.id} value={c.id}>{c.libelle} · {c.historique_mois} mois{c.eligible ? "" : " (historique insuffisant)"}</option>)}
              </select>
              <Confirm label={p ? "Remplacer le KPI principal" : "Valider ce KPI principal"} disabled={!pick} variant={p ? "outline" : undefined}
                ask="Valider ce KPI comme KPI principal du Workspace ? Ce choix est enregistré à votre nom." onOk={save} />
            </div>
          )}
          {res && !res.valide && <Note tone="warn">{res.raison}</Note>}
          {res?.valide && (res.avertissements as string[]).map((a) => <p key={a} className="text-xxs text-muted">{a}</p>)}
          {alt && ((alt.kpi as R[]).length > 0 || (alt.schemas as string[]).length > 0) && (
            <div className="mt-1 text-xxs">
              {(alt.kpi as R[]).length > 0 && <p>Autres KPI possibles : {(alt.kpi as R[]).map((a) => `${a.libelle} (${a.historique_mois} mois)`).join(" · ")}</p>}
              {(alt.schemas as string[]).length > 0 && <p>Schémas du même domaine que vous pouvez lire (à ajouter au Workspace) : {(alt.schemas as string[]).join(" · ")}</p>}
            </div>
          )}
          {err && <Note tone="warn">{err}</Note>}
        </>
      )}
    </div>
  );
}

// F : parcours GROW, dans cet ordre (livrables existants de l'AI Strategy & Growth Manager)
const GROW_STEPS = ["Business Assessment", "Growth Opportunities", "Business Forecast", "Strategic Scenarios", "Growth Strategy",
  "Business Development Plan", "Business Impact Assessment"];

/** C06 + F : point d'entrée GROW — AI Strategy & Growth Manager, KPI principal validé, parcours en 7 étapes. */
function StrategyPanel({ wid }: { wid: string }) {
  const [horizon, setHorizon] = useState(6);
  const [res, setRes] = useState<R | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(GROW_STEPS[0]);
  const run = () => {
    setBusy(true); setErr("");
    api.post<R>(`workspaces/${enc(wid)}/factory/strategy`, { horizon }).then(setRes).catch((e: Error) => setErr(e.message)).finally(() => setBusy(false));
  };
  const liv = ((res?.livrables ?? []) as R[]);
  const byName: Record<string, R> = Object.fromEntries(liv.map((x) => [x.nom, x]));
  return (
    <Section title="AI Strategy & Growth Manager" accent="purple" right={<span className="text-xxs text-muted">Valeurs calculées sur vos données · recommandations soumises à décision humaine</span>}>
      <KpiPrincipal wid={wid} onChange={() => setRes(null)} />
      <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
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
          <p className="mt-2 text-xxs text-muted">KPI : {res.kpi?.label} ({res.kpi?.table}) · {res.autonomie}</p>
          <Note tone={(res.enregistres ?? []).length ? "ok" : "warn"}>
            {(res.enregistres ?? []).length} livrable(s) enregistré(s) dans le registre du Workspace, à valider (consultables dans WORK · Business Deliverables)
            {(res.non_enregistres ?? []).length ? ` · non enregistré(s) : ${((res.non_enregistres ?? []) as R[]).map((x) => `${x.nom} (${x.raison})`).join(" ; ")}` : ""}.
          </Note>
          <ol className="mt-2 grid grid-cols-1 gap-1 md:grid-cols-7">
            {GROW_STEPS.map((s, i) => {
              const x = byName[s];
              return (
                <li key={s}>
                  <button type="button" onClick={() => setOpen(s)}
                    className={`h-full w-full rounded-md border p-2 text-left text-xxs ${open === s ? "border-ink bg-white" : "border-hair"}`}>
                    <b>{i + 1} · {s}</b>
                    <span className="block text-muted">{x ? `${NATURE[x.nature] ?? x.nature} · ${x.preuve ?? ""}` : "non produit"}</span>
                  </button>
                </li>
              );
            })}
          </ol>
          <DataTable rows={(res.resume as R[]).map((r) => ({ ...r, Nature: NATURE[r.Nature] ?? r.Nature }))} columns={cols(["Livrable", "Nature", "Preuve", "Statut", "Producteur", "Collaborateur"])}
            onRow={(r) => setOpen(String(r.Livrable))} />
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

const num = (v: unknown) => (typeof v === "number" ? v.toLocaleString("fr-FR", { maximumFractionDigits: 2 }) : v == null ? "—" : String(v));

/** F : Business Cockpit, écran principal de MANAGE (KPI principal, objectifs, écarts, décisions, actions, alertes). */
function BusinessCockpit({ wid }: { wid: string }) {
  const [refresh, setRefresh] = useState(0);
  const c = useApi(() => api.get<R>(`workspaces/${enc(wid)}/business-cockpit${refresh ? "?refresh=true" : ""}`), [wid, refresh]);
  const d = c.data as R | null;
  const s = (d?.situation ?? null) as R | null;
  return (
    <Section title="Business Cockpit" accent="green"
      right={<Button size="sm" variant="outline" disabled={c.loading} onClick={() => setRefresh(refresh + 1)}>Recalculer</Button>}>
      <Status loading={c.loading && !d} error={c.error} />
      {d && (
        <div className="space-y-2 text-xs">
          {!d.ai_workforce?.operationnelle && <Note>AI Workforce non opérationnelle : {((d.ai_workforce?.reste ?? []) as string[]).join(" · ")}. Les chiffres ci-dessous viennent de vos données, pas d'exécutions d'AI Employees.</Note>}
          <p><b>KPI principal</b> : {d.kpi_principal ? d.kpi_principal.label : "non choisi"}{d.kpi_info ? ` — ${d.kpi_info}` : ""}</p>
          {s && (
            <DataTable rows={Object.entries(s).filter(([, v]) => typeof v !== "object" || v === null).map(([k, v]) => ({ Indicateur: k, Valeur: num(v) }))}
              columns={cols(["Indicateur", "Valeur"])} />
          )}
          <p className="font-semibold">Objectifs</p>
          <DataTable rows={(d.objectifs as R[]).map((o) => ({ Objectif: o.objectif, KPI: o.kpi, Statut: o.statut, Cible: num(o.cible), "Réalisé": num(o.realise), "Écart": num(o.ecart), "Écart %": num(o.ecart_pct), Situation: o.situation }))}
            columns={cols(["Objectif", "KPI", "Statut", "Cible", "Réalisé", "Écart", "Écart %", "Situation"])} empty="Aucun objectif dans la WorkforceSpec." />
          <p>Décisions à prendre : <b>{d.decisions?.a_prendre ?? 0}</b> · Actions en cours : <b>{d.actions?.en_cours ?? 0}</b> · Alertes : {d.alertes ? d.alertes.note : "aucune AI Team déployée et configurée"} (détail ci-dessous)</p>
        </div>
      )}
    </Section>
  );
}

/** E : membres du Workspace ; le propriétaire ajoute, change le rôle ou retire (tracé dans le journal). */
export function WorkspaceMembers({ wid }: { wid: string }) {
  const [n, setN] = useState(0);
  const mm = useApi(() => api.get<R>(`workspaces/${enc(wid)}/members`), [wid, n]);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("lecteur");
  const [err, setErr] = useState("");
  const d = mm.data as R | null;
  const manage = !!d?.droits?.gerer_membres;
  const done = () => { setErr(""); setEmail(""); setN(n + 1); };
  const fail = (e: Error) => setErr(e.message);
  const setMember = (e: string, r: string) => api.post(`workspaces/${enc(wid)}/members`, { email: e, role: r }).then(done).catch(fail);
  return (
    <Section title="Membres du Workspace" accent="green"
      right={<span className="text-xxs text-muted">{d ? `Votre rôle : ${d.libelles?.[d.mon_role] ?? d.mon_role ?? "—"}` : ""}</span>}>
      <Status loading={mm.loading && !d} error={mm.error} />
      {d && (
        <div className="space-y-2 text-xs">
          <DataTable rows={(d.membres as R[]).map((x) => ({ Membre: x.email, "Rôle": x.libelle, email: x.email, role: x.role }))}
            columns={[{ key: "Membre", label: "Membre" }, { key: "Rôle", label: "Rôle" },
              ...(manage ? [{ key: "_act", label: "", render: (r: R) => r.role === "proprietaire" ? null : (
                <span className="flex gap-1">
                  <Button size="sm" variant="outline" onClick={() => setMember(r.email, r.role === "contributeur" ? "lecteur" : "contributeur")}>
                    {r.role === "contributeur" ? "Passer lecteur" : "Passer contributeur"}
                  </Button>
                  <Confirm label="Retirer" variant="outline" ask={`Retirer ${r.email} du Workspace ?`}
                    onOk={() => api.post(`workspaces/${enc(wid)}/members/remove`, { email: r.email }).then(done).catch(fail)} />
                </span>) }] : [])]} />
          {manage ? (
            <div className="flex flex-wrap items-center gap-2">
              <input value={email} onChange={(e) => setEmail(e.target.value)} placeholder="prenom.nom@sncf.fr"
                className="rounded border border-hair px-1 py-0.5" aria-label="E-mail du membre" />
              <select value={role} onChange={(e) => setRole(e.target.value)} className="rounded border border-hair px-1 py-0.5">
                {((d.roles ?? []) as string[]).map((r) => <option key={r} value={r}>{d.libelles?.[r] ?? r}</option>)}
              </select>
              <Button size="sm" disabled={!email.trim()} onClick={() => setMember(email, role)}>Ajouter</Button>
            </div>
          ) : <p className="text-muted">La liste des membres est gérée par le propriétaire du Workspace.</p>}
          <p className="text-xxs text-muted">Contributeur : propose objectifs et missions, lance la Discovery et l'architecture. Lecteur : consultation. {d.note}</p>
          {err && <Note tone="warn">{err}</Note>}
        </div>
      )}
    </Section>
  );
}

/** LOT02 : trois parcours BUILD, chacun avec configuration, test, validation et publication (pages existantes). */
function BuildPaths({ d, onOpen }: { d: R; onOpen: (buildTab: number, anchor: string) => void }) {
  const st = Object.fromEntries(((d.etapes ?? []) as R[]).map((e) => [e.id, e.statut]));
  const step = (label: string, to?: string, tab?: [number, string], etat?: string) => (
    <li key={label}>
      {to ? <Link className="underline" to={to}>{label}</Link>
        : tab ? <button type="button" className="underline" onClick={() => onOpen(tab[0], tab[1])}>{label}</button> : label}
      {etat ? <span className="text-muted"> · {STATUT[etat] ?? etat}</span> : null}
    </li>
  );
  return (
    <Section title="Construire : trois parcours" accent="green">
      <div className="grid grid-cols-1 gap-2 text-xs md:grid-cols-3">
        <div className="rounded-md border border-hair p-2">
          <p className="font-semibold">1 · Générer automatiquement mon AI Workforce (EIA Factory)</p>
          <ol className="mt-1 list-decimal pl-4">
            {step("Périmètre des données", undefined, [0, "ws-steps"], st.perimetre)}
            {step("Découverte IA", undefined, [0, "ws-steps"], st.discovery)}
            {step("Proposition de l'AI Architect", undefined, [1, "ws-aiwf"], st.architecture)}
            {step("Tests et modifications", undefined, [2, "ws-aiwf"], st.simulation_validation)}
            {step("Validation et déploiement", undefined, [3, "ws-aiwf"], st.build_deploy)}
            {step("Publication puis activation (Mise en service)", undefined, [3, "ws-golive"])}
          </ol>
        </div>
        <div className="rounded-md border border-hair p-2">
          <p className="font-semibold">2 · Créer ou personnaliser un AI Employee (AI Employee Builder)</p>
          <ol className="mt-1 list-decimal pl-4">
            {step("Créer ou choisir l'AI Employee", "/transform/maker/agents")}
            {step("Configurer : fiche contrat, outils, Skills, connaissances", "/transform/maker/agents")}
            {step("Tester dans l'éditeur de l'AI Employee", "/transform/maker/agents")}
            {step("Soumettre puis valider la publication", "/governance/validation")}
          </ol>
        </div>
        <div className="rounded-md border border-hair p-2">
          <p className="font-semibold">3 · Faire évoluer mon AI Workforce (AI Workforce Builder)</p>
          <ol className="mt-1 list-decimal pl-4">
            {step("Ajouter, modifier, déplacer des AI Employees (version en préparation)", undefined, [0, "ws-wfb"])}
            {step("Modifier l'architecture (organigramme, missions)", undefined, [1, "ws-aiwf"])}
            {step("Composer et tester les AI Teams", `/transform/eia-factory?tab=${encodeURIComponent("Mes équipes")}`)}
            {step("Valider la publication des AI Teams", "/governance/validation")}
            {step("Versions et activation", undefined, [3, "ws-aiwf"])}
          </ol>
        </div>
      </div>
    </Section>
  );
}

/** LOT01 : prochaine action calculée par le backend (règles déterministes, aucun LLM). */
function WsNextAction({ a, wid, tab }: { a: R | null | undefined; wid: string; tab: FactoryTab }) {
  if (!a) return null;
  const here = a.onglet === tab;
  return (
    <div className="mb-2 flex flex-wrap items-center gap-2 rounded-md border border-brand-green bg-white p-2 text-xs">
      <span className="font-semibold">Prochaine action : {a.titre}</span>
      <span className="text-muted">{a.detail}</span>
      {!here && <Link className="underline" to={`/workspaces/${enc(wid)}?tab=${a.onglet}`}>Ouvrir l'onglet {a.onglet}</Link>}
    </div>
  );
}

export function WorkspaceFactory({ wid, tab }: { wid: string; tab: FactoryTab }) {
  const [n, setN] = useState(0);
  const [buildTab, setBuildTab] = useState(0);   // Recette UX : « Ouvrir Versions et activation » bascule sur Build & Deploy
  const f = useApi(() => api.get<R>(`workspaces/${enc(wid)}/factory`), [wid, n]);
  const reload = () => setN(n + 1);
  const d = f.data as R | null;
  if (f.loading && !d) return <Status loading />;
  if (f.error) return <Note tone="warn">EIA Factory indisponible : {f.error}</Note>;
  if (!d) return null;
  if (!d.factory_id) {
    if (tab === "BUILD" && d.proprietaire) return <><WsNextAction a={d.prochaine_action} wid={wid} tab={tab} /><InitCard wid={wid} onDone={reload} /><WorkspaceMembers wid={wid} /></>;
    return <Note>EIA Factory non initialisée : onglet BUILD{d.proprietaire ? "" : " (propriétaire du Workspace)"}.</Note>;
  }
  const view = (initialTab: number) => (
    <AiWorkforceView key={`${tab}-${n}-${initialTab}`} planId={d.factory_id} embedded initialTab={initialTab} onChanged={reload}
      prelude={<Note>Domaine du Workspace : {(d.sources as string[]).join(", ")}</Note>} />
  );
  if (tab === "BUILD") return (
    <>
      <WsNextAction a={d.prochaine_action} wid={wid} tab={tab} />
      <BuildPaths d={d} onOpen={(t, anchor) => { setBuildTab(t); window.setTimeout(() => scrollToElement(document.getElementById(anchor)), 50); }} />
      <div id="ws-steps"><Steps d={d} reload={reload} /></div>
      <div id="ws-golive" />
      <GoLive m={d.mise_en_service ?? null} wid={wid} name={String(d.nom ?? "")}
        onActivate={() => { setBuildTab(3); window.setTimeout(() => scrollToElement(document.getElementById("ws-aiwf")), 50); }} />
      {d.workforce && <div id="ws-wfb"><WorkforceBuilderPanel fid={d.factory_id} rights={d.droits ?? {}} wid={wid} reload={reload} /></div>}
      {((d.etapes ?? []) as R[]).find((e) => e.id === "architecture")?.statut === "fait" && <div id="ws-aiwf">{view(buildTab)}</div>}
      <WorkspaceMembers wid={wid} />
    </>
  );
  if (!d.workforce) return <><WsNextAction a={d.prochaine_action} wid={wid} tab={tab} /><Note>AI Workforce non construite : onglet BUILD, étapes Discovery puis AI Workforce Architecture.</Note></>;
  if (tab === "WORK") {
    const live = d.mise_en_service as R | null;
    const why = live?.operationnelle ? "" : `Disponible après la mise en service : ${((live?.reste ?? ["organisation à valider"]) as string[]).join(" · ")}.`;
    return (
      <>
        <WsNextAction a={d.prochaine_action} wid={wid} tab={tab} />
        <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
          <Button size="sm" disabled={!live?.operationnelle} title={why}
            onClick={() => scrollToElement(document.getElementById("ws-missions"))}>Confier une mission</Button>
          {why && <span className="text-muted">{why}</span>}
        </div>
        <WorkspaceMissions wid={wid} />
        {view(1)}
      </>
    );
  }
  if (tab === "MANAGE") return (
    <>
      <WsNextAction a={d.prochaine_action} wid={wid} tab={tab} />
      <BusinessCockpit wid={wid} />
      <Section title="KPI principal" accent="ink"><KpiPrincipal wid={wid} /></Section>
      {view(4)}
    </>
  );
  return <><WsNextAction a={d.prochaine_action} wid={wid} tab={tab} /><StrategyPanel wid={wid} />{view(2)}</>;
}
