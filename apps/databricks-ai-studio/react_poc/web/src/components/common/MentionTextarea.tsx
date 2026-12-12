import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

/** F16 / F85 : saisie avec mentions @. Taper « @ » ouvre la liste des agents appelables (publies ou a moi, et agents
 * systeme de HAKIM) ; fleches pour choisir, Entree ou Tab pour inserer, Echap pour fermer. Source : GET /api/mentions. */
export type MentionAgent = { appel: string; nom: string; accroche?: string; agent_id?: string; statut?: string; systeme?: boolean };
type MentionsReply = { appelables?: MentionAgent[]; systeme?: MentionAgent[] };

let cache: Promise<MentionAgent[]> | null = null;

export function loadMentionAgents(): Promise<MentionAgent[]> {
  if (!cache) {
    cache = api
      .get<MentionsReply>("mentions")
      .then((r) => [
        ...(r.systeme ?? []).map((s) => ({ ...s, appel: String(s.appel).replace(/^@/, ""), systeme: true })),
        ...(r.appelables ?? []).map((a) => ({ ...a, appel: String(a.appel).replace(/^@/, "") })),
      ])
      .catch((e: unknown) => {
        cache = null;
        throw e;
      });
  }
  return cache;
}

const norm = (s: string) => s.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

/** Mention en cours de saisie : « @texte » juste avant le curseur, apres un debut de ligne ou un espace. */
export function activeMention(text: string, caret: number): { start: number; query: string } | null {
  const before = text.slice(0, caret);
  const m = /(^|\s)@([^\s@]*)$/.exec(before);
  if (!m) return null;
  const query = m[2] ?? "";
  return { start: before.length - query.length - 1, query };
}

export function filterAgents(list: MentionAgent[], query: string, max = 8): MentionAgent[] {
  const q = norm(query);
  const score = (a: MentionAgent) => {
    const ap = norm(a.appel);
    const n = norm(a.nom ?? "");
    if (ap.startsWith(q) || n.startsWith(q)) return 0;
    return ap.includes(q) || n.includes(q) ? 1 : 2;
  };
  return list
    .map((a) => ({ a, s: score(a) }))
    .filter((x) => x.s < 2)
    .sort((x, y) => x.s - y.s)
    .slice(0, max)
    .map((x) => x.a);
}

type Props = {
  value: string;
  onChange: (v: string) => void;
  onSubmit: () => void;
  placeholder?: string;
  rows?: number;
  disabled?: boolean;
  className?: string;
  ariaLabel?: string;
  /** Inclure les agents systeme (@decouverte, @architecte, @builder, @gouvernance) : HAKIM uniquement. */
  system?: boolean;
};

export function MentionTextarea({ value, onChange, onSubmit, placeholder, rows = 2, disabled, className, ariaLabel, system = false }: Props) {
  const ref = useRef<HTMLTextAreaElement>(null);
  const [agents, setAgents] = useState<MentionAgent[]>([]);
  const [err, setErr] = useState("");
  const [active, setActive] = useState<{ start: number; query: string } | null>(null);
  const [idx, setIdx] = useState(0);
  useEffect(() => {
    let live = true;
    loadMentionAgents()
      .then((l) => {
        if (live) setAgents(l);
      })
      .catch((e: unknown) => {
        if (live) setErr(e instanceof Error ? e.message : String(e));
      });
    return () => {
      live = false;
    };
  }, []);
  const pool = system ? agents : agents.filter((a) => !a.systeme);
  const options = active ? filterAgents(pool, active.query) : [];
  const open = active !== null && options.length > 0;
  const refresh = (text: string, caret: number) => {
    setActive(activeMention(text, caret));
    setIdx(0);
  };
  const pick = (a: MentionAgent) => {
    if (!active) return;
    const caret = ref.current?.selectionStart ?? value.length;
    const ins = `@${a.appel} `;
    onChange(value.slice(0, active.start) + ins + value.slice(Math.max(caret, active.start)));
    const pos = active.start + ins.length;
    setActive(null);
    requestAnimationFrame(() => {
      ref.current?.focus();
      ref.current?.setSelectionRange(pos, pos);
    });
  };
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (open) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        const step = e.key === "ArrowDown" ? 1 : -1;
        setIdx((i) => (i + step + options.length) % options.length);
        return;
      }
      if (e.key === "Enter" || e.key === "Tab") {
        e.preventDefault();
        const o = options[Math.min(idx, options.length - 1)];
        if (o) pick(o);
        return;
      }
      if (e.key === "Escape") {
        e.preventDefault();
        setActive(null);
        return;
      }
    }
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      onSubmit();
    }
  };
  return (
    <div className="relative min-w-0 flex-1">
      {open && (
        <ul role="listbox" aria-label="Agents appelables" className="absolute bottom-full left-0 z-30 mb-1 max-h-64 w-full max-w-md overflow-auto rounded-md border border-hair bg-white py-1 shadow-lg">
          <li className="px-2.5 pb-1 text-xxs text-muted">Agents appelables : ↑ ↓ pour choisir, Entrée pour insérer</li>
          {options.map((a, i) => (
            <li
              key={`${a.systeme ? "s" : "a"}-${a.agent_id ?? a.appel}`}
              role="option"
              aria-selected={i === idx}
              onMouseDown={(e) => {
                e.preventDefault();
                pick(a);
              }}
              onMouseEnter={() => setIdx(i)}
              className={cn("cursor-pointer px-2.5 py-1 text-xs", i === idx && "bg-black/5")}
            >
              <span className="font-medium">@{a.appel}</span>{" "}
              <span className="text-muted">
                · {a.nom}
                {a.systeme ? " (agent système)" : a.statut && a.statut !== "publie" ? ` (${a.statut})` : ""}
              </span>
              {a.accroche && <span className="block truncate text-xxs text-muted">{a.accroche}</span>}
            </li>
          ))}
        </ul>
      )}
      <textarea
        ref={ref}
        value={value}
        rows={rows}
        disabled={disabled}
        placeholder={placeholder}
        aria-label={ariaLabel}
        onChange={(e) => {
          onChange(e.target.value);
          refresh(e.target.value, e.target.selectionStart ?? e.target.value.length);
        }}
        onKeyDown={onKey}
        onKeyUp={(e) => {
          if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) refresh(value, e.currentTarget.selectionStart ?? value.length);
        }}
        onClick={(e) => refresh(value, e.currentTarget.selectionStart ?? value.length)}
        onBlur={() => setActive(null)}
        className={cn(
          "min-h-[36px] w-full resize-none rounded-md border border-hair bg-white px-2.5 py-1.5 text-[13px] placeholder:text-muted focus:border-brand-green focus:outline-none",
          className,
        )}
      />
      {err && <p className="text-xxs text-brand-orange">Liste des agents indisponible : {err}</p>}
    </div>
  );
}
