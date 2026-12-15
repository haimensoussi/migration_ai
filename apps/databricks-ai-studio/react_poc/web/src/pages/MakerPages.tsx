/** Maker Studio migre : Agent Builder, Mes agents, Chat & Test, Tool Builder, Flux Builder, Validation des publications.
 *  Chaque action appelle /api/maker/* qui reprend les services du Core (aucune regle reecrite ici). */
import { Check, Plus, RotateCcw, Send, Sparkles, X } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { autoColumns, DataTable, Json, Note, PageHeader, Section, StatutBadge, Status, useAction, useApi } from "@/components/common/kit";
import { ToolOutputs } from "@/components/hakim/HakimOutputs";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/input";
import { api, type HakimMeshStep } from "@/lib/api";
import { usePageContext } from "@/lib/store";
import { AgentCompletion, FluxCompletion, MentionPanel, ToolRestorePanel } from "@/pages/CompletionPanels";
import { FluxHistoryPanel, MyTeamsPanel } from "@/pages/PartialPanels";

type Row = Record<string, unknown>;
const HOME = { label: "Accueil", to: "/" };
const MAKER = { label: "Maker Studio", to: "/transform/maker" };
const str = (v: unknown) => (v === null || v === undefined ? "" : String(v));
const list = (v: string) => v.split(",").map((x) => x.trim()).filter(Boolean);

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block text-xs">
      <span className="mb-0.5 block text-muted">{label}</span>
      {children}
    </label>
  );
}

function Tabs({ tabs, value, onChange }: { tabs: string[]; value: string; onChange: (t: string) => void }) {
  return (
    <div className="mb-3 flex gap-1 border-b border-hair">
      {tabs.map((t) => (
        <button key={t} type="button" onClick={() => onChange(t)} className={`-mb-px border-b-2 px-3 py-1.5 text-xs ${value === t ? "border-brand-green font-medium" : "border-transparent text-muted"}`}>
          {t}
        </button>
      ))}
    </div>
  );
}

// --- Agent Builder / Mes agents ---------------------------------------------------------------------------------
type Outil = { id: string; nom: string; categorie: string };
type AgentsList = { agents: Row[]; modele_defaut: string; outils: Outil[] };

export function AgentBuilder() {
  usePageContext({ page: "AI Employee Builder" }, ["Aide-moi à créer un AI Employee", "Lesquels de mes AI Employees sont en brouillon ?"]);
  const nav = useNavigate();
  const { data, error, loading } = useApi(() => api.get<AgentsList>("maker/agents"));
  return (
    <div>
      <PageHeader crumbs={[HOME, { label: "TRANSFORM" }, MAKER, { label: "AI Employee Builder" }]} title="AI Employee Builder" subtitle="Mes AI Employees et AI Employees publiés. Création en brouillon ; publication uniquement par demande de validation." actions={<Button onClick={() => nav("/transform/maker/agents/new")}><Plus /> Nouvel AI Employee</Button>} />
      <Status loading={loading} error={error} />
      {data && (
        <Section title={`Agents (${data.agents.length})`} accent="green">
          <DataTable rows={data.agents} empty="Aucun agent. Créez-en un ou demandez à HAKIM." onRow={(r) => nav(`/transform/maker/agents/${str(r.agent_id)}`)} columns={[{ key: "name", label: "Agent" }, { key: "category", label: "Catégorie" }, { key: "status", label: "Statut", render: (r) => <StatutBadge statut={r.status} /> }, { key: "current_version", label: "Version" }, { key: "owner", label: "Propriétaire" }, { key: "updated_at", label: "Mis à jour" }]} />
        </Section>
      )}
    </div>
  );
}

type Form = { name: string; description: string; category: string; handle: string; model_endpoint: string; instructions: string; tool_ids: string[]; knowledge_tables: string; temperature: number; max_iterations: number };
const EMPTY: Form = { name: "", description: "", category: "Général", handle: "", model_endpoint: "", instructions: "", tool_ids: [], knowledge_tables: "", temperature: 0.1, max_iterations: 8 };

function toForm(a: Row, c: Row): Form {
  return { name: str(a.name), description: str(a.description), category: str(a.category) || "Général", handle: str(a.handle), model_endpoint: str(c.model_endpoint), instructions: str(c.instructions), tool_ids: (c.tool_ids as string[]) ?? [], knowledge_tables: ((c.knowledge_tables as string[]) ?? []).join(", "), temperature: Number(c.temperature ?? 0.1), max_iterations: Number(c.max_iterations ?? 8) };
}

export function AgentEditor() {
  const { id = "new" } = useParams();
  const isNew = id === "new";
  const nav = useNavigate();
  usePageContext({ page: "AI Employee Builder", ressource: isNew ? undefined : id }, ["Améliore les instructions de cet AI Employee", "Quels outils lui ajouter ?"]);
  const catalog = useApi(() => api.get<AgentsList>("maker/agents"));
  const detail = useApi(() => (isNew ? Promise.resolve(null) : api.get<{ agent: Row; config: Row; modifiable: boolean }>(`maker/agents/${encodeURIComponent(id)}`)), [id]);
  const [form, setForm] = useState<Form>(EMPTY);
  const [tab, setTab] = useState("Configuration");
  const [besoin, setBesoin] = useState("");
  const [design, setDesign] = useState<{ avertissements: string[]; hypotheses: string[]; questions_test: string[] } | null>(null);
  const act = useAction();
  useEffect(() => {
    if (detail.data) setForm(toForm(detail.data.agent, detail.data.config));
  }, [detail.data]);
  const editable = isNew || !!detail.data?.modifiable;
  const set = (k: keyof Form, v: unknown) => setForm({ ...form, [k]: v });
  const payload = () => ({ ...form, knowledge_tables: list(form.knowledge_tables), model_endpoint: form.model_endpoint || catalog.data?.modele_defaut || "" });

  const propose = () =>
    act.run(
      () => api.post<{ brouillon: Row; avertissements: string[]; hypotheses: string[]; questions_test: string[] }>("maker/agents/design", { description: besoin }),
      (r) => {
        const b = r.brouillon ?? {};
        setForm({ ...form, ...toForm(b, b) });
        setDesign(r);
        return "Proposition du copilote chargée dans le formulaire : relisez-la avant d'enregistrer (rien n'est enregistré).";
      },
    );
  const save = () =>
    act.run(
      () => api.post<{ agent_id: string; version: number }>(`maker/agents${isNew ? "" : `?agent_id=${encodeURIComponent(id)}`}`, payload()),
      (r) => {
        if (isNew) nav(`/transform/maker/agents/${r.agent_id}`, { replace: true });
        else detail.reload();
        return `Brouillon enregistré (version ${r.version}).`;
      },
    );
  const op = (o: string, label: string, confirmText?: string) =>
    act.run(
      () => api.post<{ demande?: string; avertissements?: string[] }>(`maker/agents/${encodeURIComponent(id)}/actions/${o}`),
      (r) => {
        detail.reload();
        return `${label}${r.demande ? ` : demande ${r.demande}` : ""}${r.avertissements?.length ? ` — ${r.avertissements.join(" ; ")}` : ""}`;
      },
      confirmText,
    );

  const a = detail.data?.agent;
  return (
    <div>
      <PageHeader crumbs={[HOME, { label: "TRANSFORM" }, MAKER, { label: "AI Employee Builder", to: "/transform/maker/agents" }, { label: isNew ? "Nouvel AI Employee" : form.name || id }]} title={isNew ? "Nouvel AI Employee" : form.name || "AI Employee"} subtitle={a ? `Statut : ${str(a.status)} · version ${str(a.current_version)} · ${str(a.owner)}` : "Brouillon : la publication passe par une demande de validation au responsable du domaine."} />
      <Status loading={detail.loading || catalog.loading} error={detail.error || catalog.error} />
      {act.feedback}
      {!isNew && <Tabs tabs={["Configuration", "Test"]} value={tab} onChange={setTab} />}
      {tab === "Test" && !isNew ? (
        <AgentChat agentId={id} name={form.name} />
      ) : (
        <>
          {isNew && (
            <Section title="Copilote de création" accent="purple">
              <Textarea value={besoin} onChange={(e) => setBesoin(e.target.value)} placeholder="Décrivez le besoin : rôle, données, utilisateurs, actions attendues…" />
              <Button className="mt-2" variant="secondary" disabled={act.busy || besoin.trim().length < 10} onClick={propose}><Sparkles /> Proposer un brouillon</Button>
              {design && (
                <div className="mt-2 text-xs">
                  {design.avertissements.map((w) => <Note key={w} tone="warn">{w}</Note>)}
                  {design.hypotheses.map((h) => <Note key={h}>Hypothèse : {h}</Note>)}
                  {design.questions_test.length > 0 && <p className="text-muted">Questions de test : {design.questions_test.join(" · ")}</p>}
                </div>
              )}
            </Section>
          )}
          <Section title="Configuration" accent="green">
            {!editable && <Note>Lecture seule : seul le propriétaire peut modifier cet agent.</Note>}
            <fieldset disabled={!editable} className="grid gap-2 md:grid-cols-2">
              <Field label="Nom"><Input value={form.name} onChange={(e) => set("name", e.target.value)} /></Field>
              <Field label="Catégorie"><Input value={form.category} onChange={(e) => set("category", e.target.value)} /></Field>
              <Field label="Nom d'appel (@handle, facultatif)"><Input value={form.handle} onChange={(e) => set("handle", e.target.value)} /></Field>
              <Field label={`Modèle (défaut : ${catalog.data?.modele_defaut ?? ""})`}><Input value={form.model_endpoint} onChange={(e) => set("model_endpoint", e.target.value)} /></Field>
              <div className="md:col-span-2"><Field label="Description"><Input value={form.description} onChange={(e) => set("description", e.target.value)} /></Field></div>
              <div className="md:col-span-2"><Field label="Rôle et comportement (prompt système, 20 caractères minimum)"><Textarea className="min-h-[140px]" value={form.instructions} onChange={(e) => set("instructions", e.target.value)} /></Field></div>
              <div className="md:col-span-2"><Field label="Tables de connaissance (séparées par des virgules)"><Input value={form.knowledge_tables} onChange={(e) => set("knowledge_tables", e.target.value)} /></Field></div>
              <Field label="Température"><Input type="number" step="0.1" min="0" max="1" value={form.temperature} onChange={(e) => set("temperature", Number(e.target.value))} /></Field>
              <Field label="Itérations maximum"><Input type="number" min="1" max="20" value={form.max_iterations} onChange={(e) => set("max_iterations", Number(e.target.value))} /></Field>
              <div className="md:col-span-2">
                <span className="mb-1 block text-xs text-muted">Outils ({form.tool_ids.length} sélectionné(s))</span>
                <div className="grid max-h-56 gap-1 overflow-auto rounded-md border border-hair p-2 text-xs md:grid-cols-2">
                  {(catalog.data?.outils ?? []).map((t) => (
                    <label key={t.id} className="flex items-center gap-1.5">
                      <input type="checkbox" checked={form.tool_ids.includes(t.id)} onChange={(e) => set("tool_ids", e.target.checked ? [...form.tool_ids, t.id] : form.tool_ids.filter((x) => x !== t.id))} />
                      <span>{t.nom}</span>
                      <span className="text-muted">{t.categorie}</span>
                    </label>
                  ))}
                </div>
              </div>
            </fieldset>
            {editable && (
              <div className="mt-3 flex flex-wrap gap-2">
                <Button disabled={act.busy || !form.name.trim() || form.instructions.trim().length < 20} onClick={save}><Check /> Enregistrer le brouillon</Button>
                {!isNew && <Button variant="secondary" disabled={act.busy} onClick={() => op("submit", "Soumis à validation", "Soumettre cette version au responsable du domaine ?")}><Send /> Soumettre à validation</Button>}
                {!isNew && a?.status === "en_validation" && <Button variant="outline" disabled={act.busy} onClick={() => op("cancel", "Demande annulée")}>Annuler la demande</Button>}
                {!isNew && <Button variant="danger" disabled={act.busy} onClick={() => op("archive", "Agent archivé", "Archiver cet agent ? Il ne sera plus proposé.")}>Archiver</Button>}
              </div>
            )}
          </Section>
        </>
      )}
      {!isNew && <AgentCompletion agentId={id} />}
      {!isNew && <MentionPanel />}
    </div>
  );
}

// --- Chat & Test --------------------------------------------------------------------------------------------------
type ChatReply = { conversation: string; reponse: string; outils: { outil: string; statut: string; erreur?: string }[]; sorties?: HakimMeshStep[]; avertissements: string[]; en_attente: { outil: string; arguments: unknown } | null };
type Bubble = { role: "user" | "assistant" | "event" | "outputs"; text: string; sorties?: HakimMeshStep[] };

export function AgentChat({ agentId, name }: { agentId: string; name: string }) {
  const [msgs, setMsgs] = useState<Bubble[]>([]);
  const [input, setInput] = useState("");
  const [pending, setPending] = useState<ChatReply["en_attente"]>(null);
  const [fresh, setFresh] = useState(true);
  const act = useAction();
  const apply = (r: ChatReply) => {
    const add: Bubble[] = r.outils.map((o) => ({ role: "event", text: `Outil ${o.outil} : ${o.statut}${o.erreur ? ` (${o.erreur})` : ""}` }));
    if (r.sorties?.length) add.push({ role: "outputs", text: "", sorties: r.sorties });   // graphiques, Excel, rapports…
    if (r.reponse) add.push({ role: "assistant", text: r.reponse });
    setMsgs((m) => [...m, ...add]);
    setPending(r.en_attente);
    setFresh(false);
    return r.avertissements.length ? r.avertissements.join(" ; ") : "";
  };
  const send = () => {
    const text = input.trim();
    if (!text) return;
    setMsgs((m) => [...m, { role: "user", text }]);
    setInput("");
    act.run(() => api.post<ChatReply>(`maker/agents/${encodeURIComponent(agentId)}/chat`, { message: text, nouvelle: fresh }), apply);
  };
  const decide = (approuver: boolean) => act.run(() => api.post<ChatReply>(`maker/agents/${encodeURIComponent(agentId)}/chat/decision`, { approuver }), apply);
  return (
    <Section title={`Tester ${name || "l'agent"}`} accent="purple" right={<Button size="sm" variant="ghost" onClick={() => { setMsgs([]); setPending(null); setFresh(true); }}><RotateCcw /> Nouvelle conversation</Button>}>
      <Note>Même runtime que la page Chat, avec vos droits. Les conversations et appels d'outils sont journalisés. Pour solliciter plusieurs agents avec @, utilisez la page <Link className="underline" to={`/chat?agent=${encodeURIComponent(agentId)}`}>Chat</Link> ou HAKIM.</Note>
      <div className="mb-2 max-h-[420px] space-y-2 overflow-auto">
        {msgs.length === 0 && <p className="text-xs text-muted">Posez une question à l'agent.</p>}
        {msgs.map((m, i) => m.role === "outputs" ? (
          <div key={i} className="max-w-[95%] rounded-md border border-hair p-2 text-xs"><ToolOutputs etapes={m.sorties ?? []} /></div>
        ) : (
          <div key={i} className={m.role === "user" ? "ml-auto max-w-[80%] rounded-md border border-brand-green p-2 text-xs" : m.role === "event" ? "text-[11px] text-muted" : "max-w-[85%] whitespace-pre-wrap rounded-md border border-hair p-2 text-xs"}>
            {m.text}
          </div>
        ))}
      </div>
      {act.feedback}
      {pending ? (
        <div className="rounded-md border border-brand-orange p-2 text-xs">
          <p className="mb-1 font-medium">Validation requise : l'agent veut exécuter « {pending.outil} ».</p>
          <Json value={pending.arguments} />
          <div className="mt-2 flex gap-2">
            <Button size="sm" disabled={act.busy} onClick={() => decide(true)}><Check /> Approuver</Button>
            <Button size="sm" variant="danger" disabled={act.busy} onClick={() => decide(false)}><X /> Refuser</Button>
          </div>
        </div>
      ) : (
        <div className="flex gap-2">
          <Input value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={(e) => e.key === "Enter" && !act.busy && send()} placeholder="Votre message…" />
          <Button disabled={act.busy || !input.trim()} onClick={send}><Send /> Envoyer</Button>
        </div>
      )}
    </Section>
  );
}

// --- Validation des publications ----------------------------------------------------------------------------------
export function PublicationValidation() {
  usePageContext({ page: "Validation des publications" }, ["Quelles publications attendent ma validation ?"]);
  const { data, error, loading, reload } = useApi(() => api.get<{ a_valider: Row[]; domaines: string[]; historique: Row[] }>("maker/validation"));
  const [notes, setNotes] = useState<Record<string, string>>({});
  const act = useAction();
  const decide = (id: string, approuver: boolean) =>
    act.run(() => api.post<{ statut: string }>(`maker/validation/${encodeURIComponent(id)}`, { approuver, note: notes[id] ?? "" }), (r) => { reload(); return `Demande ${id} : ${r.statut}`; }, approuver ? "Publier cet agent ?" : "Refuser cette publication ?");
  return (
    <div>
      <PageHeader crumbs={[HOME, { label: "Gouvernance" }, { label: "Validation des publications" }]} title="Validation des publications" subtitle="Un agent n'est publié qu'après la décision du responsable de son domaine (traçée)." />
      <Status loading={loading} error={error} />
      {act.feedback}
      {data && (
        <>
          <Note>{data.domaines.length ? `Vous validez les domaines : ${data.domaines.join(", ")}.` : "Vous n'êtes responsable d'aucun domaine : lecture seule."}</Note>
          <Section title={`À valider (${data.a_valider.length})`} accent="purple">
            <DataTable rows={data.a_valider} empty="Aucune demande en attente." columns={[{ key: "agent_name", label: "Agent", render: (r) => str(r.agent_name ?? r.name ?? r.agent_id) }, { key: "version", label: "Version" }, { key: "domaine", label: "Domaine" }, { key: "requested_by", label: "Demandeur" }, { key: "requested_at", label: "Date" }, { key: "_", label: "", render: (r) => { const rid = str(r.request_id); return (
              <div className="flex items-center gap-1">
                <Input className="h-7 w-40" placeholder="Note (motif)" value={notes[rid] ?? ""} onChange={(e) => setNotes({ ...notes, [rid]: e.target.value })} />
                <Button size="sm" disabled={act.busy} onClick={() => decide(rid, true)}><Check /> Publier</Button>
                <Button size="sm" variant="danger" disabled={act.busy} onClick={() => decide(rid, false)}><X /> Refuser</Button>
              </div>); } }]} />
          </Section>
          <Section title="Historique" accent="ink"><DataTable rows={data.historique} columns={autoColumns(data.historique, 8)} /></Section>
        </>
      )}
      {/* Recette UX (SC05/SC16) : la publication des AI Teams (AI Workforce) se décide ici aussi ; bouton Publier réservé à l'administrateur, test réussi exigé par l'API. */}
      <Note>Publication des AI Teams : sélectionnez une équipe. Seul un administrateur des équipes peut publier ; sinon, la ligne indique qui doit intervenir.</Note>
      <MyTeamsPanel />
    </div>
  );
}

// --- Tool Builder ---------------------------------------------------------------------------------------------------
type ToolTest = { empreinte: string; erreurs: string[]; avertissements: string[]; resultat: unknown };

export function ToolBuilder() {
  usePageContext({ page: "Tool Builder" }, ["Crée un outil SQL qui renvoie les ventes par région"]);
  const tools = useApi(() => api.get<{ outils: Row[] }>("maker/tools"));
  const [selected, setSelected] = useState("");
  const [draft, setDraft] = useState("{}");
  const [args, setArgs] = useState("{}");
  const [besoin, setBesoin] = useState("");
  const [note, setNote] = useState("");
  const [test, setTest] = useState<ToolTest | null>(null);
  const act = useAction();
  const parse = (s: string, label: string) => {
    try { return JSON.parse(s || "{}"); } catch { throw new Error(`${label} : JSON invalide.`); }
  };
  const load = (id: string) => {
    setSelected(id);
    setTest(null);
    act.run(() => api.get<{ brouillon: Row | null; modifiable: boolean }>(`maker/tools/${encodeURIComponent(id)}`), (r) => {
      setDraft(JSON.stringify(r.brouillon ?? {}, null, 2));
      return r.brouillon ? (r.modifiable ? "Outil chargé : modifiez puis testez." : "Outil chargé en lecture (non propriétaire) : une copie peut être testée.") : "Outil natif : non modifiable dans le Tool Builder.";
    });
  };
  const propose = () => act.run(() => api.post<{ brouillon: Row | null; erreurs: string[]; avertissements: string[]; non_supporte: string }>("maker/tools/design", { description: besoin }), (r) => {
    if (r.brouillon) setDraft(JSON.stringify(r.brouillon, null, 2));
    setTest(null);
    return r.non_supporte ? `Non supporté : ${r.non_supporte}` : ["Brouillon proposé : vérifiez-le puis testez.", ...r.erreurs, ...r.avertissements].join(" ");
  });
  const runTest = () => act.run(() => api.post<ToolTest>("maker/tools/test", { brouillon: parse(draft, "Brouillon"), arguments_test: parse(args, "Arguments") }), (r) => { setTest(r); return r.erreurs.length ? "Vérification en échec." : "Test exécuté."; });
  const save = (statut: string) => act.run(() => api.post<{ outil: string; version: number; statut: string }>("maker/tools", { brouillon: parse(draft, "Brouillon"), arguments_test: parse(args, "Arguments"), statut, note }), (r) => { tools.reload(); return `Outil ${r.outil} enregistré (version ${r.version}, ${r.statut}).`; }, statut === "publie" ? "Publier l'outil ? Il sera disponible dans l'Agent Builder." : undefined);
  const status = (id: string, statut: string) => act.run(() => api.post(`maker/tools/${encodeURIComponent(id)}/status`, { statut }), () => { tools.reload(); return `Statut de ${id} : ${statut}`; }, `Passer ${id} au statut « ${statut} » ?`);
  return (
    <div>
      <PageHeader crumbs={[HOME, { label: "TRANSFORM" }, MAKER, { label: "Tool Builder" }]} title="Tool Builder" subtitle="Concevoir, vérifier (accès, compilation), tester puis enregistrer un outil. Enregistrement uniquement après un test réussi." />
      <Status loading={tools.loading} error={tools.error} />
      {act.feedback}
      <div className="grid gap-3 xl:grid-cols-2">
        <Section title="Copilote d'outils" accent="purple">
          <Textarea value={besoin} onChange={(e) => setBesoin(e.target.value)} placeholder="Décrivez l'outil : données, paramètres, résultat attendu…" />
          <Button className="mt-2" variant="secondary" disabled={act.busy || besoin.trim().length < 10} onClick={propose}><Sparkles /> Proposer</Button>
        </Section>
        <Section title={selected ? `Brouillon (${selected})` : "Brouillon"} accent="green">
          <Field label="Définition (JSON : nom, description, paramètres, requête…)"><Textarea className="min-h-[180px] font-mono text-[11px]" value={draft} onChange={(e) => { setDraft(e.target.value); setTest(null); }} /></Field>
          <Field label="Arguments de test (JSON)"><Textarea className="font-mono text-[11px]" value={args} onChange={(e) => { setArgs(e.target.value); setTest(null); }} /></Field>
          <Field label="Note de version"><Input value={note} onChange={(e) => setNote(e.target.value)} /></Field>
          <div className="mt-2 flex flex-wrap gap-2">
            <Button variant="outline" disabled={act.busy} onClick={runTest}>Vérifier et tester</Button>
            <Button disabled={act.busy || !test || test.erreurs.length > 0} onClick={() => save("brouillon")}>Enregistrer en brouillon</Button>
            <Button variant="secondary" disabled={act.busy || !test || test.erreurs.length > 0} onClick={() => save("publie")}>Publier</Button>
          </div>
          {test && (
            <div className="mt-2">
              {test.erreurs.map((e) => <Note key={e} tone="warn">{e}</Note>)}
              {test.avertissements.map((w) => <Note key={w}>{w}</Note>)}
              {test.resultat !== null && <Json value={test.resultat} />}
            </div>
          )}
        </Section>
      </div>
      {tools.data && (
        <Section title={`Outils (${tools.data.outils.length})`} accent="ink">
          <DataTable rows={tools.data.outils} onRow={(r) => load(str(r.id))} columns={[{ key: "nom", label: "Outil" }, { key: "categorie", label: "Catégorie" }, { key: "statut", label: "Statut", render: (r) => <StatutBadge statut={r.statut} /> }, { key: "proprietaire", label: "Propriétaire" }, { key: "_", label: "", render: (r) => r.personnalise ? (
            <div className="flex gap-1" onClick={(e) => e.stopPropagation()}>
              {r.statut !== "publie" && <Button size="sm" variant="secondary" onClick={() => status(str(r.id), "publie")}>Publier</Button>}
              {r.statut === "publie" && <Button size="sm" variant="outline" onClick={() => status(str(r.id), "brouillon")}>Dépublier</Button>}
              {r.statut !== "retire" && <Button size="sm" variant="danger" onClick={() => status(str(r.id), "retire")}>Retirer</Button>}
            </div>) : <span className="text-[11px] text-muted">natif</span> }]} />
        </Section>
      )}
      <ToolRestorePanel />
    </div>
  );
}

// --- Flux Builder -----------------------------------------------------------------------------------------------
export function FluxBuilder() {
  usePageContext({ page: "Flux Builder" }, ["Quels flux sont publiés ?"]);
  const { data, error, loading, reload } = useApi(() => api.get<{ flux: Row[]; demandes: Row[] }>("maker/flux"));
  const [selected, setSelected] = useState("");
  const [args, setArgs] = useState("{}");
  const act = useAction();
  const submit = () => act.run(() => { let a: unknown; try { a = JSON.parse(args || "{}"); } catch { return Promise.reject(new Error("Arguments : JSON invalide.")); } return api.post<Row>(`maker/flux/${encodeURIComponent(selected)}/test`, { arguments: a }); }, (r) => { reload(); return `Demande de test déposée : ${str(r.demande_id ?? r.id ?? "")} (en attente de traitement).`; }, "Déposer une demande de test pour ce flux ?");
  return (
    <div>
      <PageHeader crumbs={[HOME, { label: "TRANSFORM" }, MAKER, { label: "Flux Builder" }]} title="Flux Builder" subtitle="Flux d'échange (Power Automate et autres) : chaque appel dépose une demande, rien n'est envoyé directement depuis l'interface." />
      <Status loading={loading} error={error} />
      {act.feedback}
      {data && (
        <>
          <Section title={`Flux (${data.flux.length})`} accent="green">
            <DataTable rows={data.flux} empty="Aucun flux. Créez un outil de catégorie Flux dans le Tool Builder." onRow={(r) => setSelected(str(r.id))} columns={[{ key: "nom", label: "Flux" }, { key: "statut", label: "Statut", render: (r) => <StatutBadge statut={r.statut} /> }, { key: "proprietaire", label: "Propriétaire" }, { key: "description", label: "Description" }]} />
          </Section>
          {selected && (
            <Section title={`Banc de test : ${selected}`} accent="purple">
              <Field label="Arguments (JSON)"><Textarea className="font-mono text-[11px]" value={args} onChange={(e) => setArgs(e.target.value)} /></Field>
              <Button className="mt-2" disabled={act.busy} onClick={submit}>Déposer une demande de test</Button>
            </Section>
          )}
          <Section title={`Mes demandes (${data.demandes.length})`} accent="ink"><DataTable rows={data.demandes} columns={autoColumns(data.demandes, 8)} /></Section>
        </>
      )}
      <FluxCompletion />
      <FluxHistoryPanel />
      <p className="text-xs text-muted">Les outils de flux se créent ci-dessus ou dans le <Link className="underline" to="/transform/maker/tools">Tool Builder</Link>.</p>
    </div>
  );
}
