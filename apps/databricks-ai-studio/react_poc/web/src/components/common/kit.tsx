/** Composants transverses DISCOVERY (Develop Once - Use Everywhere) : chargement API, etats, tableaux, en-tetes. */
import { Loader2 } from "lucide-react";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { Breadcrumb, type Crumb } from "@/components/shell/Breadcrumb";
import { Badge, statusDot } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import type { Block, Etat } from "@/lib/api";
import { fmt } from "@/lib/utils";

/** Chargement d'une ressource d'API avec rechargement ; aucune donnee de repli en cas d'erreur. */
export function useApi<T>(load: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(load, deps);
  const reload = useCallback(() => {
    setLoading(true);
    run()
      .then((d) => {
        setData(d);
        setError("");
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [run]);
  useEffect(() => {
    reload();
  }, [reload]);
  return { data, error, loading, reload };
}

/** Action d'ecriture : confirmation explicite facultative, message, erreur. */
export function useAction() {
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const run = <R,>(fn: () => Promise<R>, done: (r: R) => string, confirmText?: string) => {
    if (confirmText && !window.confirm(confirmText)) return;
    setErr("");
    setMsg("");
    setBusy(true);
    Promise.resolve()
      .then(fn)
      .then((r) => setMsg(done(r)))
      .catch((e: Error) => setErr(e.message))
      .finally(() => setBusy(false));
  };
  const feedback = (
    <>
      {msg && <Note tone="ok">{msg}</Note>}
      {err && <Note tone="warn">{err}</Note>}
    </>
  );
  return { run, busy, feedback, setMsg, setErr };
}

/** Valeur JSON lisible (resultats de test, arguments d'outil, configurations). */
export function Json({ value }: { value: unknown }) {
  return <pre className="max-h-72 overflow-auto rounded-md border border-hair bg-white p-2 text-[11px]">{JSON.stringify(value, null, 2)}</pre>;
}

export function Note({ tone = "info", children }: { tone?: "info" | "ok" | "warn" | "ai"; children: ReactNode }) {
  const border = { info: "border-ink", ok: "border-brand-green", warn: "border-brand-orange", ai: "border-brand-purple" }[tone];
  return <p className={`mb-2 border-l-2 ${border} pl-2 text-xs`}>{children}</p>;
}

/** Etat de chargement / erreur / vide d'une page ou d'un bloc. */
export function Status({ loading, error, empty, emptyText = "Aucun élément." }: { loading?: boolean; error?: string; empty?: boolean; emptyText?: string }) {
  if (loading) return <p className="flex items-center gap-1.5 text-xs text-muted"><Loader2 className="size-3.5 animate-spin" /> Chargement…</p>;
  if (error) return <Note tone="warn">{error}</Note>;
  if (empty) return <p className="text-xs text-muted">{emptyText}</p>;
  return null;
}

export function BlockView<T>({ block, children }: { block: Block<T>; children: (v: T) => ReactNode }) {
  if (block.erreur) return <Note tone="warn">Indisponible : {block.erreur}</Note>;
  if (block.valeur === null || block.valeur === undefined) return <p className="text-xs text-muted">Aucune donnée.</p>;
  return <>{children(block.valeur)}</>;
}

const ETAT: Record<Etat, { label: string; dot: "green" | "purple" | "orange" }> = {
  operationnel: { label: "Opérationnel", dot: "green" },
  a_venir: { label: "À venir", dot: "orange" },
};

export function EtatBadge({ etat }: { etat: Etat }) {
  const e = ETAT[etat] ?? ETAT.a_venir;
  return <Badge dot={e.dot}>{e.label}</Badge>;
}

export function StatutBadge({ statut }: { statut: unknown }) {
  return <Badge dot={statusDot(String(statut ?? ""))}>{fmt(statut)}</Badge>;
}

/** Encart d'une capacite non developpee : jamais presentee comme operationnelle. */
export function Planned({ title, detail }: { title: string; detail: string }) {
  return (
    <Card accent="orange" className="mb-3">
      <CardContent className="pt-3">
        <div className="flex items-center gap-2">
          <p className="font-semibold">{title}</p>
          <EtatBadge etat="a_venir" />
        </div>
        <p className="mt-1 text-xs">{detail}</p>
      </CardContent>
    </Card>
  );
}

/** A3 : page ouverte depuis un Workspace (`?workspace=&from=&wsn=`) : le fil d'Ariane ramène à l'onglet d'origine. */
export function workspaceCrumbs(crumbs: Crumb[], params: URLSearchParams): Crumb[] {
  const ws = params.get("workspace");
  if (!ws) return crumbs;
  const tab = params.get("from");
  const back = `/workspaces/${encodeURIComponent(ws)}${tab ? `?tab=${encodeURIComponent(tab)}` : ""}`;
  return [{ label: "Accueil", to: "/" }, { label: "Mes Workspaces", to: "/" }, { label: params.get("wsn") || "Workspace", to: back },
    ...(tab ? [{ label: tab, to: back }] : []), ...crumbs.slice(-1)];
}

export function PageHeader({ crumbs, title, subtitle, actions }: { crumbs: Crumb[]; title: string; subtitle?: string; actions?: ReactNode }) {
  const [params] = useSearchParams();
  return (
    <>
      <Breadcrumb items={workspaceCrumbs(crumbs, params)} />
      <div className="mb-3 flex flex-wrap items-end gap-3">
        <div className="min-w-0 flex-1">
          <h1>{title}</h1>
          {subtitle && <p className="text-xs text-muted">{subtitle}</p>}
        </div>
        {actions}
      </div>
    </>
  );
}

export type Column<R> = { key: string; label: string; render?: (row: R) => ReactNode };

/** Tableau de donnees generique (colonnes declarees par la page ; valeurs brutes de l'API sinon). */
export function DataTable<R extends Record<string, unknown>>({ rows, columns, empty = "Aucun élément.", onRow }: { rows: R[]; columns: Column<R>[]; empty?: string; onRow?: (r: R) => void }) {
  if (!rows.length) return <p className="text-xs text-muted">{empty}</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-xs">
        <thead>
          <tr className="border-b border-hair text-xxs uppercase tracking-wide text-muted">
            {columns.map((c) => (
              <th key={c.key} className="px-2 py-1.5 font-semibold">{c.label}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} onClick={onRow ? () => onRow(r) : undefined} className={`border-b border-hair last:border-0 ${onRow ? "cursor-pointer hover:underline" : ""}`}>
              {columns.map((c) => (
                <td key={c.key} className="px-2 py-1.5 align-top">{c.render ? c.render(r) : fmt(r[c.key])}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Colonnes deduites des cles d'une ligne (tableaux techniques : monitoring, historiques). */
export function autoColumns<R extends Record<string, unknown>>(rows: R[], max = 8): Column<R>[] {
  return Object.keys(rows[0] ?? {})
    .filter((k) => typeof rows[0][k] !== "object" || rows[0][k] === null)
    .slice(0, max)
    .map((k) => ({ key: k, label: k.replace(/_/g, " ") }));
}

/** Défilement limité au conteneur défilant le plus proche. `scrollIntoView` fait défiler TOUS les ancêtres, y compris
 *  le shell à défilement masqué (#root, panneaux) : la mise en page remonte et l'écran paraît blanc. */
function scrollParent(el: HTMLElement | null): HTMLElement | null {
  let p = el?.parentElement ?? null;
  while (p && !/(auto|scroll)/.test(getComputedStyle(p).overflowY)) p = p.parentElement;
  return p;
}
export function scrollToEnd(el: HTMLElement | null) {
  const p = scrollParent(el);
  if (p) p.scrollTop = p.scrollHeight;
}
export function scrollToElement(el: HTMLElement | null, smooth = true) {
  const p = scrollParent(el);
  if (!el || !p) return;
  const top = p.scrollTop + el.getBoundingClientRect().top - p.getBoundingClientRect().top - 8;
  p.scrollTo({ top, behavior: smooth ? "smooth" : "auto" });
}

export function Section({ title, accent = "none", children, right }: { title: string; accent?: "green" | "purple" | "orange" | "ink" | "none"; children: ReactNode; right?: ReactNode }) {
  return (
    <Card accent={accent} className="mb-3">
      <div className="flex items-center gap-2 px-3 pt-3">
        <h2 className="flex-1 text-sm font-semibold">{title}</h2>
        {right}
      </div>
      <CardContent>{children}</CardContent>
    </Card>
  );
}
