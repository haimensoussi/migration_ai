import { Briefcase, Hammer } from "lucide-react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { useStore } from "@/lib/store";

/** Accès à Maker Studio et Business Portal (routes React fournies par /api/shell). */
export function ActionBar() {
  const { shell } = useStore();
  const actions = shell?.actions ?? [];
  return (
    <div className="my-3 flex flex-wrap gap-2">
      {actions.map((a, i) => {
        const Icon = i === 0 ? Hammer : Briefcase;
        const variant = i === 0 ? "default" : "secondary";
        return a.route ? (
          <Button key={a.page} variant={variant} asChild>
            <Link to={a.route}>
              <Icon /> {a.libelle}
            </Link>
          </Button>
        ) : (
          <Button key={a.page} variant={variant} disabled title="Pas encore disponible.">
            <Icon /> {a.libelle}
          </Button>
        );
      })}
    </div>
  );
}
