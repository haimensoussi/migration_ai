import type { HTMLAttributes } from "react";
import { cn } from "@/lib/utils";

const DOT: Record<string, string> = { green: "bg-brand-green", purple: "bg-brand-purple", orange: "bg-brand-orange", ink: "bg-ink" };

/** Pastille : fond blanc, texte noir ; la couleur n'est portee que par le point. */
export function Badge({ className, dot, children, ...p }: HTMLAttributes<HTMLSpanElement> & { dot?: keyof typeof DOT }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full border border-hair bg-white px-2 py-0.5 text-xxs text-ink", className)} {...p}>
      {dot && <span className={cn("h-1.5 w-1.5 rounded-full", DOT[dot])} />}
      {children}
    </span>
  );
}

export function statusDot(statut: string): "green" | "orange" | "ink" | "purple" {
  const s = (statut || "").toLowerCase();
  if (["actif", "publie", "reussi", "executee", "validee", "succes"].includes(s)) return "green";
  if (["archive", "refusee", "echec", "erreur", "bloquee"].includes(s)) return "orange";
  if (["proposee", "brouillon", "en_attente"].includes(s)) return "purple";
  return "ink";
}
