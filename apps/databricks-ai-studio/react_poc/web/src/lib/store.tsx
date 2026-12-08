/** Etat partage de l'application : shell, contexte de page, conversation HAKIM (commune au panneau et a la page). */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, postSse, type HakimEvent, type HakimState, type PageContext, type Shell } from "@/lib/api";

type Live = { text: string; tools: HakimEvent[]; question: string } | null;

type Store = {
  shell: Shell | null;
  shellError: string;
  reloadShell: () => void;
  page: PageContext;
  setPage: (p: PageContext) => void;
  suggestions: string[];
  setSuggestions: (s: string[]) => void;
  hakim: HakimState | null;
  live: Live;
  busy: boolean;
  hakimError: string;
  ask: (question: string) => Promise<void>;
  decide: (approve: boolean) => Promise<void>;
  resetHakim: () => Promise<void>;
  hakimOpen: boolean;
  setHakimOpen: (open: boolean) => void;
};

const Ctx = createContext<Store | null>(null);

export function StoreProvider({ children }: { children: ReactNode }) {
  const [shell, setShell] = useState<Shell | null>(null);
  const [shellError, setShellError] = useState("");
  const [page, setPage] = useState<PageContext>({ page: "Factory Portal" });
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [hakim, setHakim] = useState<HakimState | null>(null);
  const [live, setLive] = useState<Live>(null);
  const [busy, setBusy] = useState(false);
  const [hakimError, setHakimError] = useState("");
  const [hakimOpen, setHakimOpenState] = useState(() => localStorage.getItem("dn-hakim-open") !== "0");
  const pageRef = useRef(page);
  pageRef.current = page;

  const reloadShell = useCallback(() => {
    api
      .shell()
      .then((s) => {
        setShell(s);
        setShellError("");
      })
      .catch((e: Error) => setShellError(e.message));
  }, []);

  useEffect(() => {
    reloadShell();
    api.hakim().then(setHakim).catch((e: Error) => setHakimError(e.message));
  }, [reloadShell]);

  const setHakimOpen = useCallback((open: boolean) => {
    localStorage.setItem("dn-hakim-open", open ? "1" : "0");
    setHakimOpenState(open);
  }, []);

  const stream = useCallback(async (path: string, body: unknown, question: string) => {
    setBusy(true);
    setHakimError("");
    setLive({ text: "", tools: [], question });
    try {
      await postSse(path, body, {
        delta: (t) => setLive((l) => (l ? { ...l, text: l.text + t } : l)),
        reset: () => setLive((l) => (l ? { ...l, text: "" } : l)),
        tool: (ev) => setLive((l) => (l ? { ...l, tools: [...l.tools, ev] } : l)),
        error: (m) => setHakimError(m),
        done: (s) => setHakim(s),
      });
    } catch (e) {
      setHakimError((e as Error).message);
    } finally {
      setLive(null);
      setBusy(false);
    }
  }, []);

  const ask = useCallback(
    (question: string) => stream("/api/hakim/ask", { question, contexte: pageRef.current }, question),
    [stream],
  );
  const decide = useCallback(
    (approve: boolean) => stream("/api/hakim/decision", { approuver: approve, contexte: pageRef.current }, ""),
    [stream],
  );
  const resetHakim = useCallback(async () => {
    setHakim(await api.hakimReset());
  }, []);

  const value = useMemo<Store>(
    () => ({
      shell,
      shellError,
      reloadShell,
      page,
      setPage,
      suggestions,
      setSuggestions,
      hakim,
      live,
      busy,
      hakimError,
      ask,
      decide,
      resetHakim,
      hakimOpen,
      setHakimOpen,
    }),
    [shell, shellError, reloadShell, page, suggestions, hakim, live, busy, hakimError, ask, decide, resetHakim, hakimOpen, setHakimOpen],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useStore(): Store {
  const s = useContext(Ctx);
  if (!s) throw new Error("StoreProvider manquant");
  return s;
}

/** Declare le contexte de la page courante (transmis a HAKIM) et ses suggestions. */
export function usePageContext(ctx: PageContext, suggestions: string[] = []): void {
  const { setPage, setSuggestions } = useStore();
  const key = JSON.stringify(ctx);
  const sKey = suggestions.join("|");
  useEffect(() => {
    setPage(ctx);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, setPage]);
  useEffect(() => {
    setSuggestions(suggestions);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sKey, setSuggestions]);
}
