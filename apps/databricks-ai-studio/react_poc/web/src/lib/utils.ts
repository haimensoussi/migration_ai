import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

export function initials(name: string): string {
  const parts = (name || "?").split(/[\s.@_-]+/).filter(Boolean);
  return ((parts[0]?.[0] ?? "?") + (parts[1]?.[0] ?? "")).toUpperCase();
}

export function fmt(v: unknown): string {
  if (v === null || v === undefined || v === "") return "\u2014";
  if (typeof v === "number") return Number.isInteger(v) ? v.toLocaleString("fr-FR") : v.toLocaleString("fr-FR", { maximumFractionDigits: 2 });
  return String(v);
}

/** Pages Streamlit citees par HAKIM ou les registres -> routes React equivalentes (sinon aucune). */
const STREAMLIT_ROUTES: Record<string, string> = {
  "views/agent_catalog.py": "/resources/agents",
  "views/equipes.py": "/resources/teams",
  "views/tool_catalog.py": "/resources/tools",
  "views/hakim.py": "/hakim",
  "views/factory_portal.py": "/transform/factory",
  "views/factory_home.py": "/transform/factory",
  "views/factory_cockpit.py": "/run/cockpit",
  "views/decisions.py": "/run/decisions",
  "views/action_center.py": "/run/actions",
  "views/learning.py": "/run/learning",
  "views/business_portal.py": "/run/business-portal",
  "views/transformation.py": "/transform/plans",
  "views/agent_mesh.py": "/transform/mesh",
  "views/business_skills.py": "/transform/skills",
  "views/marketplace.py": "/marketplace",
  "views/knowledge_center.py": "/resources/knowledge",
  "views/monitoring.py": "/governance/monitoring",
  "views/accueil.py": "/",
};

export function routeForPage(page: string | null | undefined): string | null {
  return page ? STREAMLIT_ROUTES[page] ?? null : null;
}
