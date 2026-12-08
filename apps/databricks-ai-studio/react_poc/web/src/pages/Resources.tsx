import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Breadcrumb } from "@/components/shell/Breadcrumb";
import { Badge, statusDot } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api, type Ressource } from "@/lib/api";
import { usePageContext } from "@/lib/store";

const TITLES: Record<string, string> = { agents: "Agents", teams: "Équipes", tools: "Outils" };

/** Ressources partagées visibles par l'utilisateur (publiées ou à lui), lues dans les registres existants. */
export default function Resources() {
  const { kind = "agents" } = useParams();
  const title = TITLES[kind] ?? kind;
  const [rows, setRows] = useState<Ressource[] | null>(null);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState("");
  const [picked, setPicked] = useState<Ressource | null>(null);
  usePageContext({ page: `Ressources · ${title}`, ressource: picked?.nom }, [`Quels ${title.toLowerCase()} utiliser pour mon Workspace ?`]);

  useEffect(() => {
    setRows(null);
    setPicked(null);
    setError("");
    api
      .resources(kind)
      .then((r) => setRows(r.elements))
      .catch((e: Error) => setError(e.message));
  }, [kind]);

  const q = filter.trim().toLowerCase();
  const shown = (rows ?? []).filter((r) => !q || `${r.nom} ${r.categorie} ${r.description}`.toLowerCase().includes(q));
  return (
    <div>
      <Breadcrumb items={[{ label: "Factory Portal", to: "/" }, { label: "Ressources partagées" }, { label: title }]} />
      <div className="mb-3 flex items-center gap-3">
        <h1 className="flex-1">
          {title} <span className="text-xs font-normal text-muted">{rows ? `${shown.length}/${rows.length}` : ""}</span>
        </h1>
        <Input className="max-w-xs" placeholder="Filtrer…" value={filter} onChange={(e) => setFilter(e.target.value)} />
      </div>
      {error && <p className="border-l-2 border-brand-orange pl-2 text-xs">{error}</p>}
      {rows && rows.length === 0 && <p className="text-xs text-muted">Aucun élément visible.</p>}
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {shown.map((r) => (
          <Card
            key={r.id}
            accent={picked?.id === r.id ? "purple" : "none"}
            className="cursor-pointer hover:border-ink"
            onClick={() => setPicked(picked?.id === r.id ? null : r)}
          >
            <CardContent className="pt-2.5">
              <div className="flex items-center gap-2">
                <p className="min-w-0 flex-1 truncate font-semibold">{r.nom}</p>
                {r.statut && <Badge dot={statusDot(r.statut)}>{r.statut}</Badge>}
              </div>
              {r.categorie && <p className="text-xxs text-muted">{r.categorie}</p>}
              <p className={picked?.id === r.id ? "mt-1 text-xs" : "mt-1 line-clamp-2 text-xs"}>{r.description || "—"}</p>
              {picked?.id === r.id && <p className="mt-1 text-xxs text-muted">Propriétaire : {r.proprietaire || "—"} · contexte transmis à HAKIM</p>}
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
