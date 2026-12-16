/** Chat interactif : cycle complet d'une mission dans la conversation, pour tout agent et tout Workspace.
 *  Sélection (Mission Cards) → Configuration (Mission Form) → Exécution réelle (Execution Tracker, SSE) → Résultats
 *  (KPI, graphiques, tableaux via ToolOutputs) → Livrable (Deliverable : consulter, télécharger, valider) → Prochaines
 *  missions → Poursuite de la discussion avec l'AI Employee.
 *  Tout vient des API existantes : GET /api/chat/missions (catalogue du Workspace, même source que WORK et Mission
 *  Center), POST /api/workspaces/{wid}/missions/{id}/run-stream (mêmes contrôles que /run), livrables du registre.
 *  Aucun titre, statut, bouton ni identifiant n'est produit par le modèle. */
/* eslint-disable @typescript-eslint/no-explicit-any */
import { Check, Loader2, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Note, Status, useApi } from "@/components/common/kit";
import { ToolOutputs } from "@/components/hakim/HakimOutputs";
import { Deliverable } from "@/components/workspace/WorkspaceMissions";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/input";
import { api, postSse, type HakimMeshStep } from "@/lib/api";

type R = Record<string, any>;
const enc = encodeURIComponent;

export const MISSION_STATUS: Record<string, { label: string; dot: "green" | "orange" | "purple" | "ink" }> = {
  a_lancer: { label: "à lancer", dot: "green" },
  non_executable: { label: "prérequis manquants", dot: "orange" },
  a_valider: { label: "livrable à valider", dot: "purple" },
  valide: { label: "livrable validé", dot: "green" },
  rejete: { label: "livrable rejeté", dot: "orange" },
};
const STEP_LABEL: Record<string, string> = { preparation: "Contrôle des droits et des prérequis", execution: "Exécution", livrable: "Enregistrement du livrable" };
const TOOL_STATUS: Record<string, string> = { succes: "terminé", erreur: "erreur", refuse: "refusé", en_attente: "en attente de validation", en_cours: "en cours" };

export function Md({ text }: { text: string }) {
  return <div className="dn-md text-xs"><ReactMarkdown remarkPlugins={[remarkGfm]}>{text}</ReactMarkdown></div>;
}

function StatusBadge({ s }: { s: string }) {
  const x = MISSION_STATUS[s] ?? { label: s, dot: "ink" as const };
  return <Badge dot={x.dot}>{x.label}</Badge>;
}

/** Mission Card : titre métier (livrable attendu), AI Employee, statut ; détails techniques repliés. */
function MissionCard({ m, onPrepare }: { m: R; onPrepare: (id: string) => void }) {
  return (
    <div className="rounded-md border border-hair p-2 text-xs">
      <p className="font-semibold">{m.titre}</p>
      <p className="text-xxs text-muted">{m.employe?.nom}</p>
      <div className="mt-1 flex flex-wrap items-center gap-1"><StatusBadge s={m.statut} />{m.confirmation_requise && <Badge dot="orange">confirmation requise</Badge>}</div>
      <details className="mt-1 text-xxs text-muted">
        <summary className="cursor-pointer">Détails</summary>
        <p>Étape {m.etape ?? m.type} · autonomie {m.autonomie} · livrable {m.livrable?.format ?? "—"}</p>
        {m.objectif && <p>Objectif : {m.objectif}</p>}
        <p>Sources : {(m.sources as string[]).map((s) => s.split(".").pop()).join(", ") || "—"}</p>
        {(m.prerequis as string[]).length > 0 && <p>Prérequis manquants : {(m.prerequis as string[]).join(" · ")}</p>}
        <p>Identifiant : {m.id}</p>
      </details>
      <Button size="sm" className="mt-1" disabled={!m.executable} onClick={() => onPrepare(m.id)}>Préparer</Button>
    </div>
  );
}

type Ev = { outil: string; statut: string; etape?: string; libelle?: string; erreur?: string | null };

/** Execution Tracker : étapes réelles du serveur et appels d'outils du runtime, dans l'ordre reçu. */
function Tracker({ events, running, t0 }: { events: Ev[]; running: boolean; t0: number }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!running) return;
    const h = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(h);
  }, [running]);
  const steps = ["preparation", "execution", "livrable"].map((k) => {
    const last = [...events].reverse().find((e) => e.etape === k);
    return { k, label: last?.libelle || STEP_LABEL[k], statut: last?.statut ?? "" };
  });
  const tools = events.filter((e) => !e.etape);
  const icon = (s: string) => s === "succes" ? <Check className="h-3 w-3 text-brand-green" /> : s === "en_cours" && running ? <Loader2 className="h-3 w-3 animate-spin" />
    : s === "erreur" || s === "refuse" ? <X className="h-3 w-3 text-brand-orange" /> : <span className="inline-block h-3 w-3 rounded-full border border-hair" />;
  return (
    <div className="mt-2 rounded-md border border-hair p-2 text-xs">
      <p className="text-xxs text-muted">Suivi de l'exécution{running ? ` · ${Math.round((now - t0) / 1000)} s` : ""}</p>
      <ol className="mt-1 space-y-0.5">
        {steps.map((s) => (
          <li key={s.k}>
            <span className="flex items-center gap-1">{icon(s.statut)}<span className={s.statut ? "" : "text-muted"}>{s.label}</span></span>
            {s.k === "execution" && tools.length > 0 && (
              <ul className="ml-4 text-xxs text-muted">
                {tools.map((t, i) => <li key={i}>{t.outil} : {TOOL_STATUS[t.statut] ?? t.statut}{t.erreur ? ` (${t.erreur})` : ""}</li>)}
              </ul>
            )}
          </li>
        ))}
      </ol>
    </div>
  );
}

/** Mission Form → exécution → résultats → livrable → suite, pour UNE mission du catalogue. */
function MissionRun({ wid, m, all, onPrepare, onContinue, onClose }: {
  wid: string; m: R; all: R[]; onPrepare: (id: string) => void; onContinue?: (agentId: string, nom: string) => void; onClose: () => void;
}) {
  const [demande, setDemande] = useState("");
  const [confirme, setConfirme] = useState(false);
  const [phase, setPhase] = useState<"form" | "run" | "done" | "error">("form");
  const [events, setEvents] = useState<Ev[]>([]);
  const [out, setOut] = useState<R | null>(null);
  const [err, setErr] = useState("");
  const t0 = useRef(0);
  const launch = () => {
    setPhase("run"); setEvents([]); setErr(""); t0.current = Date.now();
    let failed = "";
    postSse(`/api/workspaces/${enc(wid)}/missions/${enc(m.id)}/run-stream`, { demande, confirme }, {
      tool: (ev) => setEvents((x) => [...x, ev as unknown as Ev]),
      error: (msg) => { failed = msg; setErr(msg); setPhase("error"); },
      done: (r) => { setOut(r as unknown as R); setPhase("done"); },
    }).catch((e: Error) => { setErr(e.message); setPhase("error"); })
      .finally(() => { if (failed) setPhase("error"); });
  };
  const next = ((out?.suivantes ?? []) as string[]).map((id) => all.find((x) => x.id === id)).filter(Boolean) as R[];
  return (
    <div className="mt-2 rounded-md border border-brand-purple/40 p-2 text-xs">
      <div className="flex items-center justify-between">
        <p className="font-semibold">{m.titre}</p>
        {phase === "form" && <button type="button" className="text-xxs text-muted underline" onClick={onClose}>Annuler</button>}
      </div>
      <p className="text-xxs text-muted">AI Employee : {m.employe?.nom} ({m.employe?.statut_agent}) · livrable attendu : {m.livrable?.nom ?? "—"} · sources : {(m.sources as string[]).map((s) => s.split(".").pop()).join(", ") || "—"}</p>
      {phase === "form" && (
        <>
          {(m.prerequis as string[]).length > 0 && <Note tone="warn">Prérequis non satisfaits : {(m.prerequis as string[]).join(" · ")}</Note>}
          <Textarea className="mt-1" rows={2} placeholder="Précisions facultatives (période, axe d'analyse…)" value={demande} onChange={(e) => setDemande(e.target.value)} />
          {m.confirmation_requise && (
            <label className="mt-1 flex items-center gap-1"><input type="checkbox" checked={confirme} onChange={(e) => setConfirme(e.target.checked)} />
              Je confirme l'exécution (autonomie {m.autonomie}, validation humaine requise)</label>
          )}
          <div className="mt-1 flex items-center gap-2">
            <Button size="sm" disabled={!m.executable || (m.confirmation_requise && !confirme)} onClick={launch}>Lancer la mission</Button>
            <span className="text-xxs text-muted">Exécutée par l'AI Employee publié, avec vos droits ; aucune action réelle sans validation.</span>
          </div>
        </>
      )}
      {phase !== "form" && <Tracker events={events} running={phase === "run"} t0={t0.current} />}
      {phase === "error" && <Note tone="warn">{err || "Exécution interrompue."} Aucun livrable enregistré.</Note>}
      {phase === "done" && out && (
        <>
          {out.outil_en_attente && <Note tone="warn">Action en attente de validation humaine : {out.outil_en_attente}.</Note>}
          <details open className="mt-2">
            <summary className="cursor-pointer text-xxs text-muted">Réponse de {out.employe} (L0, non calculée)</summary>
            <div className="max-h-96 overflow-auto"><Md text={out.texte || "(vide)"} /></div>
          </details>
          {(out.sorties as HakimMeshStep[] | undefined)?.length ? <ToolOutputs etapes={out.sorties as HakimMeshStep[]} /> : null}
          {out.livrable?.ref && <Deliverable wid={wid} ref_={out.livrable.ref} onChanged={() => undefined} />}
          <div className="mt-2 flex flex-wrap items-center gap-1">
            {onContinue && out.agent_id && <Button size="sm" onClick={() => onContinue(out.agent_id, out.employe)}>Poursuivre avec {out.employe}</Button>}
            {next.map((x) => <Button key={x.id} size="sm" variant="outline" onClick={() => onPrepare(x.id)}>Préparer : {x.titre}</Button>)}
          </div>
          {next.length > 0 && <p className="text-xxs text-muted">Prochaines missions : étapes suivantes du cycle, lues dans le catalogue du Workspace.</p>}
        </>
      )}
    </div>
  );
}

/** Bloc « missions » du Chat : affichage compact (une mission par AI Employee), liste complète à la demande. */
export function MissionsBlock({ agentId, workspaceId, onContinue, narrow = false }: {
  agentId?: string; workspaceId?: string; onContinue?: (agentId: string, nom: string) => void;
  /** Panneau étroit (HAKIM) : cartes sur une colonne. */
  narrow?: boolean;
}) {
  const q = useApi(() => api.get<R>(`chat/missions?agent_id=${enc(agentId ?? "")}&workspace_id=${enc(workspaceId ?? "")}`), [agentId, workspaceId]);
  const [all, setAll] = useState(false);
  const [runs, setRuns] = useState<{ key: number; id: string }[]>([]);
  const v = q.data?.vue as R | null | undefined;
  const missions = (v?.missions ?? []) as R[];
  const shown = all ? missions : missions.filter((m) => (v?.principales ?? []).includes(m.id));
  const prepare = (id: string) => setRuns((r) => [...r, { key: Date.now(), id }]);
  const groups = [...new Set(missions.map((m) => m.employe?.nom as string))];
  return (
    <div className="mt-2 rounded-md border border-hair bg-white p-2">
      <Status loading={q.loading} error={q.error} />
      {q.data && !v && <Note>{q.data.message}</Note>}
      {v && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs font-semibold">Missions et livrables · {q.data?.workspace}</p>
            <span className="text-xxs text-muted">{v.compteurs.definies} missions · {v.compteurs.executables} exécutables · {v.compteurs.executees} exécutées</span>
          </div>
          {!v.version_active && <Note tone="warn">Version de l'AI Workforce non activée : missions visibles mais pas encore exécutables.</Note>}
          {!all ? (
            <div className={narrow ? "mt-1 grid grid-cols-1 gap-2" : "mt-1 grid grid-cols-1 gap-2 md:grid-cols-3"}>
              {shown.map((m) => <MissionCard key={m.id} m={m} onPrepare={prepare} />)}
            </div>
          ) : (
            <div className="mt-1 space-y-1">
              {groups.map((g) => (
                <div key={g}>
                  <p className="text-xxs font-semibold text-muted">{g}</p>
                  {missions.filter((m) => m.employe?.nom === g).map((m) => (
                    <div key={m.id} className="flex flex-wrap items-center gap-2 border-b border-hair py-0.5 text-xs">
                      <span className="min-w-0 flex-1">{m.titre}</span>
                      <StatusBadge s={m.statut} />
                      <span className="text-xxs text-muted">{m.etape} · {m.autonomie}</span>
                      <Button size="sm" variant="outline" disabled={!m.executable} onClick={() => prepare(m.id)}>Préparer</Button>
                    </div>
                  ))}
                </div>
              ))}
            </div>
          )}
          {missions.length > shown.length || all ? (
            <button type="button" className="mt-1 text-xxs underline" onClick={() => setAll(!all)}>
              {all ? "Affichage compact" : `Voir les ${missions.length} missions`}
            </button>
          ) : null}
          {runs.map((r) => {
            const m = missions.find((x) => x.id === r.id);
            return m ? <MissionRun key={r.key} wid={q.data?.workspace_id} m={m} all={missions} onPrepare={prepare} onContinue={onContinue}
              onClose={() => setRuns((x) => x.filter((y) => y.key !== r.key))} /> : null;
          })}
        </>
      )}
    </div>
  );
}
