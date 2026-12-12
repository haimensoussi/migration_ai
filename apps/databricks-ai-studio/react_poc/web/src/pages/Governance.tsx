import { Check, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Breadcrumb } from "@/components/shell/Breadcrumb";
import { Badge, statusDot } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api, type Proposition } from "@/lib/api";
import { usePageContext, useStore } from "@/lib/store";
import { fmt } from "@/lib/utils";
import { GovernanceCompletion } from "@/pages/CompletionPanels";
import { ProposalFrise, RunFrise } from "@/pages/PartialPanels";

/** Validation humaine des propositions de la Workspace Factory (portal_ops.supervision / decide). */
export default function Governance() {
  usePageContext({ page: "Gouvernance" }, ["Quelles propositions attendent une validation ?"]);
  const { reloadShell } = useStore();
  const [rows, setRows] = useState<Proposition[] | null>(null);
  const [runs, setRuns] = useState<Record<string, unknown>[]>([]);
  const [motifs, setMotifs] = useState<Record<string, string>>({});
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api
      .proposals()
      .then((r) => {
        setRows(r.propositions);
        setRuns(r.executions);
      })
      .catch((e: Error) => setError(e.message));
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  const decide = (p: Proposition, ok: boolean) => {
    setError("");
    api
      .decide(p.proposition, ok, motifs[p.proposition] ?? "")
      .then((r) => {
        setMessage(`${p.workflow} · ${p.workspace} : ${r.statut}${r.detail ? ` — ${r.detail}` : ""}`);
        load();
        reloadShell();
      })
      .catch((e: Error) => setError(e.message));
  };

  return (
    <div>
      <Breadcrumb items={[{ label: "Factory Portal", to: "/" }, { label: "Gouvernance" }, { label: "Propositions" }]} />
      <h1 className="mb-3">Propositions et validations</h1>
      {message && <p className="mb-2 border-l-2 border-brand-green pl-2 text-xs">{message}</p>}
      {error && <p className="mb-2 border-l-2 border-brand-orange pl-2 text-xs">{error}</p>}
      {rows && rows.length === 0 && <p className="text-xs text-muted">Aucune proposition.</p>}
      <div className="space-y-2">
        {rows?.map((p) => (
          <Card key={p.proposition} accent={p.statut === "proposee" ? "purple" : "none"}>
            <CardContent className="flex flex-wrap items-center gap-2 pt-2.5">
              <div className="min-w-0 flex-1">
                <p className="font-semibold">
                  {p.workflow} · {p.workspace}
                </p>
                <p className="text-xxs text-muted">
                  {p.proposition} · proposé par {p.propose_par}
                  {p.motif ? ` · motif : ${p.motif}` : ""}
                </p>
                {p.blocages && <p className="mt-0.5 border-l-2 border-brand-orange pl-2 text-xxs">Blocages : {p.blocages}</p>}
                <ProposalFrise statut={p.statut} />
              </div>
              <Badge dot={statusDot(p.statut)}>{p.statut}</Badge>
              {p.peut_decider && (
                <>
                  <Input
                    className="w-48"
                    placeholder="Motif du refus"
                    value={motifs[p.proposition] ?? ""}
                    onChange={(e) => setMotifs({ ...motifs, [p.proposition]: e.target.value })}
                  />
                  <Button size="sm" disabled={Boolean(p.blocages)} onClick={() => decide(p, true)}>
                    <Check /> Valider
                  </Button>
                  <Button size="sm" variant="danger" onClick={() => decide(p, false)}>
                    <X /> Refuser
                  </Button>
                </>
              )}
            </CardContent>
          </Card>
        ))}
      </div>
      {runs.length > 0 && (
        <Card className="mt-4">
          <CardHeader>
            <CardTitle>Exécutions</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-1 text-xs">
              {runs.map((r, i) => (
                <li key={i}>
                  <b>{fmt(r["workspace"])}</b> · {fmt(r["statut"])}
                  {r["detail"] ? <span className="text-muted"> — {fmt(r["detail"])}</span> : null}
                  <RunFrise etapes={r["etapes"]} statut={String(r["statut"] ?? "")} />
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
      <div className="mt-4"><GovernanceCompletion /></div>
    </div>
  );
}
