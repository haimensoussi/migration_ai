/** AI Factory : point d'entree unique vers les pages existantes pour concevoir, tester, publier et piloter les
 *  AI Employees et les AI Workforces. Aucune regle ici : chaque lien ouvre une page deja servie par l'API. */
import { Link } from "react-router-dom";
import { DataTable, Note, PageHeader, Section, Status, useApi } from "@/components/common/kit";
import { Card, CardContent } from "@/components/ui/card";
import { api } from "@/lib/api";
import { usePageContext, useStore } from "@/lib/store";

type Row = Record<string, unknown>;
type Lien = { titre: string; route: string; detail: string };

const GROUPES: { titre: string; accent: "green" | "purple" | "orange" | "ink"; liens: Lien[] }[] = [
  { titre: "Concevoir", accent: "green", liens: [
    { titre: "AI Employee Builder", route: "/transform/maker/agents", detail: "Créer ou modifier un AI Employee, le tester puis le soumettre." },
    { titre: "AI Workforce", route: "/transform/eia-factory", detail: "Assembler, organiser et tester les AI Teams (Team Designer, Mes équipes)." },
    { titre: "Nouveau Workspace", route: "/workspaces/new", detail: "Créer un Workspace puis générer son AI Workforce dans l'EIA Factory (onglet BUILD)." },
    { titre: "Tool Builder", route: "/transform/maker/tools", detail: "Concevoir, tester et publier les outils des agents." },
    { titre: "Flux Builder", route: "/transform/maker/flux", detail: "Flux et automatisations." },
    { titre: "Business Skills", route: "/transform/skills", detail: "Catalogue des compétences métier." },
    { titre: "Knowledge Center", route: "/resources/knowledge", detail: "Documents et collections utilisés par les agents." },
  ] },
  { titre: "Tester et publier", accent: "purple", liens: [
    { titre: "Catalogue des AI Employees", route: "/resources/agents", detail: "Modifier, tester, soumettre et publier directement depuis la liste." },
    { titre: "Chat", route: "/chat", detail: "Tester un ou plusieurs agents avec @." },
    { titre: "Validation des publications", route: "/governance/validation", detail: "Décision du responsable de domaine (tracée)." },
    { titre: "Catalogue des AI Teams", route: "/resources/teams", detail: "Équipes visibles (publiées ou à vous)." },
  ] },
  { titre: "Piloter", accent: "orange", liens: [
    { titre: "Missions", route: "/run/missions", detail: "Missions des équipes d'agents." },
    { titre: "Alertes", route: "/run/alertes", detail: "Alertes métier et techniques." },
    { titre: "Agent Mesh", route: "/transform/mesh", detail: "Carte de l'organisation des agents." },
    { titre: "Enterprise Cockpit", route: "/run/cockpit", detail: "Indicateurs consolidés." },
  ] },
];

export function AiFactory() {
  usePageContext({ page: "AI Factory" }, ["Comment publier un AI Employee ?", "Ouvrir l'AI Workforce d'un plan"]);
  const plans = useApi(() => api.get<{ plans: Row[] }>("transformation/plans"));
  const { shell } = useStore();
  const wss = (shell?.workspaces ?? []).filter((w) => w.statut !== "archive");
  return (
    <div>
      <PageHeader crumbs={[{ label: "Accueil", to: "/" }, { label: "AI Factory" }]} title="AI Factory"
        subtitle="Tous les liens utiles pour concevoir, tester, publier et piloter les AI Employees et les AI Workforces." />
      {/* Recette UX (SC02) : l'EIA Factory se lance depuis le Workspace (onglet BUILD), pas depuis un plan. */}
      <Section title="EIA Factory de vos Workspaces" accent="green">
        <DataTable rows={wss as unknown as Row[]} empty="Aucun Workspace : créez-en un." columns={[
          { key: "nom", label: "Workspace" },
          { key: "domaine", label: "Domaine" },
          { key: "workspace_id", label: "Ouvrir", render: (r) => {
            const w = `/workspaces/${encodeURIComponent(String(r.workspace_id))}`;
            return (
              <span className="flex gap-3">
                <Link className="underline" to={`${w}?tab=BUILD`}>EIA Factory (BUILD)</Link>
                <Link className="underline" to={`${w}?tab=WORK`}>WORK</Link>
                <Link className="underline" to={`${w}?tab=MANAGE`}>MANAGE</Link>
                <Link className="underline" to={`${w}?tab=GROW`}>GROW</Link>
              </span>
            );
          } },
        ]} />
      </Section>
      {GROUPES.map((g) => (
        <Section key={g.titre} title={g.titre} accent={g.accent}>
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {g.liens.map((l) => (
              <Link key={l.route} to={l.route} className="block">
                <Card className="h-full hover:border-ink">
                  <CardContent className="pt-2.5">
                    <p className="font-semibold">{l.titre}</p>
                    <p className="mt-1 text-xs text-muted">{l.detail}</p>
                  </CardContent>
                </Card>
              </Link>
            ))}
          </div>
        </Section>
      ))}
      <Section title="AI Workforce par plan (historique, hors Workspace)" accent="ink">
        <Note>Plans créés avant les Workspaces autonomes (référence). Pour un nouveau domaine, passez par un Workspace.</Note>
        <Status loading={plans.loading} error={plans.error} />
        {plans.data && (
          <DataTable rows={plans.data.plans} empty="Aucun plan de transformation." columns={[
            { key: "name", label: "Plan", render: (r) => <Link className="underline" to={`/transform/plans/${encodeURIComponent(String(r.plan_id))}`}>{String(r.name ?? r.plan_id)}</Link> },
            { key: "status", label: "Statut" },
            { key: "owner", label: "Propriétaire" },
            { key: "plan_id", label: "AI Workforce", render: (r) => <Link className="underline" to={`/transform/plans/${encodeURIComponent(String(r.plan_id))}/workforce`}>Ouvrir l'AI Workforce</Link> },
          ]} />
        )}
      </Section>
    </div>
  );
}
