/** MAQUETTE — Interactive Chat Experience (aucun appel backend, aucune exécution réelle).
 *  Montre les composants interactifs prévus dans le Chat : Mission Cards, Mission Form, Execution Tracker, KPI Cards,
 *  Data Table, Charts, Scenario Simulator, Deliverable Card, Decision Card, Employee Card, Workforce Chart,
 *  Suggested Actions. Noms des AI Employees et missions repris de la WorkforceSpec Sales ; chiffres d'illustration.
 *  À valider avant développement : dans la version réelle, chaque bloc viendra du contrat `blocs` du backend. */
import { Check, Loader2, Send, X } from "lucide-react";
import { useState, type ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { EChart } from "@/components/charts/EChart";
import { DataTable, Note, PageHeader, Section } from "@/components/common/kit";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

type Mission = { id: string; employe: string; etape: string; autonomie: string; livrable: string; executions: number };
const MISSIONS: Mission[] = [
  { id: "m-ag01-ventes-ventes-capter", employe: "Analyse Ventes", etape: "CAPTER", autonomie: "N0", livrable: "Diagnostic du périmètre — Ventes", executions: 2 },
  { id: "m-ag02-ventes-ventes-predire", employe: "Prévision Ventes", etape: "PRÉDIRE", autonomie: "N1", livrable: "Prévisions des KPI — Ventes", executions: 0 },
  { id: "m-ag03-ventes-sg-strategic_scenarios", employe: "AI Strategy & Growth Manager Ventes", etape: "PRÉDIRE", autonomie: "N1", livrable: "Strategic Scenarios", executions: 0 },
  { id: "m-ag03-ventes-ventes-arbitrer", employe: "AI Strategy & Growth Manager Ventes", etape: "ARBITRER", autonomie: "N1", livrable: "Recommandations priorisées — Ventes", executions: 0 },
  { id: "m-ag04-ventes-ventes-executer", employe: "Exécution Ventes", etape: "EXÉCUTER", autonomie: "N3", livrable: "Plan d'action — Ventes", executions: 0 },
  { id: "m-ag05-ventes-ventes-apprendre", employe: "Amélioration Ventes", etape: "APPRENDRE", autonomie: "N1", livrable: "Bilan prévu / réalisé — Ventes", executions: 0 },
];
// Missions complémentaires (affichées avec « Voir les 14 missions ») : mêmes noms que la WorkforceSpec Sales.
const AUTRES: Mission[] = [
  { id: "m-chef-equipe-ventes-plan", employe: "Chef Équipe Ventes", etape: "COORDONNER", autonomie: "N1", livrable: "Plan de mission de l'équipe — Ventes", executions: 0 },
  { id: "m-ag01-ventes-ventes-comprendre", employe: "Analyse Ventes", etape: "COMPRENDRE", autonomie: "N0", livrable: "Diagnostic du périmètre — Ventes (analyse)", executions: 0 },
  { id: "m-ag03-ventes-sg-business_assessment", employe: "AI Strategy & Growth Manager Ventes", etape: "COMPRENDRE", autonomie: "N0", livrable: "Business Assessment", executions: 0 },
  { id: "m-ag03-ventes-sg-growth_opportunities", employe: "AI Strategy & Growth Manager Ventes", etape: "COMPRENDRE", autonomie: "N0", livrable: "Growth Opportunities", executions: 0 },
  { id: "m-ag03-ventes-sg-business_forecast", employe: "AI Strategy & Growth Manager Ventes", etape: "PRÉDIRE", autonomie: "N1", livrable: "Business Forecast", executions: 0 },
  { id: "m-ag03-ventes-sg-growth_strategy", employe: "AI Strategy & Growth Manager Ventes", etape: "ARBITRER", autonomie: "N1", livrable: "Growth Strategy", executions: 0 },
  { id: "m-ag03-ventes-sg-business_development_plan", employe: "AI Strategy & Growth Manager Ventes", etape: "ARBITRER", autonomie: "N1", livrable: "Business Development Plan", executions: 0 },
  { id: "m-ag03-ventes-sg-business_impact_assessment", employe: "AI Strategy & Growth Manager Ventes", etape: "APPRENDRE", autonomie: "N1", livrable: "Business Impact Assessment", executions: 0 },
];
const EQUIPE = ["Analyse Ventes", "Prévision Ventes", "AI Strategy & Growth Manager Ventes", "Exécution Ventes", "Amélioration Ventes", "Gouvernance Ventes"];
const MOIS = ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12", "2027-01", "2027-02", "2027-03", "2027-04", "2027-05", "2027-06"];
const REEL = [4.1, 4.3, 4.0, 4.6, 4.8, 5.1];

/** Correctif Markdown prévu (lot C1) : même rendu que HAKIM au lieu du texte brut actuel de ChatPage. */
function Md({ text }: { text: string }) {
  return (
    <div className="dn-md text-xs">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{text}</ReactMarkdown>
    </div>
  );
}

function Bubble({ who, children, user }: { who?: string; children: ReactNode; user?: boolean }) {
  return (
    <div className={user ? "ml-auto max-w-[75%] rounded-md border border-brand-green p-2 text-xs" : "max-w-[92%] rounded-md border border-hair p-2"}>
      {who && <p className="mb-1 text-xxs font-semibold">{who}</p>}
      {children}
    </div>
  );
}

function Tag({ children }: { children: ReactNode }) {
  return <span className="rounded bg-brand-purple/10 px-1 text-[10px] font-semibold text-brand-purple">{children}</span>;
}

function Block({ title, kind, children }: { title: string; kind: string; children: ReactNode }) {
  return (
    <div className="mt-2 rounded-md border border-hair bg-white p-2">
      <div className="mb-1 flex items-center gap-2"><span className="text-xs font-semibold">{title}</span><Tag>{kind}</Tag></div>
      {children}
    </div>
  );
}

function MissionCards({ onPick }: { onPick: (m: Mission) => void }) {
  const [all, setAll] = useState(false);
  const full = [...MISSIONS, ...AUTRES];
  return (
    <Block title="Missions et livrables" kind="Mission Cards">
      <p className="text-xxs text-muted">Source : catalogue du Workspace (WorkforceSpec active) · 14 missions · 14 exécutables · 1 exécutée</p>
      {!all ? (
        <div className="mt-1 grid grid-cols-1 gap-2 md:grid-cols-3">
          {MISSIONS.map((m) => (
            <div key={m.id} className="rounded-md border border-hair p-2 text-xs">
              <p className="font-semibold">{m.livrable}</p>
              <p className="text-xxs text-muted">{m.employe}</p>
              <div className="mt-1 flex flex-wrap gap-1">
                <Badge dot={m.executions ? "purple" : "green"}>{m.executions ? "livrable à valider" : "à lancer"}</Badge>
                {m.autonomie >= "N2" && <Badge dot="orange">confirmation requise</Badge>}
              </div>
              <details className="mt-1 text-xxs text-muted"><summary className="cursor-pointer">Détails</summary>Étape {m.etape} · autonomie {m.autonomie} · {m.id}</details>
              <Button size="sm" className="mt-1" onClick={() => onPick(m)}>Préparer</Button>
            </div>
          ))}
        </div>
      ) : (
        <div className="mt-1">
          {[...new Set(full.map((m) => m.employe))].map((g) => (
            <div key={g}>
              <p className="text-xxs font-semibold text-muted">{g}</p>
              {full.filter((m) => m.employe === g).map((m) => (
                <div key={m.id} className="flex items-center gap-2 border-b border-hair py-0.5 text-xs">
                  <span className="flex-1">{m.livrable}</span>
                  <span className="text-xxs text-muted">{m.etape} · {m.autonomie}</span>
                  <Button size="sm" variant="outline" onClick={() => onPick(m)}>Préparer</Button>
                </div>
              ))}
            </div>
          ))}
        </div>
      )}
      <button type="button" className="mt-1 text-xxs underline" onClick={() => setAll(!all)}>{all ? "Affichage compact" : "Voir les 14 missions"}</button>
    </Block>
  );
}

function MissionForm({ m, onRun, onCancel }: { m: Mission; onRun: (d: string) => void; onCancel: () => void }) {
  const [d, setD] = useState("Horizon 6 mois, ventilation par région");
  const [ok, setOk] = useState(false);
  const need = m.autonomie >= "N2";
  return (
    <Block title={`Préparer : ${m.livrable}`} kind="Mission Form">
      <div className="grid grid-cols-1 gap-1 text-xs md:grid-cols-2">
        <p>AI Employee : <b>{m.employe}</b> (publié)</p>
        <p>Livrable attendu : {m.livrable} (rapport)</p>
        <p>Sources : data_sales_orders, data_sales_targets</p>
        <p>Prérequis : ✓ version active · ✓ AI Employee publié</p>
      </div>
      <label className="mt-1 block text-xxs text-muted">Précisions (champ défini par la WorkforceSpec)</label>
      <textarea className="w-full rounded border border-hair p-1 text-xs" rows={2} value={d} onChange={(e) => setD(e.target.value)} />
      {need && <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={ok} onChange={(e) => setOk(e.target.checked)} /> Je confirme l'exécution (autonomie {m.autonomie})</label>}
      <div className="mt-1 flex gap-2">
        <Button size="sm" variant="outline" onClick={onCancel}>Annuler</Button>
        <Button size="sm" disabled={need && !ok} onClick={() => onRun(d)}>Lancer la mission</Button>
      </div>
      <p className="mt-1 text-xxs text-muted">Bouton relié à l'action backend autorisée « run_mission » (droits et prérequis revérifiés au clic).</p>
    </Block>
  );
}

const STEPS = ["Préparation", "execute_sql · lecture des commandes", "forecast · prévision", "render_chart · graphique", "Livrable enregistré"];
function Tracker({ done }: { done: number }) {
  return (
    <Block title="Exécution par Prévision Ventes" kind="Execution Tracker">
      <ol className="space-y-0.5 text-xs">
        {STEPS.map((s, i) => (
          <li key={s} className="flex items-center gap-1">
            {i < done ? <Check className="h-3 w-3 text-brand-green" /> : i === done ? <Loader2 className="h-3 w-3 animate-spin" /> : <span className="inline-block h-3 w-3 rounded-full border border-hair" />}
            <span className={i > done ? "text-muted" : ""}>{s}</span>
          </li>
        ))}
      </ol>
    </Block>
  );
}

function Kpis() {
  const k = [["CA HT prévu (6 mois)", "31,2 M€"], ["Écart / objectif", "−3,4 %"], ["Fiabilité du modèle", "MAPE 6,1 %"]];
  return (
    <Block title="Indicateurs" kind="KPI Cards">
      <div className="grid grid-cols-3 gap-2">{k.map(([l, v]) => <div key={l} className="rounded-md border border-hair p-2"><p className="text-xxs text-muted">{l}</p><p className="text-base font-semibold">{v}</p></div>)}</div>
    </Block>
  );
}

function series(h: number, delta: number) {
  const last = REEL[REEL.length - 1];
  return Array.from({ length: h }, (_, i) => Math.round((last * (1 + ((delta / 100 + 0.01) * (i + 1)) / 3)) * 100) / 100);
}
function ForecastChart({ h = 6, delta = 0 }: { h?: number; delta?: number }) {
  const pad = (a: (number | null)[]) => [...a, ...Array(MOIS.length - a.length).fill(null)];
  const f = series(h, delta);
  return (
    <EChart height={200} option={{
      tooltip: { trigger: "axis" }, legend: { bottom: 0 }, grid: { left: 40, right: 10, top: 10, bottom: 40 },
      xAxis: { type: "category", data: MOIS.slice(0, REEL.length + h) },
      yAxis: { type: "value", name: "M€" },
      series: [
        { name: "Réel", type: "line", data: pad(REEL).slice(0, REEL.length + h) },
        { name: "Prévision", type: "line", lineStyle: { type: "dashed" }, data: [...Array(REEL.length - 1).fill(null), REEL[REEL.length - 1], ...f] },
      ],
    }} />
  );
}

function Results() {
  const rows = [
    { Région: "Île-de-France", "Réel 6 mois": "9,8 M€", "Prévision 6 mois": "10,4 M€", Écart: "+6,1 %" },
    { Région: "Auvergne-Rhône-Alpes", "Réel 6 mois": "5,9 M€", "Prévision 6 mois": "6,0 M€", Écart: "+1,7 %" },
    { Région: "Occitanie", "Réel 6 mois": "4,2 M€", "Prévision 6 mois": "3,9 M€", Écart: "−7,1 %" },
  ];
  return (
    <>
      <Block title="CA HT mensuel : réel et prévision" kind="Chart"><ForecastChart /></Block>
      <Block title="Résultats par région" kind="Data Table">
        <DataTable rows={rows} columns={Object.keys(rows[0]).map((k) => ({ key: k, label: k }))} />
      </Block>
    </>
  );
}

function Deliverable() {
  const [st, setSt] = useState<"a_valider" | "valide" | "rejete">("a_valider");
  const [motif, setMotif] = useState("");
  return (
    <Block title="Prévisions des KPI — Ventes · v1" kind="Deliverable Card">
      <p className="text-xxs text-muted">Preuve L0 (réponse de l'AI Employee, non calculée) · produit le 2026-12-15 10:42 · sources : data_sales_orders, data_sales_targets · même livrable visible dans WORK et Mission Center</p>
      <p className="mt-1 text-xs">Statut : <b>{st === "a_valider" ? "à valider" : st === "valide" ? "validé" : "rejeté"}</b></p>
      <div className="mt-1 flex flex-wrap items-center gap-2">
        <Button size="sm" variant="outline">Ouvrir</Button>
        <Button size="sm" variant="outline">Télécharger</Button>
        {st === "a_valider" && <>
          <input className="h-7 w-56 rounded border border-hair px-1 text-xs" placeholder="Motif (obligatoire pour un rejet)" value={motif} onChange={(e) => setMotif(e.target.value)} />
          <Button size="sm" onClick={() => setSt("valide")}><Check /> Valider</Button>
          <Button size="sm" variant="danger" disabled={!motif.trim()} onClick={() => setSt("rejete")}><X /> Rejeter</Button>
        </>}
      </div>
    </Block>
  );
}

function Suggestions({ onSimulate, onOrg, onDecision }: { onSimulate: () => void; onOrg: () => void; onDecision: () => void }) {
  return (
    <Block title="Prochaines actions possibles" kind="Suggested Actions">
      <div className="flex flex-wrap gap-1">
        <Button size="sm" variant="outline" onClick={onSimulate}>Simuler un scénario</Button>
        <Button size="sm" variant="outline" onClick={onDecision}>Recommandations priorisées (ARBITRER)</Button>
        <Button size="sm" variant="outline" onClick={onOrg}>Voir l'organigramme</Button>
      </div>
      <p className="mt-1 text-xxs text-muted">Missions suivantes lues dans la WorkforceSpec (dépendances), jamais proposées librement par le modèle.</p>
    </Block>
  );
}

function Simulator() {
  const [h, setH] = useState(6);
  const [delta, setDelta] = useState(0);
  return (
    <Block title="Scénarios sur le CA HT" kind="Scenario Simulator">
      <div className="flex flex-wrap items-center gap-3 text-xs">
        <label>Horizon <select className="rounded border border-hair px-1" value={h} onChange={(e) => setH(Number(e.target.value))}>{[3, 6].map((x) => <option key={x} value={x}>{x} mois</option>)}</select></label>
        <label>Variation supposée <input type="range" min={-10} max={10} value={delta} onChange={(e) => setDelta(Number(e.target.value))} /> {delta > 0 ? "+" : ""}{delta} %</label>
      </div>
      <ForecastChart h={h} delta={delta} />
      <p className="text-xxs text-muted">Version réelle : valeurs calculées par le moteur GROW existant (Strategic Scenarios), hypothèses affichées, aucun chiffre produit par le modèle.</p>
    </Block>
  );
}

function OrgChart({ onPick }: { onPick: (n: string) => void }) {
  return (
    <Block title="AI Workforce · Ventes" kind="Workforce Chart">
      <div className="flex flex-col items-center gap-2 text-xs">
        <button type="button" className="rounded-md border-2 border-brand-purple px-3 py-1 font-semibold" onClick={() => onPick("Chef Équipe Ventes")}>Chef Équipe Ventes · AI Manager</button>
        <div className="h-3 w-px bg-hair" />
        <div className="flex flex-wrap justify-center gap-2">
          {EQUIPE.map((n) => <button key={n} type="button" className="rounded-md border border-hair px-2 py-1 hover:border-brand-green" onClick={() => onPick(n)}>{n}</button>)}
        </div>
      </div>
    </Block>
  );
}

function EmployeeCard({ name }: { name: string }) {
  const m = MISSIONS.filter((x) => x.employe === name);
  return (
    <Block title={name} kind="Employee Card">
      <div className="grid grid-cols-1 gap-1 text-xs md:grid-cols-2">
        <p>Statut : publié · autonomie max {m.length ? m.map((x) => x.autonomie).sort().pop() : "N1"}</p>
        <p>Expertise : capacités issues de la WorkforceSpec</p>
        <p className="md:col-span-2">Responsabilités : {m.length ? m.map((x) => x.livrable).join(" · ") : "coordination de l'équipe et plan de mission"}</p>
      </div>
    </Block>
  );
}

function DecisionCard() {
  const [d, setD] = useState<"" | "ok" | "ko">("");
  return (
    <Block title="Validation requise : Exécution Ventes veut créer une action N3" kind="Decision Card">
      <p className="text-xs">Action proposée : relancer les 12 opportunités à forte probabilité d'Occitanie (liste blanche, aucune action N4).</p>
      {d ? <p className="mt-1 text-xs">Décision enregistrée : <b>{d === "ok" ? "approuvée" : "refusée"}</b> (Decision Center)</p> : (
        <div className="mt-1 flex gap-2">
          <Button size="sm" onClick={() => setD("ok")}><Check /> Approuver</Button>
          <Button size="sm" variant="danger" onClick={() => setD("ko")}><X /> Refuser</Button>
        </div>
      )}
    </Block>
  );
}

const MD_REPLY = "Je coordonne **6 AI Employees**. Choisissez une mission ci-dessous : je prépare sa configuration ici même.";

export default function ChatMaquette() {
  const [stage, setStage] = useState(0);         // 0 missions, 1 form, 2 en cours, 3 résultat
  const [pick, setPick] = useState<Mission | null>(null);
  const [demande, setDemande] = useState("");
  const [done, setDone] = useState(0);
  const [extra, setExtra] = useState<string[]>([]);
  const [who, setWho] = useState("");
  const run = (d: string) => {
    setDemande(d); setStage(2); setDone(0);
    STEPS.forEach((_, i) => window.setTimeout(() => { setDone(i + 1); if (i === STEPS.length - 1) setStage(3); }, 700 * (i + 1)));
  };
  const add = (k: string) => setExtra((e) => (e.includes(k) ? e : [...e, k]));
  return (
    <div className="space-y-3">
      <PageHeader crumbs={[{ label: "Accueil", to: "/" }, { label: "Chat", to: "/chat" }, { label: "Maquette" }]} title="Maquette · Chat interactif"
        subtitle="Parcours cible avec Chef Équipe Ventes. Données d'illustration : aucun appel au backend, aucune exécution réelle." />
      <Note tone="warn">Maquette à valider. Les étiquettes violettes indiquent le composant prévu. Dans la version réelle, chaque bloc est construit par le backend à partir des registres autorisés ; le modèle choisit seulement l'intention.</Note>
      <Section title="Agent : Chef Équipe Ventes (@ventes-2)" accent="purple" right={<span className="text-xxs text-muted">Workspace : Sales (recette)</span>}>
        <div className="space-y-2">
          <Bubble user>Tes missions et livrables</Bubble>
          <Bubble who="Chef Équipe Ventes">
            <Md text={MD_REPLY} />
            <MissionCards onPick={(m) => { setPick(m); setStage(1); }} />
          </Bubble>
          {pick && stage >= 1 && <Bubble user>Préparer : {pick.livrable}</Bubble>}
          {pick && stage === 1 && <Bubble who="Chef Équipe Ventes"><MissionForm m={pick} onRun={run} onCancel={() => { setPick(null); setStage(0); }} /></Bubble>}
          {pick && stage >= 2 && (
            <>
              <Bubble user>Lancer la mission · « {demande} »</Bubble>
              <Bubble who="DISCOVERY"><Tracker done={done} /></Bubble>
            </>
          )}
          {stage === 3 && (
            <Bubble who="Prévision Ventes">
              <Md text={"**Prévision terminée.** Le CA HT progresserait de *+4 %* sur 6 mois, mais reste **3,4 % sous l'objectif**. L'écart vient surtout d'Occitanie."} />
              <Kpis />
              <Results />
              <Deliverable />
              <Suggestions onSimulate={() => add("sim")} onOrg={() => add("org")} onDecision={() => add("dec")} />
            </Bubble>
          )}
          {extra.map((k) => (
            <Bubble key={k} who={k === "dec" ? "Exécution Ventes" : "Chef Équipe Ventes"}>
              {k === "sim" && <Simulator />}
              {k === "org" && <><OrgChart onPick={setWho} />{who && <EmployeeCard name={who} />}</>}
              {k === "dec" && <DecisionCard />}
            </Bubble>
          ))}
        </div>
        <div className="mt-3 flex gap-2">
          <input className="h-8 flex-1 rounded border border-hair px-2 text-xs" placeholder="Saisie désactivée dans la maquette" disabled />
          <Button size="sm" disabled><Send /> Envoyer</Button>
          <Button size="sm" variant="outline" onClick={() => { setStage(0); setPick(null); setExtra([]); setWho(""); }}>Rejouer</Button>
        </div>
      </Section>
    </div>
  );
}
