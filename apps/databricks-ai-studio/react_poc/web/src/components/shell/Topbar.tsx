import { Bell, PanelRightClose, PanelRightOpen, Plus, Search, Settings } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { api, type SearchHit } from "@/lib/api";
import { useStore } from "@/lib/store";
import { initials } from "@/lib/utils";

/** Recherche globale dans les registres existants (Workspaces, agents, equipes, outils) ; 2 caracteres minimum. */
function SearchBox() {
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");
  const box = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault(); // recherche globale Ctrl + K
        input.current?.focus();
        setOpen(true);
      }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);

  useEffect(() => {
    if (q.trim().length < 2) {
      setHits([]);
      return;
    }
    const t = window.setTimeout(() => {
      api
        .search(q.trim())
        .then((r) => {
          setHits(r.resultats);
          setError("");
        })
        .catch((e: Error) => setError(e.message));
    }, 250);
    return () => window.clearTimeout(t);
  }, [q]);

  useEffect(() => {
    const close = (e: MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  const go = (h: SearchHit) => {
    if (!h.route) return;
    setOpen(false);
    setQ("");
    nav(h.route);
  };

  return (
    <div ref={box} className="relative w-full max-w-md">
      <Search className="pointer-events-none absolute left-2.5 top-2 size-4 text-muted" />
      <input
        ref={input}
        value={q}
        onChange={(e) => {
          setQ(e.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={(e) => {
          if (e.key === "Escape") setOpen(false);
          if (e.key === "Enter" && hits[0]) go(hits[0]);
        }}
        placeholder="Rechercher un Workspace, un agent, une équipe, un outil…  (Ctrl + K)"
        className="h-8 w-full rounded-md border border-hair bg-white pl-8 pr-2 text-[13px] placeholder:text-muted focus:border-brand-green focus:outline-none"
        aria-label="Recherche globale"
      />
      {open && q.trim().length >= 2 && (
        <div className="absolute z-50 mt-1 w-full rounded-md border border-hair bg-white py-1 shadow-sm">
          {error && <p className="px-3 py-1.5 text-xs">{error}</p>}
          {!error && hits.length === 0 && <p className="px-3 py-1.5 text-xs text-muted">Aucun résultat</p>}
          {hits.map((h, i) => (
            <button
              key={`${h.type}-${h.label}-${i}`}
              type="button"
              disabled={!h.route}
              onClick={() => go(h)}
              className="flex w-full items-center gap-2 px-3 py-1.5 text-left text-[13px] hover:bg-white hover:underline disabled:opacity-60"
            >
              <Badge>{h.type}</Badge>
              <span className="truncate font-medium">{h.label}</span>
              {h.detail && <span className="truncate text-xxs text-muted">{h.detail}</span>}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export function Topbar() {
  const { shell, hakimOpen, setHakimOpen } = useStore();
  const nav = useNavigate();
  const { pathname } = useLocation();
  const m = pathname.match(/^\/workspaces\/([^/]+)/);
  const current = m ? decodeURIComponent(m[1]) : "";
  const workspaces = (shell?.workspaces ?? []).filter((w) => w.statut !== "archive");
  const user = shell?.utilisateur;
  return (
    <header className="flex h-12 shrink-0 items-center gap-4 border-b border-hair px-4">
      <Link to="/" className="flex shrink-0 flex-col border-l-[3px] border-brand-green pl-2 leading-tight">
        <span className="text-[15px] font-bold tracking-wide">{shell?.marque.nom ?? "DISCOVERY"}</span>
        <span className="text-xxs text-muted">{shell?.marque.signature ?? "The Enterprise Copilot"}</span>
      </Link>
      <span className="hidden shrink-0 text-xxs tracking-[0.2em] text-muted 2xl:inline">{(shell?.marque.piliers ?? []).join(" — ")}</span>
      <select
        value={current}
        onChange={(e) => nav(e.target.value ? `/workspaces/${encodeURIComponent(e.target.value)}` : "/")}
        className="h-8 w-48 shrink-0 rounded-md border border-hair bg-white px-2 text-[13px] focus:border-brand-green focus:outline-none"
        aria-label="Sélecteur de Workspace"
      >
        <option value="">Entreprise (tous les Workspaces)</option>
        {workspaces.map((w) => (
          <option key={w.workspace_id} value={w.workspace_id}>
            {w.nom}
          </option>
        ))}
      </select>
      <SearchBox />
      <div className="ml-auto flex shrink-0 items-center gap-2">
        <Button variant="default" size="sm" onClick={() => nav("/transform/factory?creer=1")} title="Créer un Workspace">
          <Plus /> Créer
        </Button>
        <Button variant="ghost" size="icon" onClick={() => nav("/run/decisions")} title="Boîte de réception : décisions à traiter">
          <Bell />
        </Button>
        <Button variant="ghost" size="icon" onClick={() => nav("/governance/capabilities")} title="Paramètres et capacités">
          <Settings />
        </Button>
        {!pathname.startsWith("/hakim") && (
          <Button variant="outline" size="sm" onClick={() => setHakimOpen(!hakimOpen)} title={hakimOpen ? "Masquer HAKIM" : "Afficher HAKIM"}>
            {hakimOpen ? <PanelRightClose /> : <PanelRightOpen />}
            HAKIM
          </Button>
        )}
        <span
          title={user ? `${user.nom} (${user.email})` : ""}
          className="flex size-8 shrink-0 items-center justify-center rounded-full border border-ink text-xxs font-bold"
        >
          {initials(user?.nom ?? "")}
        </span>
      </div>
    </header>
  );
}
