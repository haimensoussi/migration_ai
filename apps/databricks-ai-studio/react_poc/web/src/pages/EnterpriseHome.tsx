import { Activity, Compass, Scale, Workflow, Zap } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { ACCENTS, Tile } from "@/components/charts/KpiCard";
import { BlockView, EtatBadge, Note, PageHeader, Section, StatutBadge, Status, useApi } from "@/components/common/kit";
import { api } from "@/lib/api";
import { usePageContext, useStore } from "@/lib/store";

/** Enterprise Home : synthese RUN / TRANSFORM / GROW a partir des seuls services reels (aucune valeur inventee). */
export default function EnterpriseHome() {
  usePageContext({ page: "Enterprise Home" }, [
    "Quelle est la situation de l'entreprise aujourd'hui ?",
    "Quelles décisions sont prioritaires ?",
    "Quels risques et opportunités vois-tu ?",
  ]);
  const nav = useNavigate();
  const { shell, ask, setHakimOpen } = useStore();
  const { data, error, loading } = useApi(api.home);
  const recommend = () => {
    setHakimOpen(true);
    void ask("Donne-moi tes recommandations prioritaires pour l'entreprise, en citant les sources utilisées.");
  };
  return (
    <div>
      <PageHeader
        crumbs={[{ label: "Accueil" }]}
        title={`Bonjour${shell?.utilisateur.nom ? `, ${shell.utilisateur.nom}` : ""}`}
        subtitle="DISCOVERY — The Enterprise Copilot : piloter (RUN), transformer (TRANSFORM), développer (GROW)."
        actions={<button type="button" onClick={recommend} className="h-8 rounded-md border border-brand-purple px-3 text-[13px] hover:border-ink">Recommandations de HAKIM</button>}
      />
      <Status loading={loading} error={error} />
      {data && (
        <>
          <div className="mb-3 grid grid-cols-2 gap-2 lg:grid-cols-4">
            <Tile label="Décisions ouvertes" icon={Scale} accent="purple" value={data.decisions.valeur?.ouvertes ?? "—"} hint={data.decisions.erreur || `dont M3 : ${data.decisions.valeur?.m3 ?? 0}`} onClick={() => nav("/run/decisions")} />
            <Tile label="Décisions en retard" icon={Scale} accent="orange" value={data.decisions.valeur?.en_retard ?? "—"} onClick={() => nav("/run/decisions")} />
            <Tile label="Actions en cours" icon={Zap} accent="green" value={data.actions.valeur?.en_cours ?? "—"} hint={data.actions.erreur || `échecs : ${data.actions.valeur?.echecs ?? 0}`} onClick={() => nav("/run/actions")} />
            <Tile label="Enseignements à valider" icon={Activity} accent="ink" value={data.apprentissage.valeur ?? "—"} hint={data.apprentissage.erreur} onClick={() => nav("/run/learning")} />
          </div>
          <div className="grid gap-3 lg:grid-cols-3">
            <Section title="RUN — Performance globale" accent="green">
              <BlockView block={data.enterprise}>
                {(v) => (
                  <div className="grid grid-cols-2 gap-2">
                    {v.totaux.map((t, i) => (
                      <Tile key={t.libelle} label={t.libelle} value={t.valeur} accent={ACCENTS[i % ACCENTS.length]} />
                    ))}
                  </div>
                )}
              </BlockView>
            </Section>
            <Section title="Décisions prioritaires" accent="purple">
              <BlockView block={data.decisions}>
                {(v) =>
                  v.prioritaires.length ? (
                    <ul className="space-y-1 text-xs">
                      {v.prioritaires.map((d) => (
                        <li key={d.id} className="flex items-center gap-2">
                          <span className="font-semibold">{d.classe}</span>
                          <span className="flex-1 truncate">{d.titre}</span>
                          <StatutBadge statut={d.statut} />
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-xs text-muted">Aucune décision en attente.</p>
                  )
                }
              </BlockView>
            </Section>
            <Section title="Actions en cours" accent="ink">
              <BlockView block={data.actions}>
                {(v) =>
                  v.liste.length ? (
                    <ul className="space-y-1 text-xs">
                      {v.liste.map((a) => (
                        <li key={a.id} className="flex items-center gap-2">
                          <span className="font-semibold">{a.niveau}</span>
                          <span className="flex-1 truncate">{a.titre}</span>
                          <StatutBadge statut={a.statut} />
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-xs text-muted">Aucune action en cours.</p>
                  )
                }
              </BlockView>
            </Section>
          </div>
          <div className="grid gap-3 lg:grid-cols-3">
            <Section title="TRANSFORM — Workspaces actifs" accent="green" right={<Workflow className="size-4" />}>
              <ul className="space-y-1 text-xs">
                {(shell?.workspaces ?? []).filter((w) => w.statut !== "archive").map((w) => (
                  <li key={w.workspace_id}>
                    <button type="button" className="hover:underline" onClick={() => nav(`/workspaces/${encodeURIComponent(w.workspace_id)}`)}>
                      <b>{w.nom}</b> <span className="text-muted">· {w.domaine}</span>
                    </button>
                  </li>
                ))}
                {!(shell?.workspaces ?? []).length && <li className="text-muted">Aucun Workspace. Utilisez « Créer un nouveau Workspace ».</li>}
              </ul>
            </Section>
            <Section title="GROW — Stratégie et croissance" accent="orange" right={<Compass className="size-4" />}>
              <div className="mb-1"><EtatBadge etat={data.grow.etat} /></div>
              <p className="text-xs">{data.grow.detail}</p>
              <button type="button" className="mt-1 text-xs underline" onClick={() => nav("/grow")}>Strategy & Growth Center</button>
            </Section>
            <Section title="Couverture fonctionnelle V1.1" accent="ink">
              <p className="text-xs">
                <b>{data.fonctionnel.M}</b> migrées · <b>{data.fonctionnel.P}</b> partielles · <b>{data.fonctionnel.X}</b> manquantes, sur{" "}
                <b>{data.fonctionnel.total}</b> fonctionnalités de l'ancienne version.
              </p>
              <p className="text-xs">
                Couverture stricte <b>{data.fonctionnel.stricte} %</b> · pondérée <b>{data.fonctionnel.ponderee} %</b>
              </p>
              <Note>Comptée fonctionnalité par fonctionnalité, pas par page. Les capacités « à venir » ne sont pas développées ; elles sont affichées comme telles.</Note>
            </Section>
          </div>
        </>
      )}
    </div>
  );
}
