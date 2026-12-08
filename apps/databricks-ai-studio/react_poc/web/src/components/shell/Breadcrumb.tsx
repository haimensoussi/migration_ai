import { ChevronRight } from "lucide-react";
import { Fragment } from "react";
import { Link } from "react-router-dom";

export type Crumb = { label: string; to?: string };

/** Fil d'Ariane cliquable : chaque niveau parent est un lien ; le niveau courant est en gras. */
export function Breadcrumb({ items }: { items: Crumb[] }) {
  return (
    <nav aria-label="Fil d'Ariane" className="mb-2 flex items-center gap-1 text-xs">
      {items.map((c, i) => {
        const last = i === items.length - 1;
        return (
          <Fragment key={`${c.label}-${i}`}>
            {i > 0 && <ChevronRight className="size-3 text-muted" />}
            {c.to && !last ? (
              <Link to={c.to} className="text-ink hover:underline">
                {c.label}
              </Link>
            ) : (
              <span className={last ? "font-semibold" : ""}>{c.label}</span>
            )}
          </Fragment>
        );
      })}
    </nav>
  );
}
