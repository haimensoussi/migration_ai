/** LOT03-04 : missions du Workspace (catalogue WorkforceSpec) et livrables réellement produits. Générique pour tout
 *  Workspace : Employé → Mission → Précisions → Livrable attendu → Prérequis → Exécution → Résultat → Validation.
 *  Une mission définie n'est jamais présentée comme exécutée ; la réponse d'un AI Employee est un livrable L0 à valider. */
/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from "react";
import { DataTable, Note, Section, Status, useApi } from "@/components/common/kit";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/input";
import { api } from "@/lib/api";

type R = Record<string, any>;
const enc = encodeURIComponent;
const VALID: Record<string, string> = { a_valider: "à valider", valide: "validé", rejete: "rejeté" };

/** Téléchargement du contenu d'un livrable texte (Markdown) : seule capacité disponible pour un livrable L0. */
function download(l: R) {
  const text = String(l.resultat?.texte ?? JSON.stringify(l.resultat ?? {}, null, 2));
  const head = `# ${l.nom} · v${l.version}\n\nPreuve ${l.preuve} · ${VALID[l.validation] ?? l.validation} · produit le ${l.produit_le}\n\n`;
  const url = URL.createObjectURL(new Blob([head + text], { type: "text/markdown;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = `${String(l.nom || "livrable").replace(/[^\p{L}\p{N}_-]+/gu, "_")}_v${l.version}.md`;
  a.click();
  URL.revokeObjectURL(url);
}

/** Livrable du Workspace (contenu, versions, validation) : même composant dans WORK, Mission Center et le Chat. */
export function Deliverable({ wid, ref_, onChanged }: { wid: string; ref_: string; onChanged: () => void }) {
  const d = useApi(() => api.get<R>(`workspaces/${enc(wid)}/deliverables/${enc(ref_)}`), [ref_]);
  const [motif, setMotif] = useState("");
  const [msg, setMsg] = useState("");
  const decide = (verdict: string) => {
    if (!window.confirm(verdict === "valide" ? "Valider ce livrable ?" : "Rejeter ce livrable ?")) return;
    api.post<R>(`workspaces/${enc(wid)}/deliverables/${enc(ref_)}/decision`, { verdict, motif })
      .then((r) => { setMsg(`Livrable ${VALID[r.validation] ?? r.validation}.`); d.reload(); onChanged(); })
      .catch((e: Error) => setMsg(e.message));
  };
  const l = d.data?.livrable as R | undefined;
  return (
    <div className="mt-2 rounded-md border border-hair p-2">
      <Status loading={d.loading} error={d.error} />
      {l && (
        <>
          <p className="text-xs font-semibold">{l.nom} · v{l.version} · preuve {l.preuve}{l.preuve === "L0" ? " (réponse de l'AI Employee, non calculée)" : ""} · {VALID[l.validation] ?? l.validation}</p>
          <p className="text-xxs text-muted">Produit le {l.produit_le} · mission {l.mission} · sources : {(l.sources ?? []).map((s: string) => s.split(".").pop()).join(", ") || "—"}</p>
          <pre className="mt-1 max-h-96 overflow-auto whitespace-pre-wrap rounded bg-surface p-2 text-xs">{l.resultat?.texte ?? JSON.stringify(l.resultat, null, 2)}</pre>
          <Button size="sm" variant="outline" className="mt-1" onClick={() => download(l)}>Télécharger (Markdown)</Button>
          {(d.data?.versions ?? []).length > 1 && (
            <p className="text-xxs text-muted">Versions : {(d.data?.versions as R[]).map((v) => `v${v.version} (${VALID[v.validation] ?? v.validation})`).join(" · ")}</p>
          )}
          {l.validation === "a_valider" && (
            <div className="mt-1 flex flex-wrap items-center gap-2">
              <Input className="h-7 w-64" placeholder="Motif (obligatoire pour un rejet)" value={motif} onChange={(e) => setMotif(e.target.value)} />
              <Button size="sm" onClick={() => decide("valide")}>Valider le livrable</Button>
              <Button size="sm" variant="danger" disabled={!motif.trim()} onClick={() => decide("rejete")}>Rejeter</Button>
            </div>
          )}
          {msg && <Note>{msg}</Note>}
        </>
      )}
    </div>
  );
}

export function WorkspaceMissions({ wid }: { wid: string }) {
  const [n, setN] = useState(0);
  const q = useApi(() => api.get<R>(`workspaces/${enc(wid)}/missions`), [wid, n]);
  const [emp, setEmp] = useState("");
  const [mid, setMid] = useState("");
  const [demande, setDemande] = useState("");
  const [confirme, setConfirme] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [out, setOut] = useState<R | null>(null);
  const [open, setOpen] = useState("");
  const cat = q.data?.catalogue as R | null | undefined;
  const employes = (cat?.employes ?? []) as R[];
  const e = employes.find((x) => x.id === emp) ?? null;
  const m = ((e?.missions ?? []) as R[]).find((x) => x.id === mid) ?? null;
  const run = () => {
    if (!m) return;
    setBusy(true); setErr(""); setOut(null);
    api.post<R>(`workspaces/${enc(wid)}/missions/${enc(m.id)}/run`, { demande, confirme })
      .then((r) => { setOut(r); setOpen(r.livrable?.ref ?? ""); setN(n + 1); })
      .catch((x: Error) => setErr(x.message)).finally(() => setBusy(false));
  };
  return (
    <Section title="Mission Center du Workspace" accent="purple"
      right={cat ? <span className="text-xxs text-muted">{cat.compteurs.definies} missions définies · {cat.compteurs.executables} exécutables · {cat.compteurs.executees} exécutées</span> : null}>
      <div id="ws-missions" />
      <Status loading={q.loading} error={q.error} />
      {q.data && !cat && <Note>{q.data.message}</Note>}
      {cat && (
        <>
          {!cat.version_active && <Note tone="warn">Version de l'AI Workforce non activée : les missions sont visibles mais pas encore exécutables (BUILD · Mise en service).</Note>}
          <p className="text-xs font-semibold">1 · Choisir un AI Employee</p>
          <div className="mt-1 flex flex-wrap gap-1">
            {employes.map((x) => (
              <Button key={x.id} size="sm" variant={x.id === emp ? undefined : "outline"} onClick={() => { setEmp(x.id); setMid(""); setOut(null); setErr(""); }}>
                {x.nom} ({x.missions.length})
              </Button>
            ))}
          </div>
          {e && (
            <div className="mt-2">
              <p className="text-xxs text-muted">{e.template} · statut : {e.statut_agent} · capacités : {(e.capacites as string[]).join(", ") || "—"}</p>
              <p className="mt-1 text-xs font-semibold">2 · Choisir une mission</p>
              <DataTable rows={(e.missions as R[]).map((x) => ({
                  Mission: x.id, Étape: x.etape ?? x.type, Autonomie: x.autonomie, "Livrable attendu": x.livrable ? `${x.livrable.nom} (${x.livrable.format})` : "—",
                  Exécutable: x.executable ? "oui" : "non", "Exécutions": x.executions.length, _x: x }))}
                onRow={(r) => { setMid((r._x as R).id); setOut(null); setErr(""); }}
                columns={["Mission", "Étape", "Autonomie", "Livrable attendu", "Exécutable", "Exécutions"].map((k) => ({ key: k, label: k }))} />
            </div>
          )}
          {m && (
            <div className="mt-2 rounded-md border border-hair p-2">
              <p className="text-xs font-semibold">3 · Préciser et lancer : {m.id}</p>
              <p className="text-xxs text-muted">Livrable attendu : {m.livrable?.nom ?? "—"} · sources : {(m.sources as string[]).map((s) => s.split(".").pop()).join(", ") || "—"}</p>
              {(m.prerequis as string[]).length > 0 && <Note tone="warn">Prérequis non satisfaits : {(m.prerequis as string[]).join(" · ")}</Note>}
              <Textarea className="mt-1" rows={2} placeholder="Précisions facultatives (période, axe d'analyse…)" value={demande} onChange={(x) => setDemande(x.target.value)} />
              {m.confirmation_requise && (
                <label className="mt-1 flex items-center gap-1 text-xs"><input type="checkbox" checked={confirme} onChange={(x) => setConfirme(x.target.checked)} />
                  Je confirme l'exécution (autonomie {m.autonomie}, validation humaine requise)</label>
              )}
              <div className="mt-1 flex items-center gap-2">
                <Button size="sm" disabled={busy || !m.executable || (m.confirmation_requise && !confirme)} onClick={run}>
                  {busy ? "Exécution en cours… (une à trois minutes)" : "Lancer la mission"}
                </Button>
                <span className="text-xxs text-muted">Exécutée par l'AI Employee publié, avec vos droits ; aucune action réelle sans validation.</span>
              </div>
              {err && <Note tone="warn">{err}</Note>}
              {out && <Note tone="ok">Livrable enregistré : {out.livrable?.nom} v{out.livrable?.version} (L0, à valider){out.outil_en_attente ? ` · action en attente de validation : ${out.outil_en_attente}` : ""}.</Note>}
              {(m.executions as R[]).length > 0 && (
                <>
                  <p className="mt-2 text-xs font-semibold">Historique de la mission</p>
                  <DataTable rows={(m.executions as R[]).map((x) => ({ Version: `v${x.version}`, "Produit le": x.produit_le, Preuve: x.preuve, Validation: VALID[x.validation] ?? x.validation, _ref: x.ref }))}
                    onRow={(r) => setOpen(String(r._ref))} columns={["Version", "Produit le", "Preuve", "Validation"].map((k) => ({ key: k, label: k }))} />
                </>
              )}
              {open && <Deliverable wid={wid} ref_={open} onChanged={() => setN(n + 1)} />}
            </div>
          )}
        </>
      )}
    </Section>
  );
}
