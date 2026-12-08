import {
  Activity, BarChart3, BellRing, BookOpen, Bot, Box, Boxes, Building2, ChevronDown, ChevronRight, ClipboardCheck,
  ClipboardList, Compass, Cpu, ExternalLink, Factory, FileLock, Gauge, GraduationCap, Hammer, Home, Layers, LayoutGrid,
  Library, LineChart, Network, Package, PanelLeftClose, PanelLeftOpen, Plug, Plus, Puzzle, Route, Scale, ShieldCheck,
  ShoppingBag, Sparkles, Store, Target, TrendingUp, Users, Workflow, Wrench, Zap, type LucideIcon,
} from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Link, NavLink } from "react-router-dom";
import { api, type NavEntry, type Navigation } from "@/lib/api";
import { useStore } from "@/lib/store";
import { cn } from "@/lib/utils";

/** Icones referencees par l'API de navigation (nom Lucide -> composant) ; icone par defaut sinon. */
export const ICONS: Record<string, LucideIcon> = {
  Activity, BarChart3, BellRing, BookOpen, Bot, Box, Boxes, Building2, ClipboardCheck, ClipboardList, Compass, Cpu, Factory,
  FileLock, Gauge, GraduationCap, Hammer, Home, Layers, LayoutGrid, Library, LineChart, Network, Package, Plug, Puzzle,
  Route, Scale, ShieldCheck, ShoppingBag, Sparkles, Store, Target, TrendingUp, Users, Workflow, Wrench, Zap,
};
export const iconFor = (name: string): LucideIcon => ICONS[name] ?? LayoutGrid;

const ETAT_DOT: Record<string, string> = { streamlit: "bg-brand-purple", a_venir: "bg-brand-orange" };

function Item({ to, icon: Icon, label, collapsed, end, etat }: { to: string; icon: LucideIcon; label: string; collapsed: boolean; end?: boolean; etat?: string }) {
  return (
    <NavLink
      to={to}
      end={end}
      title={etat && etat !== "operationnel" ? `${label} (${etat === "a_venir" ? "à venir" : "dans Streamlit"})` : label}
      className={({ isActive }) =>
        cn(
          "flex h-8 items-center gap-2.5 border-l-[3px] px-3 text-[13px] text-ink",
          isActive ? "border-brand-green font-semibold" : "border-transparent hover:border-hair",
        )
      }
    >
      <Icon className="size-4 shrink-0" strokeWidth={1.75} />
      {!collapsed && <span className="flex-1 truncate">{label}</span>}
      {!collapsed && etat && ETAT_DOT[etat] && <span className={cn("size-1.5 rounded-full", ETAT_DOT[etat])} />}
    </NavLink>
  );
}

/** Entree non migree : lien externe vers Streamlit si configure, sinon page d'etat React. */
function EntryLink({ e, collapsed }: { e: NavEntry; collapsed: boolean }) {
  const Icon = iconFor(e.icon);
  if (e.etat === "streamlit" && e.url) {
    return (
      <a href={e.url} target="_blank" rel="noreferrer" title={`${e.label} (dans Streamlit)`} className="flex h-8 items-center gap-2.5 border-l-[3px] border-transparent px-3 text-[13px] text-ink hover:border-hair">
        <Icon className="size-4 shrink-0" strokeWidth={1.75} />
        {!collapsed && <span className="flex-1 truncate">{e.label}</span>}
        {!collapsed && <ExternalLink className="size-3 text-muted" />}
      </a>
    );
  }
  const to = e.route ?? `/etat/${encodeURIComponent(e.id)}`;
  return <Item to={to} end={to === "/"} icon={Icon} label={e.label} collapsed={collapsed} etat={e.etat} />;
}

function Group({ label, icon: Icon, collapsed, children, defaultOpen = true }: { label: string; icon: LucideIcon; collapsed: boolean; children: ReactNode; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  if (collapsed) return <div className="py-1">{children}</div>;
  return (
    <div className="py-1">
      <button type="button" onClick={() => setOpen(!open)} className="flex h-7 w-full items-center gap-2.5 px-3 text-xxs font-semibold uppercase tracking-wide text-muted">
        <Icon className="size-3.5" strokeWidth={1.75} />
        <span className="flex-1 text-left">{label}</span>
        {open ? <ChevronDown className="size-3.5" /> : <ChevronRight className="size-3.5" />}
      </button>
      {open && <div className="pl-2">{children}</div>}
    </div>
  );
}

/** Menu gauche dynamique (servi par /api/navigation) : Accueil, HAKIM AI, Workspaces, RUN, TRANSFORM, GROW, ... */
export function Sidebar() {
  const { shell } = useStore();
  const [collapsed, setCollapsed] = useState(() => window.innerWidth < 1100);
  const [nav, setNav] = useState<Navigation | null>(null);
  const [error, setError] = useState("");
  const wsKey = (shell?.workspaces ?? []).map((w) => w.workspace_id).join("|");
  useEffect(() => {
    api.navigation().then((n) => { setNav(n); setError(""); }).catch((e: Error) => setError(e.message));
  }, [wsKey]); // le groupe Workspaces suit le registre reel
  return (
    <nav className={cn("flex shrink-0 flex-col border-r border-hair py-2", collapsed ? "w-14" : "w-60")} aria-label="Navigation">
      <Link
        to="/transform/factory?creer=1"
        title="Créer un nouveau Workspace"
        className="mx-2 mb-2 flex h-8 items-center justify-center gap-1.5 rounded-md border border-brand-green text-[13px] font-medium hover:border-ink"
      >
        <Plus className="size-4" />
        {!collapsed && "Créer un nouveau Workspace"}
      </Link>
      <div className="min-h-0 flex-1 overflow-y-auto">
        {error && !collapsed && <p className="px-3 py-1 text-xxs">Menu indisponible : {error}</p>}
        {nav?.groupes.map((g) =>
          g.id === "home" || g.id === "hakim" ? (
            g.entries.map((e) => <EntryLink key={e.id} e={e} collapsed={collapsed} />)
          ) : (
            <Group key={g.id} label={g.id === "workspaces" ? `Workspaces (${g.entries.length})` : g.label} icon={iconFor(g.icon)} collapsed={collapsed} defaultOpen={["workspaces", "run", "transform", "grow"].includes(g.id)}>
              {g.entries.length === 0 && !collapsed && <p className="px-3 py-1 text-xxs text-muted">Aucun Workspace</p>}
              {g.entries.map((e) => <EntryLink key={e.id} e={e} collapsed={collapsed} />)}
            </Group>
          ),
        )}
      </div>
      <button
        type="button"
        onClick={() => setCollapsed(!collapsed)}
        className="mx-2 mt-1 flex h-8 items-center gap-2 px-2 text-xxs text-muted hover:text-ink"
        title={collapsed ? "Déplier le menu" : "Replier le menu"}
      >
        {collapsed ? <PanelLeftOpen className="size-4" /> : <PanelLeftClose className="size-4" />}
        {!collapsed && "Replier"}
      </button>
    </nav>
  );
}
