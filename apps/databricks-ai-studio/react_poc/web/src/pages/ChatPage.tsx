import { Check, Loader2, RotateCcw, Send, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Json, Note, PageHeader, Section, Status, scrollToEnd } from "@/components/common/kit";
import { loadMentionAgents, MentionTextarea, type MentionAgent } from "@/components/common/MentionTextarea";
import { ToolOutputs } from "@/components/hakim/HakimOutputs";
import { Md, MissionsBlock } from "@/components/chat/MissionFlow";
import { Button } from "@/components/ui/button";
import { api, type HakimMeshStep } from "@/lib/api";
import { usePageContext } from "@/lib/store";

/** Chat & Test (ancienne page views/chat.py) : converser avec un agent publie ou l'un des siens, avec les droits de
 * l'utilisateur. Une mention @agent dans le message l'adresse a l'agent mentionne (plusieurs mentions : chacun repond).
 * Meme runtime et memes regles que le test dans AI Employee Builder (POST /api/maker/agents/{id}/chat). */
type ChatReply = {
  conversation: string;
  reponse: string;
  outils: { outil: string; statut: string; erreur?: string }[];
  sorties?: HakimMeshStep[];
  /** Chat interactif : blocs choisis par le modèle (outil de présentation), contenu lu dans les registres. */
  blocs?: { type: string }[];
  avertissements: string[];
  en_attente: { outil: string; arguments: unknown } | null;
};
type Parsed = { agents: { agent_id: string; name: string }[]; text: string; unknown: [string, string[]][]; truncated: boolean };
type Bubble = { role: "user" | "assistant" | "event" | "warn" | "outputs" | "missions"; text: string; agent?: string; agentId?: string; sorties?: HakimMeshStep[] };

const errText = (e: unknown) => (e instanceof Error ? e.message : String(e));

export default function ChatPage() {
  usePageContext({ page: "Chat" }, ["Quels agents puis-je solliciter avec @ ?"]);
  const [params, setParams] = useSearchParams();
  const [agents, setAgents] = useState<MentionAgent[]>([]);
  const [loadErr, setLoadErr] = useState("");
  const [loading, setLoading] = useState(true);
  const [current, setCurrent] = useState(params.get("agent") ?? "");
  // ?suite=1 (depuis HAKIM ou une autre page) : la conversation reprend la mission exécutée au lieu de repartir à zéro.
  const suite = params.get("suite") === "1" && !!params.get("agent");
  const [msgs, setMsgs] = useState<Bubble[]>(suite ? [{ role: "event", text: "Discussion poursuivie : la mission exécutée et sa réponse sont dans le contexte de l'AI Employee." }] : []);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState<{ agentId: string; agent: string; outil: string; arguments: unknown } | null>(null);
  const started = useRef(new Set<string>(suite ? [params.get("agent") ?? ""] : []));
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    loadMentionAgents()
      .then((l) => {
        const own = l.filter((a) => !a.systeme && a.agent_id);
        setAgents(own);
        setCurrent((c) => (c && own.some((a) => a.agent_id === c) ? c : own[0]?.agent_id ?? ""));
      })
      .catch((e: unknown) => setLoadErr(errText(e)))
      .finally(() => setLoading(false));
  }, []);
  useEffect(() => scrollToEnd(end.current), [msgs, pending]);

  const nameOf = (id: string) => agents.find((a) => a.agent_id === id)?.nom ?? id;
  const select = (id: string) => {
    setCurrent(id);
    setParams(id ? { agent: id } : {}, { replace: true });
  };
  const add = (b: Bubble[]) => setMsgs((m) => [...m, ...b]);
  const apply = (agentId: string, r: ChatReply) => {
    const agent = nameOf(agentId);
    const out: Bubble[] = r.outils.map((o) => ({ role: "event", agent, text: `Outil ${o.outil} : ${o.statut}${o.erreur ? ` (${o.erreur})` : ""}` }));
    // Sorties des outils (graphiques, tableaux, SmartArt, organigrammes, cartes, KPI, Excel, rapports)
    if (r.sorties?.length) out.push({ role: "outputs", agent, text: "", sorties: r.sorties });
    if (r.reponse) out.push({ role: "assistant", agent, text: r.reponse });
    if (r.blocs?.some((b) => b.type === "missions")) out.push({ role: "missions", agent, agentId, text: "" });
    r.avertissements.forEach((w) => out.push({ role: "warn", agent, text: w }));
    add(out);
    started.current.add(agentId);
    return r.en_attente ? { agentId, agent, ...r.en_attente } : null;
  };

  const send = async () => {
    const text = input.trim();
    if (!text || busy || pending) return;
    setInput("");
    add([{ role: "user", text }]);
    setBusy(true);
    try {
      let targets = current ? [current] : [];
      let message = text;
      if (text.includes("@")) {
        const r = await api.get<{ mentions: Parsed[] }>(`mentions?texte=${encodeURIComponent(text)}`);
        const p = r.mentions[0];
        if (p) {
          p.unknown.forEach(([n, near]) =>
            add([{ role: "warn", text: `@${n} : agent inconnu ou non accessible${near.length ? ` (noms proches : ${near.join(", ")})` : ""}.` }]),
          );
          if (p.agents.length) {
            targets = p.agents.map((a) => a.agent_id);
            message = p.text.trim() || text;
            if (targets.length === 1 && targets[0]) select(targets[0]);
          }
          if (p.truncated) add([{ role: "warn", text: "Trop de mentions : seules les premières sont prises en compte." }]);
        }
      }
      if (!targets.length) {
        add([{ role: "warn", text: "Choisissez un agent ou mentionnez-le avec @." }]);
        return;
      }
      for (const id of targets) {
        try {
          const r = await api.post<ChatReply>(`maker/agents/${encodeURIComponent(id)}/chat`, { message, nouvelle: !started.current.has(id) });
          const wait = apply(id, r);
          if (wait) {
            setPending(wait);
            break;
          }
        } catch (e) {
          add([{ role: "warn", agent: nameOf(id), text: errText(e) }]);
        }
      }
    } catch (e) {
      add([{ role: "warn", text: errText(e) }]);
    } finally {
      setBusy(false);
    }
  };

  const decide = async (approuver: boolean) => {
    if (!pending) return;
    setBusy(true);
    try {
      const r = await api.post<ChatReply>(`maker/agents/${encodeURIComponent(pending.agentId)}/chat/decision`, { approuver });
      setPending(apply(pending.agentId, r));
    } catch (e) {
      add([{ role: "warn", agent: pending.agent, text: errText(e) }]);
    } finally {
      setBusy(false);
    }
  };
  // Poursuite de la discussion : la conversation avec l'AI Employee repart de la mission exécutée (contexte serveur).
  const continueWith = (agentId: string, nom: string) => {
    select(agentId);
    started.current.add(agentId);
    add([{ role: "event", text: `Discussion poursuivie avec ${nom} : la mission exécutée et sa réponse sont dans le contexte.` }]);
  };
  const showMissions = () => current && add([{ role: "missions", agent: nameOf(current), agentId: current, text: "" }]);
  const reset = () => {
    setMsgs([]);
    setPending(null);
    started.current = new Set();
  };

  return (
    <div className="space-y-3">
      <PageHeader
        crumbs={[{ label: "Accueil", to: "/" }, { label: "Chat" }]}
        title="Chat"
        subtitle="Conversez avec un agent publié ou l'un des vôtres. Tapez @ pour choisir un agent dans la liste."
        actions={
          <>
            <Button size="sm" variant="outline" disabled={!current} onClick={showMissions}>Missions et livrables</Button>
            <Button size="sm" variant="ghost" onClick={reset}>
              <RotateCcw /> Nouvelle conversation
            </Button>
          </>
        }
      />
      <Status loading={loading} error={loadErr} empty={!loading && !loadErr && agents.length === 0} emptyText="Aucun agent publié ni brouillon à vous." />
      {agents.length > 0 && (
        <Section
          title={current ? `Agent : ${nameOf(current)}` : "Agent"}
          accent="purple"
          right={
            <select className="h-8 rounded-md border border-hair bg-white px-2 text-xs" value={current} onChange={(e) => select(e.target.value)} aria-label="Agent">
              {agents.map((a) => (
                <option key={a.agent_id} value={a.agent_id}>
                  {a.nom} (@{a.appel}){a.statut && a.statut !== "publie" ? ` · ${a.statut}` : ""}
                </option>
              ))}
            </select>
          }
        >
          <Note>
            Vos droits s'appliquent ; conversations et appels d'outils sont journalisés. « @agent » adresse le message à cet agent ;
            plusieurs mentions : chaque agent répond. Une action soumise à validation attend votre décision.
          </Note>
          <div className="mb-2 max-h-[55vh] min-h-[200px] space-y-2 overflow-auto">
            {msgs.length === 0 && <p className="text-xs text-muted">Posez une question à l'agent, ou tapez @ pour en choisir un autre.</p>}
            {msgs.map((m, i) => m.role === "missions" ? (
              <div key={i} className="max-w-[98%]">
                {m.agent && <p className="text-xxs text-muted">{m.agent} : missions lues dans le registre du Workspace</p>}
                <MissionsBlock agentId={m.agentId} onContinue={continueWith} />
              </div>
            ) : m.role === "outputs" ? (
              <div key={i} className="max-w-[95%] rounded-md border border-hair p-2 text-xs">
                {m.agent && <p className="text-xxs text-muted">Produit par {m.agent}</p>}
                <ToolOutputs etapes={m.sorties ?? []} />
              </div>
            ) : (
              <div
                key={i}
                className={
                  m.role === "user"
                    ? "ml-auto max-w-[80%] whitespace-pre-wrap rounded-md border border-brand-green p-2 text-xs"
                    : m.role === "event"
                      ? "text-[11px] text-muted"
                      : m.role === "warn"
                        ? "border-l-2 border-brand-orange pl-2 text-xs"
                        : "max-w-[85%] rounded-md border border-hair p-2 text-xs"
                }
              >
                {m.agent && m.role !== "user" && <span className="mr-1 font-semibold">{m.agent} :</span>}
                {m.role === "assistant" ? <Md text={m.text} /> : m.text}
              </div>
            ))}
            {busy && (
              <p className="flex items-center gap-1 text-xs text-muted">
                <Loader2 className="h-3 w-3 animate-spin" /> L'agent réfléchit…
              </p>
            )}
            <div ref={end} />
          </div>
          {pending ? (
            <div className="rounded-md border border-brand-orange p-2 text-xs">
              <p className="mb-1 font-medium">
                Validation requise : {pending.agent} veut exécuter « {pending.outil} ».
              </p>
              <Json value={pending.arguments} />
              <div className="mt-2 flex gap-2">
                <Button size="sm" disabled={busy} onClick={() => void decide(true)}>
                  <Check /> Approuver
                </Button>
                <Button size="sm" variant="danger" disabled={busy} onClick={() => void decide(false)}>
                  <X /> Refuser
                </Button>
              </div>
            </div>
          ) : (
            <div className="flex items-end gap-2">
              <MentionTextarea
                value={input}
                onChange={setInput}
                onSubmit={() => void send()}
                rows={2}
                placeholder="Votre message… (@ pour choisir un agent)"
                disabled={busy}
                ariaLabel="Message à l'agent"
              />
              <Button disabled={busy || !input.trim()} onClick={() => void send()}>
                <Send /> Envoyer
              </Button>
            </div>
          )}
        </Section>
      )}
    </div>
  );
}
