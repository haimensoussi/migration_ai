import { Check, Loader2, Maximize2, PanelRightClose, RotateCcw, Send, Sparkles, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import { Link } from "react-router-dom";
import remarkGfm from "remark-gfm";
import { ExcelFile, MeshResult } from "@/components/hakim/HakimOutputs";
import { HakimVisual } from "@/components/hakim/HakimVisual";
import { Badge, statusDot } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { api, type HakimEvent, type HakimMessage, type HakimState } from "@/lib/api";
import { useStore } from "@/lib/store";
import { cn, routeForPage } from "@/lib/utils";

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

function Report({ id, title }: { id: string; title: string }) {
  const [md, setMd] = useState<string | null>(null);
  const [err, setErr] = useState("");
  return (
    <div className="mt-1.5">
      <Button
        variant="outline"
        size="sm"
        onClick={() =>
          md === null
            ? api
                .hakimReport(id)
                .then((r) => setMd(r.markdown))
                .catch((e: Error) => setErr(e.message))
            : setMd(null)
        }
      >
        {md === null ? `Rapport : ${title || id}` : "Masquer le rapport"}
      </Button>
      {err && <p className="mt-1 text-xxs">{err}</p>}
      {md !== null && (
        <div className="mt-1.5 max-h-80 overflow-y-auto rounded-md border border-hair p-2">
          <Markdown text={md} />
        </div>
      )}
    </div>
  );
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
      {(m.nav ?? []).map((n) => {
        const to = routeForPage(n.path);
        return to ? (
          <Link key={n.path} to={to} className="mt-1 block text-xs underline">
            {n.title || n.path}
          </Link>
        ) : (
          <p key={n.path} className="mt-1 text-xxs text-muted">
            {n.title || n.path} (page pas encore disponible dans DISCOVERY)
          </p>
        );
      })}
      {(m.reports ?? []).map((id) => (
        <Report key={id} id={id} title={state.rapports[id]?.titre ?? ""} />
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
  const end = useRef<HTMLDivElement>(null);
  const msgs = hakim?.display ?? [];
  const scope = page.workspace_nom ? `${page.workspace_nom}${page.ressource ? ` · ${page.ressource}` : ""}` : "global";

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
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
        <div ref={end} />
      </div>

      <form
        className="flex items-end gap-2 border-t border-hair px-3 py-2"
        onSubmit={(e) => {
          e.preventDefault();
          send(q);
        }}
      >
        <textarea
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              send(q);
            }
          }}
          rows={variant === "page" ? 3 : 2}
          placeholder="Posez votre question à HAKIM…"
          className="min-h-[36px] flex-1 resize-none rounded-md border border-hair bg-white px-2.5 py-1.5 text-[13px] placeholder:text-muted focus:border-brand-green focus:outline-none"
          disabled={busy || hakim?.actif === false}
          aria-label="Question à HAKIM"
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
