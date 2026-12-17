/** Client de l'API FastAPI de DISCOVERY (memes services Python que l'application Streamlit). */

export type Valeur = number | string;
export type Libelle = { libelle: string; valeur: Valeur };

export type WorkspaceRef = { workspace_id: string; nom: string; domaine: string; statut: string };

export type Shell = {
  utilisateur: { email: string; nom: string; mode: string; admin: boolean };
  workspaces: WorkspaceRef[];
  workspace_actif: string;
  erreur: string;
  actions: { libelle: string; page: string; route: string | null }[];
  marque: { nom: string; signature: string; piliers: string[] };
};

export type Carte = WorkspaceRef & {
  revision: number;
  proprietaire: string;
  capacites: string[];
  conformite: string;
  conforme: boolean;
  organisation: boolean;
};

export type Activite = { date: string; workspace?: string; action: string; detail: string };

export type Factory = { cartes: Carte[]; kpis: Libelle[]; ressources: Record<string, number>; activites: Activite[] };

export type Enterprise = {
  totaux: Libelle[];
  workspaces: Record<string, Valeur>[];
  monitoring: Record<string, Valeur>[];
  growth_strategy: string;
};

export type Dimension = { valeur: Valeur; libelle: string; detail: string };

export type WorkspaceHome = {
  workspace_id: string;
  bandeau: { nom: string; domaine: string; statut: string; revision: number; derniere_activite: Activite | null };
  dimensions: Record<string, Dimension>;
  principal: string | null;
  travaux: Activite[];
  sources: string[];
  capacites: string[];
};

export type WsModule = { id: string; titre: string; route: string | null; etat: "disponible" | "a_configurer" | "partiel"; detail: string; reutilise: string };
export type WsDimension = { titre: string; modules: WsModule[]; prets: number; total: number };
export type WsPlan = {
  plan_id: string;
  nom: string;
  statut: string;
  lien: string;
  sources_communes: string[];
  recouvrement_pct: number | null;
  architecture?: { arch_id: string; statut: string } | null;
  workforce?: { spec_version: string; version: number; statut: string; employes: number; managers: number; equipes: number; missions: number; livrables: number; objectifs_saisis: number; objectifs_valides: number; en_preparation: boolean } | null;
};
export type WsDimensions = {
  workspace_id: string;
  nom: string;
  domaine: string;
  plans: WsPlan[];
  dimensions: Record<"BUILD" | "WORK" | "MANAGE" | "GROW", WsDimension>;
  autonomie: { n4: boolean; n5: boolean };
  avertissements: string[];
};
export type WsRow = Record<string, unknown>;
export type WsViews = {
  workspace_id: string;
  plan: WsPlan | null;
  avertissements: string[];
  livrables: { catalogue: WsRow[]; produits: WsRow[]; possibles: number; produits_distincts: number; versions: number; valides: number } | null;
  activite: { lignes: WsRow[]; total: number; types: string[] };
  performance: { lignes: WsRow[]; metier?: WsRow[]; technique?: WsRow[]; fenetre_jours: number; mesure: string; non_mesure: string } | null;
};

export type Kpi = {
  kpi: string;
  libelle: string;
  unite: string;
  sens: string;
  erreurs: string[];
  periode?: string;
  valeur?: number;
  variation_mensuelle_pct?: number;
  tendance?: string;
  serie?: { periode: string; valeur: number }[];
  source?: string;
  statut?: string;
  table?: string;
  formule?: string;
  alertes?: { severite: string; titre: string; message: string }[];
};

export type Cockpit = { workspace: string; kpis: Kpi[]; non_calcules?: number; seuils?: string; info?: string; en_erreur?: number };

export type MeshNode = {
  id: string;
  type: string;
  name: string;
  role: string;
  level: number;
  mission: string;
  skills: string[];
  tools: string[];
  tables: string[];
  team: string;
  route: string | null;
};

export type Mesh = { root: string | null; nodes: MeshNode[]; edges: [string, string][]; info?: string };

/** Business Portal d'un Workspace (portal_ops.business_portal) + registre des KPI (wf_kpi_registry). */
export type WorkspacePortal = {
  workspace: string;
  objectifs: string[];
  alertes: { niveau: "erreur" | "attention" | "info"; message: string }[];
  kpis: { kpi: string; agents: string[] }[];
  agents: { cle: string; nom: string; role: string; mission: string; statut: string }[];
  registre: { lignes: Record<string, unknown>[]; erreur: string };
  organisation: { org_ref: string | null; connue: boolean };
  sources: string[];
};

export type OrgPreview = { workspace_id: string; agents: number; equipes: number; kpis: number; avertissements: string[]; mesh: Mesh };

/** Cockpit KPI du domaine (backend/cockpit.py) : lecture seule, seuils et previsions avec leur statut. */
export type DomainCard = {
  kpi: string;
  libelle: string;
  unite: string;
  erreurs: string[];
  periode?: string;
  valeur?: number;
  variation_mensuelle_pct?: number | null;
  tendance?: string;
  source?: string;
  serie?: { periode: string; valeur: number }[];
  prevision?: { points?: Record<string, unknown>[]; methode?: string; fiable?: boolean; note?: string; indisponible?: string };
  alertes?: { severite: string; titre: string; message: string }[];
};
export type DomainCockpit = {
  equipe: string;
  nom: string;
  kpis: DomainCard[];
  alertes: number;
  critiques: number;
  statut_seuils: string;
  equipes: string[];
  horizon: number;
  cache: { reutilises: number; lus: number };
};

export type SearchHit = { type: string; label: string; detail: string; route: string | null; workspace_id?: string };

export type Proposition = {
  proposition: string;
  workflow: string;
  workspace: string;
  statut: string;
  propose_par: string;
  blocages: string;
  motif: string;
  peut_decider: boolean;
};

export type Ressource = { id: string; nom: string; categorie: string; description: string; statut: string; proprietaire: string };

export type HakimEvent = { outil: string; statut: string; arguments?: unknown; erreur?: string | null };

export type HakimMessage = {
  role: "user" | "assistant";
  content: string;
  events?: HakimEvent[];
  steps?: Record<string, unknown>[];
  nav?: { path: string; title: string; reason: string; route?: string | null; detail?: string }[];
  warning?: string | null;
  visuals?: string[];
  reports?: string[];
  excels?: HakimExcel[];
  mesh?: HakimMesh[];
};

/** Fichier Excel produit dans la conversation : telecharge via /api/hakim/files/{id}. */
export type HakimExcel = { id: string; titre: string; nom_fichier: string };
export type HakimKpi = { titre: string; reference: string; requete: string; indicateurs: { libelle: string; valeur: unknown; ecart?: string | null }[] };
export type HakimMeshStep = {
  outil: string; statut: string; erreur?: string | null; duree_ms?: number | null;
  agent?: string; question?: string; reponse?: string; echange?: unknown; validation_requise?: boolean;
  outils?: { outil: string; statut: string }[];
  visuels: string[]; excels: HakimExcel[]; kpis: HakimKpi[]; rapports: { id: string; titre: string }[];
  documents?: HakimDocument[];
};
/** Livrable multi-formats (generate_document) : tout format est genere a la demande, sans nouveau calcul. */
export type HakimDocument = {
  id: string; titre: string; modele: string; producteur: string; formats: string[]; disponibles: string[];
  ref?: string; version?: number; extrait?: boolean; erreur?: string;
};
export type DocumentPreview = { titre: string; modele: string; producteur: string; date: string; sources: string[];
  disponibles: string[]; html: string; svg: string; ref?: string; version?: number };
export type DocumentRecord = { ref: string; id: string; titre: string; producteur: string; mission: string; workspace: string;
  version: number; statut: string; preuve: string; produit_le: string; sources: string[]; formats: string[]; modele: string;
  extrait: boolean; reutilisations: number };
/** Resultat d'une delegation a une equipe (demander_a_equipe) : acheminement puis etapes de l'equipe. */
export type HakimMesh = { acheminement: string; etapes: HakimMeshStep[] };

export type HakimState = {
  conversation: string;
  tours: number;
  limite: number;
  display: HakimMessage[];
  pending: { outil: string; arguments: unknown; resume: string[] } | null;
  rapports: Record<string, { titre: string; markdown: string }>;
  visuels: Record<string, { type: string; titre: string }>;
  actif: boolean;
};

export type SmartArtElement = { texte: string; detail?: string; parent?: string };
export type SmartArt = {
  id: string; type: "smartart"; forme: "processus" | "cycle" | "hierarchie" | "relation" | "matrice"; titre: string;
  elements: SmartArtElement[]; liens: { de: string; vers: string; libelle?: string }[]; axe_x?: string; axe_y?: string;
};
export type GanttLever = { nom: string; description?: string; min: number; max: number; defaut: number; pas: number };
export type DashboardKpi = { titre: string; reference: string; requete: string; indicateurs: { libelle: string; valeur: unknown; ecart?: string | null }[] };
export type ChartVisual = {
  id: string; type: string; titre: string; x: string; y: string; couleur?: string | null; tri?: boolean; x_temporel?: boolean;
  colonnes: string[]; lignes: Record<string, unknown>[]; requete: string; tronque: boolean;
  // planning (gantt)
  fin?: string | null;
  // simulateur
  leviers?: GanttLever[] | null; formule?: string | null;
};
export type DashboardVisual = {
  id: string; type: "dashboard"; titre: string; description?: string; erreurs?: string[];
  panneaux: ChartVisual[]; kpis: DashboardKpi[];
};
export type MapVisual = {
  id: string; type: "carte"; titre: string; requete: string; nombre_points: number; message?: string | null;
  infobulle: string[]; points: Record<string, unknown>[]; tronque: boolean;
};
export type HakimVisualData = SmartArt | ChartVisual | MapVisual | DashboardVisual;

export type PageContext = { page: string; workspace?: string; workspace_nom?: string; ressource?: string; onglet?: string };

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, { ...init, headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) } });
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
    } catch {
      /* corps non JSON : message HTTP */
    }
    throw new ApiError(res.status, msg);
  }
  return (await res.json()) as T;
}

export const api = {
  shell: () => request<Shell>("/api/shell"),
  search: (q: string) => request<{ q: string; resultats: SearchHit[] }>(`/api/search?q=${encodeURIComponent(q)}`),
  factory: () => request<Factory>("/api/factory"),
  enterprise: () => request<Enterprise>("/api/enterprise-cockpit"),
  createWorkspace: (body: { nom: string; domaine: string; objectifs: string; sources: string }) =>
    request<{ proposition: string; statut: string; blocages: string[] }>("/api/workspaces", { method: "POST", body: JSON.stringify(body) }),
  proposals: () => request<{ propositions: Proposition[]; executions: Record<string, unknown>[] }>("/api/proposals"),
  decide: (id: string, approuver: boolean, motif = "") =>
    request<{ statut: string; detail: string }>(`/api/proposals/${encodeURIComponent(id)}/decision`, {
      method: "POST",
      body: JSON.stringify({ approuver, motif }),
    }),
  workspace: (id: string) => request<WorkspaceHome>(`/api/workspaces/${encodeURIComponent(id)}`),
  cockpit: (id: string, refresh = false) => request<Cockpit>(`/api/workspaces/${encodeURIComponent(id)}/cockpit?refresh=${refresh}`),
  mesh: (id: string, couches = "agents") =>
    request<Mesh>(`/api/workspaces/${encodeURIComponent(id)}/mesh?couches=${encodeURIComponent(couches)}`),
  portal: (id: string) => request<WorkspacePortal>(`/api/workspaces/${encodeURIComponent(id)}/portal`),
  dimensions: (id: string, refresh = false) =>
    request<WsDimensions>(`/api/workspaces/${encodeURIComponent(id)}/dimensions?refresh=${refresh}`),
  workspaceViews: (id: string, type = "", depuis = "", refresh = false) =>
    request<WsViews>(
      `/api/workspaces/${encodeURIComponent(id)}/views?type=${encodeURIComponent(type)}&depuis=${encodeURIComponent(depuis)}&refresh=${refresh}`,
    ),
  orgGenerate: (id: string) => request<OrgPreview>(`/api/workspaces/${encodeURIComponent(id)}/org/generate`, { method: "POST" }),
  orgLink: (id: string) =>
    request<{ lie: boolean; org_ref: string; message: string; registre_ok: boolean }>(`/api/workspaces/${encodeURIComponent(id)}/org/link`, { method: "POST" }),
  domainCockpit: (team: string, horizon: number, refresh = false) =>
    request<DomainCockpit>(`/api/eia/cockpit?team=${encodeURIComponent(team)}&horizon=${horizon}&refresh=${refresh}`),
  resources: (kind: string) => request<{ type: string; elements: Ressource[] }>(`/api/resources/${encodeURIComponent(kind)}`),
  hakim: () => request<HakimState>("/api/hakim"),
  hakimReset: () => request<HakimState>("/api/hakim/reset", { method: "POST" }),
  hakimReportUrl: (id: string, format: "html" | "md") => `/api/hakim/reports/${encodeURIComponent(id)}/download?format=${format}`,
  hakimFileUrl: (id: string) => `/api/hakim/files/${encodeURIComponent(id)}`,
  hakimDocumentUrl: (id: string, format: string) => `/api/hakim/documents/${encodeURIComponent(id)}/download?format=${encodeURIComponent(format)}`,
  documentUrl: (ref: string, format: string) => `/api/documents/download?ref=${encodeURIComponent(ref)}&format=${encodeURIComponent(format)}`,
  hakimVisual: (id: string) => request<HakimVisualData>(`/api/hakim/visuals/${encodeURIComponent(id)}`),
  hakimReport: (id: string) => request<{ titre: string; markdown: string; html: string }>(`/api/hakim/reports/${encodeURIComponent(id)}`),
  // RUN - TRANSFORM - GROW - Gouvernance (platform_routes.py)
  navigation: () => request<Navigation>("/api/navigation"),
  home: () => request<Home>("/api/home"),
  get: <T = Record<string, unknown>>(path: string) => request<T>(`/api/${path}`),
  post: <T = Record<string, unknown>>(path: string, body: unknown = {}) =>
    request<T>(`/api/${path}`, { method: "POST", body: JSON.stringify(body) }),
  put: <T = Record<string, unknown>>(path: string, body: unknown = {}) =>
    request<T>(`/api/${path}`, { method: "PUT", body: JSON.stringify(body) }),
};

/** Etat declare par l'API pour chaque entree : jamais de capacite future presentee comme operationnelle. */
export type Etat = "operationnel" | "a_venir";

export type NavEntry = { id: string; label: string; icon: string; route: string | null; etat: Etat; detail: string; core?: string };
export type NavGroup = { id: string; label: string; icon: string; pilier?: string; entries: NavEntry[] };
export type Navigation = { groupes: NavGroup[]; couverture: Record<Etat, number>; erreur: string };

/** Couverture fonctionnelle V1.1 (coverage_registry.py) : fonctionnalites de l'ancienne version, etat et lot. */
export type CoverageStats = { total: number; M: number; P: number; X: number; stricte: number; ponderee: number };
export type Coverage = CoverageStats & {
  espaces: (CoverageStats & { espace: string })[];
  restant_par_lot: { lot: number; fonctionnalites: number }[];
};

/** Bloc d'une page de synthese : valeur ou erreur (un bloc en erreur n'empeche pas les autres). */
export type Block<T> = { valeur: T | null; erreur: string };

export type Home = {
  enterprise: Block<{ totaux: Libelle[]; workspaces: Record<string, Valeur>[] }>;
  decisions: Block<{ ouvertes: number; m3: number; en_retard: number; prioritaires: { id: string; titre: string; classe: string; statut: string }[] }>;
  actions: Block<{ en_cours: number; echecs: number; liste: { id: string; titre: string; niveau: string; statut: string }[] }>;
  apprentissage: Block<number>;
  grow: { etat: Etat; detail: string };
  couverture: Record<Etat, number>;
  fonctionnel: Coverage;
};

export type SseHandlers = {
  start?: () => void;
  delta?: (text: string) => void;
  reset?: () => void;
  tool?: (ev: HakimEvent) => void;
  error?: (message: string) => void;
  done?: (state: HakimState) => void;
};

/** Lecture SSE d'une requete POST (EventSource ne permet que GET). */
export async function postSse(path: string, body: unknown, on: SseHandlers, signal?: AbortSignal): Promise<void> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok || !res.body) {
    on.error?.(`${res.status} ${res.statusText}`);
    return;
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
    let cut = buffer.indexOf("\n\n");
    while (cut >= 0) {
      dispatch(buffer.slice(0, cut), on);
      buffer = buffer.slice(cut + 2);
      cut = buffer.indexOf("\n\n");
    }
  }
  if (buffer.trim()) dispatch(buffer, on);
}

function dispatch(block: string, on: SseHandlers): void {
  let event = "message";
  const data: string[] = [];
  for (const line of block.split("\n")) {
    if (line.startsWith(":")) continue; // commentaire de maintien de connexion
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
  }
  if (!data.length) return;
  let payload: unknown;
  try {
    payload = JSON.parse(data.join("\n"));
  } catch {
    return;
  }
  const p = payload as Record<string, unknown>;
  switch (event) {
    case "start":
      on.start?.();
      break;
    case "delta":
      on.delta?.(String(p.text ?? ""));
      break;
    case "reset":
      on.reset?.();
      break;
    case "tool":
      on.tool?.(payload as HakimEvent);
      break;
    case "error":
      on.error?.(String(p.message ?? "Erreur"));
      break;
    case "done":
      on.done?.(payload as HakimState);
      break;
  }
}
