import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Breadcrumb } from "@/components/shell/Breadcrumb";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api, type Enterprise } from "@/lib/api";
import { usePageContext } from "@/lib/store";
import { fmt } from "@/lib/utils";
import { EnterpriseSummary } from "@/pages/FactoryPortal";

/** Enterprise Cockpit : uniquement les indicateurs réels de cockpits.enterprise_cockpit (aucun KPI inventé). */
export default function EnterpriseCockpit() {
  usePageContext({ page: "Enterprise Cockpit" }, ["Quels Workspaces sont les plus à risque ?", "Résumer l'état de l'entreprise"]);
  const [ent, setEnt] = useState<Enterprise | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api.enterprise().then(setEnt).catch((e: Error) => setError(e.message));
  }, []);
  const cols = ent && ent.workspaces.length ? Object.keys(ent.workspaces[0]) : [];
  return (
    <div>
      <Breadcrumb items={[{ label: "Factory Portal", to: "/" }, { label: "Enterprise Cockpit" }]} />
      <h1 className="mb-3">Enterprise Cockpit</h1>
      {error && <p className="border-l-2 border-brand-orange pl-2 text-xs">{error}</p>}
      {!ent && !error && <p className="text-xs text-muted">Chargement…</p>}
      {ent && (
        <>
          <EnterpriseSummary ent={ent} />
          <Card className="mt-4">
            <CardHeader>
              <CardTitle>Workspaces</CardTitle>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              {ent.workspaces.length === 0 ? (
                <p className="text-xs text-muted">Aucun Workspace.</p>
              ) : (
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-hair text-left">
                      {cols.map((c) => (
                        <th key={c} className="py-1 pr-3 font-semibold">
                          {c}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {ent.workspaces.map((r, i) => (
                      <tr key={i} className="border-b border-hair last:border-0">
                        {cols.map((c) => (
                          <td key={c} className="py-1 pr-3">
                            {fmt(r[c])}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>
          {ent.monitoring.length > 0 && (
            <Card className="mt-4">
              <CardHeader>
                <CardTitle>Monitoring des workflows</CardTitle>
              </CardHeader>
              <CardContent>
                <ul className="space-y-1 text-xs">
                  {ent.monitoring.map((m, i) => (
                    <li key={i}>
                      {Object.entries(m)
                        .map(([k, v]) => `${k} : ${fmt(v)}`)
                        .join(" · ")}
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          )}
          <p className="mt-3 text-xxs text-muted">{ent.growth_strategy}</p>
          <p className="mt-1 text-xxs">
            <Link to="/governance" className="underline">
              Propositions en attente de validation
            </Link>
          </p>
        </>
      )}
    </div>
  );
}
