import { Check, ListChecks, Loader2, Maximize2, PanelRightClose, RotateCcw, Send, Sparkles, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import { Link, useNavigate } from "react-router-dom";
import { MissionsBlock } from "@/components/chat/MissionFlow";
import remarkGfm from "remark-gfm";
import { scrollToEnd } from "@/components/common/kit";
import { MentionTextarea } from "@/components/common/MentionTextarea";
import { ExcelFile, MeshResult, ReportBlock } from "@/components/hakim/HakimOutputs";
import { HakimVisual } from "@/components/hakim/HakimVisual";
import { Badge, statusDot } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { HakimEvent, HakimMessage, HakimState } from "@/lib/api";
import { useStore } from "@/lib/store";
import { cn } from "@/lib/utils";

function Markdown({ text }: { text: string }) {
  return (
    <div className="dn-md">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{text}</ReactMarkdown>
    </div>
  );
}

function Tools({ events }: { events: HakimEvent[] }) {
  if (!events.length) return null;
  return (
    <div className="mt-1.5 flex flex-wrap gap-1">
      {events.map((e, i) => (
        <Badge key={`${e.outil}-${i}`} dot={statusDot(e.statut)} title={e.erreur ?? ""}>
          {e.outil}
        </Badge>
      ))}
    </div>
  );
}

function stepLabel(s: Record<string, unknown>): string {
  return String(s.libelle ?? s.etape ?? s.titre ?? s.description ?? "");
}

function Message({ m, state }: { m: HakimMessage; state: HakimState }) {
  if (m.role === "user") {
    return (
      <div className="ml-8 rounded-lg border border-hair px-3 py-2">
        <p className="dn-label mb-0.5">Vous</p>
        <p className="whitespace-pre-wrap">{m.content}</p>
      </div>
    );
  }
  return (
    <div className="mr-4 rounded-lg border border-hair px-3 py-2">
      <p className="dn-label mb-0.5">HAKIM</p>
      {m.content && <Markdown text={m.content} />}
      {m.steps && m.steps.length > 0 && (
        <ol className="mt-1 list-decimal pl-5 text-xs">
          {m.steps.map((s, i) => (
            <li key={i}>
              {stepLabel(s)} {s.etat ? <span className="text-muted">({String(s.etat)})</span> : null}
            </li>
          ))}
        </ol>
      )}
      <Tools events={m.events ?? []} />
      {m.warning && <p className="mt-1.5 border-l-2 border-brand-orange pl-2 text-xs">{m.warning}</p>}
      {(m.nav ?? []).map((n) =>
        n.route ? (
          <Link key={n.path} to={n.route} className="mt-1 block text-xs underline" title={n.reason}>
            {n.title || n.path}
          </Link>
        ) : (
          <p key={n.path} className="mt-1 text-xxs text-muted">
            {n.detail || `${n.title || n.path} : pas encore disponible.`}
          </p>
        ),
      )}
      {(m.reports ?? []).map((id) => (
        <ReportBlock key={`${state.conversation}-${id}`} id={id} title={state.rapports[id]?.titre ?? ""} />
      ))}
      {(m.visuals ?? []).map((id) => (
        <HakimVisual key={`${state.conversation}-${id}`} id={id} />
      ))}
      {(m.excels ?? []).map((x) => (
        <ExcelFile key={`${state.conversation}-${x.id}`} x={x} />
      ))}
      {(m.mesh ?? []).map((x, i) => (
        <MeshResult key={`${state.conversation}-mesh-${i}`} m={x} />
      ))}
    </div>
  );
}

/** Conversation HAKIM : meme etat pour le panneau droit et la page plein ecran (session serveur partagee). */
export function HakimChat({ variant }: { variant: "panel" | "page" }) {
  const { hakim, live, busy, hakimError, ask, decide, resetHakim, page, suggestions, setHakimOpen } = useStore();
  const [q, setQ] = useState("");
  // Chat interactif : missions du Workspace courant (registre), mêmes composants que la page Chat.
  const [missions, setMissions] = useState(false);
  const navigate = useNavigate();
  const wid = String(page.workspace ?? "");
  useEffect(() => setMissions(false), [wid]);
  useEffect(() => {
    // Demande pre-remplie par une autre page (ex. Decision Center) : jamais envoyee automatiquement.
    const onPrefill = (e: Event) => setQ(String((e as CustomEvent<string>).detail ?? ""));
    window.addEventListener("discovery:hakim-prefill", onPrefill);
    return () => window.removeEventListener("discovery:hakim-prefill", onPrefill);
  }, []);
  const end = useRef<HTMLDivElement>(null);
  const msgs = hakim?.display ?? [];
  const scope = page.workspace_nom ? `${page.workspace_nom}${page.ressource ? ` · ${page.ressource}` : ""}` : "global";

  useEffect(() => {
    scrollToEnd(end.current);
  }, [msgs.length, live?.text, live?.tools.length]);

  const send = (text: string) => {
    const t = text.trim();
    if (!t || busy) return;
    setQ("");
    void ask(t);
  };

  return (
    <div className={cn("flex h-full min-h-0 flex-col", variant === "page" && "mx-auto max-w-4xl")}>
      <div className="flex items-center gap-2 border-b border-hair px-3 py-2">
        <Sparkles className="size-4" />
        <div className="min-w-0 flex-1 leading-tight">
          <p className="text-sm font-semibold">HAKIM</p>
          <p className="truncate text-xxs text-muted">Périmètre : {scope}</p>
        </div>
        <Button variant={missions ? "outline" : "ghost"} size="icon" title="Missions et livrables du Workspace" onClick={() => setMissions(!missions)}>
          <ListChecks />
        </Button>
        <Button variant="ghost" size="icon" title="Nouvelle conversation" onClick={() => void resetHakim()} disabled={busy}>
          <RotateCcw />
        </Button>
        {variant === "panel" && (
          <>
            <Button variant="ghost" size="icon" asChild title="Plein écran">
              <Link to="/hakim">
                <Maximize2 />
              </Link>
            </Button>
            <Button variant="ghost" size="icon" title="Masquer" onClick={() => setHakimOpen(false)}>
              <PanelRightClose />
            </Button>
          </>
        )}
      </div>

      <div className="min-h-0 flex-1 space-y-2 overflow-y-auto px-3 py-3">
        {hakim && !hakim.actif && <p className="text-xs">HakimAI est désactivé par l'administrateur.</p>}
        {msgs.length === 0 && !live && (
          <div className="space-y-2">
            <p>
              Bonjour, comment puis-je vous aider sur le périmètre <b>{scope}</b> ?
            </p>
            <div className="flex flex-col gap-1">
              {suggestions.map((s) => (
                <button key={s} type="button" onClick={() => send(s)} className="rounded-md border border-hair px-2.5 py-1.5 text-left text-xs hover:border-brand-green">
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        {hakim && msgs.map((m, i) => <Message key={i} m={m} state={hakim} />)}
        {live && (
          <>
            {live.question && (
              <div className="ml-8 rounded-lg border border-hair px-3 py-2">
                <p className="dn-label mb-0.5">Vous</p>
                <p className="whitespace-pre-wrap">{live.question}</p>
              </div>
            )}
            <div className="mr-4 rounded-lg border border-hair px-3 py-2">
              <p className="dn-label mb-0.5 flex items-center gap-1">
                HAKIM <Loader2 className="size-3 animate-spin" />
              </p>
              {live.text ? <Markdown text={live.text} /> : <p className="text-xs text-muted">HAKIM réfléchit…</p>}
              <Tools events={live.tools} />
            </div>
          </>
        )}
        {hakim?.pending && !busy && (
          <div className="dn-card dn-accent-orange px-3 py-2">
            <p className="text-xs font-semibold">Action à confirmer : {hakim.pending.outil}</p>
            <ul className="my-1 list-disc pl-5 text-xs">
              {hakim.pending.resume.map((l, i) => (
                <li key={i}>{l}</li>
              ))}
            </ul>
            <div className="flex gap-2">
              <Button size="sm" onClick={() => void decide(true)}>
                <Check /> Valider
              </Button>
              <Button size="sm" variant="danger" onClick={() => void decide(false)}>
                <X /> Refuser
              </Button>
            </div>
          </div>
        )}
        {hakimError && <p className="border-l-2 border-brand-orange pl-2 text-xs">{hakimError}</p>}
        {missions && (wid ? (
          <MissionsBlock workspaceId={wid} narrow={variant === "panel"}
            onContinue={(agentId) => navigate(`/chat?agent=${encodeURIComponent(agentId)}&suite=1`)} />
        ) : (
          <p className="rounded-md border border-hair p-2 text-xs">Ouvrez un Workspace pour consulter et lancer ses missions depuis HAKIM.</p>
        ))}
        <div ref={end} />
      </div>

      <form
        className="flex items-end gap-2 border-t border-hair px-3 py-2"
        onSubmit={(e) => {
          e.preventDefault();
          send(q);
        }}
      >
        <MentionTextarea
          value={q}
          onChange={setQ}
          onSubmit={() => send(q)}
          rows={variant === "page" ? 3 : 2}
          placeholder="Posez votre question à HAKIM… (@ pour solliciter un agent)"
          disabled={busy || hakim?.actif === false}
          ariaLabel="Question à HAKIM"
          system
        />
        <Button type="submit" size="icon" disabled={busy || !q.trim()} title="Envoyer">
          {busy ? <Loader2 className="animate-spin" /> : <Send />}
        </Button>
      </form>
      {hakim && (
        <p className="px-3 pb-1.5 text-right text-xxs text-muted">
          {hakim.tours}/{hakim.limite} tours
        </p>
      )}
    </div>
  );
}
