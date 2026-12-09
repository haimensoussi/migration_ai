/** Business Portal d'un Workspace : objectifs, alertes, KPI candidats et agents porteurs, registre des KPI, agents,
 *  et organisation des agents (AG10) : génération en aperçu, puis liaison confirmée par l'utilisateur. */
import { Link2, Sparkles } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { DataTable, Note, PageHeader, Section, Status, useApi } from "@/components/common/kit";
import { AgentMesh } from "@/components/mesh/AgentMesh";
import { Button } from "@/components/ui/button";
import { api, type OrgPreview, type WorkspacePortal as Portal } from "@/lib/api";
import { usePageContext } from "@/lib/store";

const HOME = { label: "Accueil", to: "/" };
const LEVEL: Record<string, { label: string; border: string }> = {
  erreur: { label: "Erreur", border: "border-brand-orange" },
  attention: { label: "Attention", border: "border-brand-orange" },
  info: { label: "Information", border: "border-brand-purple" },
};

function Organisation({ id, portal, onLinked }: { id: string; portal: Portal; onLinked: () => void }) {
  const [preview, setPreview] = useState<OrgPreview | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const run = (p: Promise<unknown>) => {
    setBusy(true);
    setErr("");
    return p.catch((e: Error) => setErr(e.message)).finally(() => setBusy(false));
  };
  const o = portal.organisation;
  return (
    <Section title="Organisation des agents (AG10)" accent="purple">
      <p className="text-xs">
        L'EIA Architect (AG10) conçoit l'organisation à partir de la structure des sources du Workspace, lues avec vos droits. Aucun agent
        prédéfini. La liaison au Workspace est une décision humaine.
      </p>
      <p className="mt-1 text-xxs text-muted">
        Sources : {portal.sources.join(", ") || "aucune"}
        {o.org_ref ? ` · organisation liée : ${o.org_ref}` : ""}
        {o.org_ref && !o.connue ? " (contenu non chargé : organisation introuvable, régénérez-la)" : ""}
      </p>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <Button size="sm" variant="outline" disabled={busy} onClick={() => void run(api.orgGenerate(id).then((p) => { setPreview(p); setConfirm(false); setMsg(""); }))}>
          <Sparkles /> {busy && !preview ? "Découverte et conception…" : "Générer l'organisation (AG10)"}
        </Button>
        {preview && !confirm && (
          <Button size="sm" disabled={busy} onClick={() => setConfirm(true)}>
            <Link2 /> Valider et lier au Workspace
          </Button>
        )}
        {preview && confirm && (
          <>
            <span className="text-xs">Lier cette organisation au Workspace et enregistrer ses KPI candidats (à valider) ?</span>
            <Button size="sm" disabled={busy} onClick={() => void run(api.orgLink(id).then((r) => { setMsg(r.message); setPreview(null); setConfirm(false); onLinked(); }))}>
              Confirmer la liaison
            </Button>
            <Button size="sm" variant="ghost" disabled={busy} onClick={() => setConfirm(false)}>
              Annuler
            </Button>
          </>
        )}
      </div>
      {err && <p className="mt-1 border-l-2 border-brand-orange pl-2 text-xs">{err}</p>}
      {msg && <p className="mt-1 border-l-2 border-brand-green pl-2 text-xs">{msg}</p>}
      {preview && (
        <div className="mt-2">
          <p className="text-xs">
            {preview.agents} agents · {preview.equipes} équipes · {preview.kpis} KPI candidats · à valider
          </p>
          {preview.avertissements.map((w) => (
            <p key={w} className="mt-1 border-l-2 border-brand-orange pl-2 text-xs">{w}</p>
          ))}
          {preview.mesh.nodes.length > 0 ? <AgentMesh mesh={preview.mesh} selected={null} onSelect={() => undefined} /> : <p className="text-xs">{preview.mesh.info}</p>}
        </div>
      )}
    </Section>
  );
}

export function WorkspacePortal() {
  const { id = "" } = useParams();
  const { data, error, loading, reload } = useApi(() => api.portal(id), [id]);
  usePageContext({ page: "Business Portal", workspace: id, workspace_nom: data?.workspace }, ["Résumer les alertes de ce Workspace", "Quels KPI sont à valider ?"]);
  return (
    <div>
      <PageHeader
        crumbs={[HOME, { label: "RUN" }, { label: "Business Portal", to: "/run/business-portal" }, { label: data?.workspace ?? id }]}
        title={`Business Portal${data ? ` · ${data.workspace}` : ""}`}
        subtitle="Objectifs, alertes, KPI et agents du Workspace."
        actions={<Link to={`/workspaces/${encodeURIComponent(id)}`} className="text-xs underline">Accueil du Workspace</Link>}
      />
      <Status loading={loading} error={error} />
      {data && (
        <>
          <Section title="Objectifs" accent="green">
            {data.objectifs.length === 0 ? <p className="text-xs text-muted">Aucun objectif défini.</p> : (
              <ul className="list-disc pl-5 text-xs">{data.objectifs.map((o) => <li key={o}>{o}</li>)}</ul>
            )}
          </Section>
          <Section title={`Alertes (${data.alertes.length})`} accent="orange">
            {data.alertes.length === 0 && <p className="text-xs text-muted">Aucune alerte.</p>}
            {data.alertes.map((a, i) => {
              const l = LEVEL[a.niveau] ?? LEVEL.info;
              return (
                <p key={i} className={`mt-1 border-l-2 ${l.border} pl-2 text-xs`}>
                  <b>{l.label}</b> · {a.message}
                </p>
              );
            })}
          </Section>
          <Section title="KPI du Workspace" accent="green">
            {data.kpis.length === 0 ? <p className="text-xs text-muted">Aucun KPI : organisation non générée.</p> : (
              <>
                <p className="mb-1 text-xxs text-muted">
                  KPI candidats déduits de la structure des sources, à valider par le métier. Valeurs : <Link className="underline" to={`/workspaces/${encodeURIComponent(id)}`}>Business Cockpit</Link> et <Link className="underline" to="/run/domain-cockpit">Cockpit de domaine</Link>.
                </p>
                <DataTable rows={data.kpis.map((k) => ({ KPI: k.kpi, Agents: k.agents.join(", ") }))} columns={[{ key: "KPI", label: "KPI" }, { key: "Agents", label: "Agents porteurs" }]} />
              </>
            )}
          </Section>
          <Section title={`Registre des KPI (${data.registre.lignes.length})`} accent="ink">
            {data.registre.erreur && <Note tone="warn">{data.registre.erreur}</Note>}
            <DataTable
              rows={data.registre.lignes}
              empty="Aucun KPI enregistré : ils sont enregistrés à la liaison de l'organisation."
              columns={[{ key: "kpi_id", label: "KPI" }, { key: "label", label: "Libellé" }, { key: "unit", label: "Unité" }, { key: "table_name", label: "Table" }, { key: "status", label: "Statut" }]}
            />
          </Section>
          <Section title={`Agents du Workspace (${data.agents.length})`} accent="purple">
            {data.agents.length === 0 && <p className="text-xs text-muted">Aucun agent : organisation non générée.</p>}
            <div className="grid gap-2 md:grid-cols-2">
              {data.agents.map((a) => (
                <div key={a.cle} className="rounded-md border border-hair px-2 py-1.5 text-xs">
                  <p><b>{a.nom}</b>{a.role ? ` · ${a.role}` : ""}</p>
                  <p className="text-muted">{a.mission}{a.mission ? " · " : ""}{a.statut}</p>
                </div>
              ))}
            </div>
            {data.agents.length > 0 && <Link to="/transform/eia-factory" className="mt-2 inline-block text-xs underline">Construire les agents dans Team Builder</Link>}
          </Section>
          <Organisation id={id} portal={data} onLinked={reload} />
        </>
      )}
    </div>
  );
}
