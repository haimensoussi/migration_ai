import { HakimChat } from "@/components/hakim/HakimChat";
import { Breadcrumb } from "@/components/shell/Breadcrumb";
import { usePageContext } from "@/lib/store";
import { MentionPanel, VoicePanel } from "@/pages/CompletionPanels";

/** HAKIM AI plein écran : même conversation et même contexte que le panneau droit. */
export default function HakimPage() {
  usePageContext({ page: "HakimAI" }, [
    "Guide-moi pour transformer mon activité avec l'IA, étape par étape",
    "Quels agents sont disponibles ?",
    "Quels Workspaces ne sont pas conformes ?",
  ]);
  return (
    <div className="flex h-full flex-col">
      <Breadcrumb items={[{ label: "Factory Portal", to: "/" }, { label: "HAKIM AI" }]} />
      <div className="min-h-0 flex-1 rounded-lg border border-hair">
        <HakimChat variant="page" />
      </div>
      <details className="mt-2">
        <summary className="cursor-pointer text-xs text-muted">Mentions @agent et HakimAI Voix</summary>
        <MentionPanel />
        <VoicePanel />
      </details>
    </div>
  );
}
