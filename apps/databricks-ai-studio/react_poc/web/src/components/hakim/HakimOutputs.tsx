/** Sorties HAKIM : fichiers Excel (export_excel) et resultats de l'Agent Mesh (demander_a_equipe).
 *  Equivalent de report_view.render_excel et de chat_panel._show_event / _show_delegation (views/hakim). */
import { Download } from "lucide-react";
import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { HakimVisual } from "@/components/hakim/HakimVisual";
import { Badge, statusDot } from "@/components/ui/badge";
import { api, type DocumentPreview, type HakimDocument, type HakimExcel, type HakimKpi, type HakimMesh, type HakimMeshStep } from "@/lib/api";

const FORMAT_LABELS: Record<string, string> = { docx: "Word", pptx: "PowerPoint", pdf: "PDF", xlsx: "Excel", csv: "CSV",
  json: "JSON", md: "Markdown", html: "HTML", svg: "SVG" };

/** Livrable multi-formats : téléchargement dans chaque format (sans nouveau calcul), aperçu, version du registre. */
export function DocumentBlock({ d, caption }: { d: HakimDocument; caption?: string }) {
  const [preview, setPreview] = useState<DocumentPreview | null>(null);
  const [open, setOpen] = useState(false);
  const [err, setErr] = useState("");
  const toggle = () => {
    setOpen(!open);
    if (!preview && !open)
      api.get<DocumentPreview>(`hakim/documents/${encodeURIComponent(d.id)}`).then(setPreview, (e: unknown) => setErr(e instanceof Error ? e.message : String(e)));
  };
  const order = [...d.formats, ...d.disponibles.filter((f) => !d.formats.includes(f))];
  return (
    <div className="mt-1.5 rounded-md border border-hair p-2" style={{ borderLeft: "3px solid #76B900" }}>
      {caption && <p className="text-xxs text-muted">Produit par {caption}</p>}
      <p className="text-xs font-semibold">{d.titre}</p>
      <p className="text-xxs text-muted">
        {d.modele} · {d.producteur}
        {d.ref ? ` · enregistré dans Business Deliverables (version ${d.version ?? 1}, à valider)` : ""}
      </p>
      {d.erreur && <p className="mt-1 border-l-2 border-brand-orange pl-2 text-xxs">{d.erreur}</p>}
      <div className="mt-1 flex flex-wrap gap-1">
        {order.map((f) => (
          <a key={f} href={api.hakimDocumentUrl(d.id, f)} download
             className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xxs ${d.formats.includes(f) ? "border-brand-green font-semibold" : "border-hair"}`}>
            <Download className="h-3 w-3" /> {FORMAT_LABELS[f] ?? f}
          </a>
        ))}
        <button type="button" onClick={toggle} className="rounded-md border border-hair px-2 py-0.5 text-xxs">
          {open ? "Masquer l'aperçu" : "Aperçu"}
        </button>
      </div>
      {open && err && <p className="mt-1 text-xxs text-brand-orange">{err}</p>}
      {open && preview && (
        <div className="mt-2 space-y-2">
          {preview.svg && <img alt={`Schémas de ${preview.titre}`} className="max-w-full rounded border border-hair"
                               src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(preview.svg)}`} />}
          <iframe title={`Aperçu de ${preview.titre}`} sandbox="allow-scripts" srcDoc={preview.html}
                  className="h-[420px] w-full rounded border border-hair bg-white" />
        </div>
      )}
    </div>
  );
}

const STATUS: Record<string, string> = { succes: "réussi", erreur: "en erreur", refuse: "refusé", validation_requise: "validation requise" };

function Md({ text }: { text: string }) {
  return <div className="dn-md"><ReactMarkdown remarkPlugins={[remarkGfm]}>{text}</ReactMarkdown></div>;
}

/** Lien de telechargement : le fichier reste dans l'etat serveur de la conversation (meme session). */
export function ExcelFile({ x, caption = "" }: { x: HakimExcel; caption?: string }) {
  return (
    <div className="mt-1.5 flex flex-wrap items-center gap-2 rounded-md border border-hair px-2 py-1.5">
      <p className="text-xs font-medium">{caption ? `${caption} · ` : ""}Fichier Excel : {x.titre || x.nom_fichier}</p>
      <a href={api.hakimFileUrl(x.id)} download={x.nom_fichier} className="inline-flex items-center gap-1 rounded-md border border-hair px-2 py-0.5 text-xs hover:border-brand-green">
        <Download className="size-3" /> Télécharger {x.nom_fichier}
      </a>
    </div>
  );
}

function Kpis({ k, caption }: { k: HakimKpi; caption: string }) {
  return (
    <div className="mt-1.5">
      <p className="text-xs font-semibold">{caption ? `${caption} · ` : ""}{k.titre}</p>
      <div className="mt-1 grid grid-cols-2 gap-1.5 md:grid-cols-4">
        {k.indicateurs.map((it) => (
          <div key={it.libelle} className="rounded-md border border-hair px-2 py-1">
            <p className="text-xxs text-muted">{it.libelle}</p>
            <p className="text-sm font-semibold">{it.valeur === null || it.valeur === undefined ? "" : String(it.valeur)}</p>
            {it.ecart && <p className="text-xxs">{it.ecart}{k.reference ? ` vs ${k.reference}` : ""}</p>}
          </div>
        ))}
      </div>
      {k.requete && (
        <details className="mt-1 text-xxs">
          <summary className="cursor-pointer text-muted">Requête et calcul des indicateurs</summary>
          <pre className="mt-1 overflow-x-auto whitespace-pre-wrap rounded-md border border-hair p-1.5">{k.requete}</pre>
        </details>
      )}
    </div>
  );
}

const LINK = "inline-flex items-center gap-1 rounded-md border border-hair px-2 py-0.5 text-xs hover:border-brand-green";

/** Rapport (generer_rapport de HAKIM ou d'un agent) : equivalent de report_view.render_report.
 *  Telechargement HTML et Markdown (servis par l'API, meme nom de fichier que Streamlit), apercu depliable. */
export function ReportBlock({ id, title, caption = "" }: { id: string; title: string; caption?: string }) {
  const [md, setMd] = useState<string | null>(null);
  const [err, setErr] = useState("");
  const toggle = () =>
    md === null ? api.hakimReport(id).then((r) => setMd(r.markdown)).catch((e: Error) => setErr(e.message)) : setMd(null);
  return (
    <div className="mt-1.5 rounded-md border border-hair px-2 py-1.5">
      <p className="text-xs font-medium">{caption ? `${caption} · ` : ""}Rapport : {title || id}</p>
      <div className="mt-1 flex flex-wrap gap-1.5">
        <a href={api.hakimReportUrl(id, "html")} className={LINK}><Download className="size-3" /> Télécharger en HTML</a>
        <a href={api.hakimReportUrl(id, "md")} className={LINK}><Download className="size-3" /> Télécharger en Markdown</a>
        <button type="button" className={LINK} onClick={() => void toggle()}>{md === null ? "Aperçu du rapport" : "Masquer l'aperçu"}</button>
      </div>
      {err && <p className="mt-1 text-xxs">{err}</p>}
      {md !== null && <div className="mt-1.5 max-h-80 overflow-y-auto rounded-md border border-hair p-2"><Md text={md} /></div>}
    </div>
  );
}

/** Sorties d'une etape (visuels, Excel, indicateurs, rapports), avec l'auteur en legende comme dans Streamlit. */
function StepOutputs({ st, who }: { st: HakimMeshStep; who: string }) {
  return (
    <>
      {st.visuels.map((id) => (
        <div key={id}>
          {who && <p className="mt-1.5 text-xxs text-muted">Produit par {who}</p>}
          <HakimVisual id={id} />
        </div>
      ))}
      {st.excels.map((x) => <ExcelFile key={x.id} x={x} caption={who} />)}
      {st.kpis.map((k, i) => <Kpis key={`k${i}`} k={k} caption={who} />)}
      {st.rapports.map((r) => <ReportBlock key={r.id} id={r.id} title={r.titre} caption={who} />)}
      {(st.documents ?? []).map((d) => <DocumentBlock key={d.id} d={d} caption={who} />)}
    </>
  );
}

function Step({ st }: { st: HakimMeshStep }) {
  const label = STATUS[st.statut] ?? st.statut;
  if (st.outil === "ask_agent") {
    const who = st.agent || "?";
    return (
      <div className="rounded-md border border-hair px-2 py-1.5" style={{ borderLeft: "3px solid #764BA2" }}>
        <p className="text-xxs text-muted">Délégation à {who} · {st.validation_requise ? STATUS.validation_requise : label}</p>
        {st.question && <p className="text-xs italic">{st.question}</p>}
        {st.statut === "succes" ? (
          <>
            <p className="mt-1 text-xxs text-muted">Réponse de {who.split(",")[0]} (agent IA)</p>
            <Md text={st.reponse || "(vide)"} />
            {st.outils && st.outils.length > 0 && (
              <p className="mt-1 text-xxs text-muted">Outils appelés : {st.outils.map((o) => `${o.outil} (${STATUS[o.statut] ?? o.statut})`).join(", ")}</p>
            )}
          </>
        ) : (
          st.erreur && <p className="mt-1 border-l-2 border-brand-orange pl-2 text-xs">{st.erreur}</p>
        )}
        <StepOutputs st={st} who={who} />
      </div>
    );
  }
  const shown = st.visuels.length + st.excels.length + st.kpis.length + st.rapports.length + (st.documents?.length ?? 0) > 0;
  if (shown) return <StepOutputs st={st} who="" />;
  return (
    <Badge dot={statusDot(st.statut)} title={st.erreur ?? ""}>
      {st.outil} · {label}{st.duree_ms ? ` (${st.duree_ms} ms)` : ""}
    </Badge>
  );
}

/** Sorties des outils d'un agent (Chat, test d'un AI Employee) : memes blocs que HAKIM (graphiques, tableaux,
 *  SmartArt et organigrammes, cartes, KPI, Excel, rapports, delegations). */
export function ToolOutputs({ etapes }: { etapes: HakimMeshStep[] }) {
  if (!etapes.length) return null;
  return <div className="mt-1 space-y-1.5">{etapes.map((st, i) => <Step key={i} st={st} />)}</div>;
}

/** Agent Mesh : acheminement de la question, puis ce que l'equipe a produit (views/hakim, champ mesh). */
export function MeshResult({ m }: { m: HakimMesh }) {
  return (
    <div className="mt-2 space-y-1.5 rounded-md border border-hair p-2">
      <p className="text-xxs text-muted">Acheminement : {m.acheminement}</p>
      {m.etapes.length === 0 && <p className="text-xxs text-muted">L'équipe n'a appelé aucun outil.</p>}
      {m.etapes.map((st, i) => <Step key={i} st={st} />)}
    </div>
  );
}
