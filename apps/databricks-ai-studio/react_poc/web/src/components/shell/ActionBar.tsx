import { Briefcase, ExternalLink, Hammer } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useStore } from "@/lib/store";

/** Accès à Maker Studio et Business Portal : pages de l'application Streamlit existante (DISCOVERY_STREAMLIT_URL). */
export function ActionBar() {
  const { shell } = useStore();
  const actions = shell?.actions ?? [];
  return (
    <div className="my-3 flex flex-wrap gap-2">
      {actions.map((a, i) => {
        const Icon = i === 0 ? Hammer : Briefcase;
        const variant = i === 0 ? "default" : "secondary";
        return a.url ? (
          <Button key={a.page} variant={variant} asChild>
            <a href={a.url} target="_blank" rel="noreferrer">
              <Icon /> {a.libelle} <ExternalLink className="!size-3" />
            </a>
          </Button>
        ) : (
          <Button key={a.page} variant={variant} disabled title="Définissez DISCOVERY_STREAMLIT_URL (adresse de l'application Streamlit) pour activer ce lien.">
            <Icon /> {a.libelle}
          </Button>
        );
      })}
    </div>
  );
}
