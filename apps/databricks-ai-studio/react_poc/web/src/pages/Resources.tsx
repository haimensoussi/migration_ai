import { Check, MessageSquare, PencilLine, Send } from "lucide-react";
import { useEffect, useState, type MouseEvent } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useAction } from "@/components/common/kit";
import { Breadcrumb } from "@/components/shell/Breadcrumb";
import { Badge, statusDot } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api, type Ressource } from "@/lib/api";
import { usePageContext, useStore } from "@/lib/store";

type Demande = { request_id?: string; agent_id?: string };

const TITLES: Record<string, string> = { agents: "Agents", teams: "Équipes", tools: "Outils" };

/** Ressources partagées visibles par l'utilisateur (publiées ou à lui), lues dans les registres existants. */
export default function Resources() {
  const { kind = "agents" } = useParams();
  const title = TITLES[kind] ?? kind;
  const [rows, setRows] = useState<Ressource[] | null>(null);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState("");
  const [picked, setPicked] = useState<Ressource | null>(null);
  const [pending, setPending] = useState<Demande[]>([]);       // demandes que l'utilisateur peut valider
  const [tick, setTick] = useState(0);
  const act = useAction();
  const nav = useNavigate();
  const me = (useStore().shell?.utilisateur.email ?? "").toLowerCase();
  usePageContext({ page: `Ressources · ${title}`, ressource: picked?.nom }, [`Quels ${title.toLowerCase()} utiliser pour mon Workspace ?`]);

  useEffect(() => {
    setRows(null);
    setError("");
    api
      .resources(kind)
      .then((r) => setRows(r.elements))
      .catch((e: Error) => setError(e.message));
    if (kind === "agents")
      api
        .get<{ a_valider: Demande[] }>("maker/validation")
        .then((v) => setPending(v.a_valider ?? []))
        .catch(() => setPending([]));                         // la liste reste utilisable sans le circuit de validation
  }, [kind, tick]);
  useEffect(() => setPicked(null), [kind]);

  const stop = (fn: () => void) => (e: MouseEvent) => {
    e.stopPropagation();
    fn();
  };
  const refresh = () => setTick((t) => t + 1);
  // Soumission par le proprietaire, publication par le valideur du domaine : memes routes que l'AI Employee Builder.
  const submit = (r: Ressource) =>
    act.run(
      () => api.post<{ demande?: string; avertissements?: string[] }>(`maker/agents/${encodeURIComponent(r.id)}/actions/submit`),
      (x) => {
        refresh();
        return `${r.nom} soumis à validation${x.demande ? ` (demande ${x.demande})` : ""}${x.avertissements?.length ? ` — ${x.avertissements.join(" ; ")}` : ""}.`;
      },
      `Soumettre ${r.nom} au responsable de son domaine ?`,
    );
  const publish = (r: Ressource, rid: string) =>
    act.run(
      () => api.post<{ statut: string }>(`maker/validation/${encodeURIComponent(rid)}`, { approuver: true, note: "" }),
      (x) => {
        refresh();
        return `${r.nom} : ${x.statut}.`;
      },
      `Publier ${r.nom} ? La décision est tracée.`,
    );

  const agentActions = (r: Ressource) => {
    const owner = !!me && (r.proprietaire ?? "").toLowerCase() === me;
    const rid = pending.find((d) => d.agent_id === r.id)?.request_id;
    const canSubmit = owner && r.statut !== "archive" && r.statut !== "en_validation";
    return (
      <div className="mt-2 flex flex-wrap gap-1">
        <Button size="sm" variant="outline" onClick={stop(() => nav(`/transform/maker/agents/${encodeURIComponent(r.id)}`))}>
          <PencilLine /> {owner ? "Modifier et tester" : "Ouvrir"}
        </Button>
        <Button size="sm" variant="ghost" onClick={stop(() => nav(`/chat?agent=${encodeURIComponent(r.id)}`))}>
          <MessageSquare /> Chat
        </Button>
        {canSubmit && (
          <Button size="sm" variant="secondary" disabled={act.busy} onClick={stop(() => submit(r))}>
            <Send /> Soumettre
          </Button>
        )}
        {rid && (
          <Button size="sm" disabled={act.busy} onClick={stop(() => publish(r, rid))}>
            <Check /> Publier
          </Button>
        )}
        {r.statut === "en_validation" && !rid && <p className="w-full text-xxs text-muted">En attente du responsable du domaine.</p>}
      </div>
    );
  };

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
      {act.feedback}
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
              {kind === "agents" && picked?.id === r.id && agentActions(r)}
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
