import { forwardRef, type HTMLAttributes } from "react";
import { cn } from "@/lib/utils";

export type Accent = "green" | "purple" | "orange" | "ink" | "none";

const ACCENT: Record<Accent, string> = {
  green: "dn-accent-green",
  purple: "dn-accent-purple",
  orange: "dn-accent-orange",
  ink: "dn-accent-ink",
  none: "",
};

// shadcn/ui Card : fond blanc, filet neutre, une seule bordure coloree (liseret haut).
export const Card = forwardRef<HTMLDivElement, HTMLAttributes<HTMLDivElement> & { accent?: Accent }>(
  ({ className, accent = "none", ...props }, ref) => (
    <div ref={ref} className={cn("dn-card", ACCENT[accent], className)} {...props} />
  ),
);
Card.displayName = "Card";

export const CardHeader = ({ className, ...p }: HTMLAttributes<HTMLDivElement>) => (
  <div className={cn("flex items-center gap-2 px-3 pt-3", className)} {...p} />
);
export const CardTitle = ({ className, ...p }: HTMLAttributes<HTMLHeadingElement>) => (
  <h2 className={cn("text-sm font-semibold", className)} {...p} />
);
export const CardContent = ({ className, ...p }: HTMLAttributes<HTMLDivElement>) => (
  <div className={cn("px-3 pb-3 pt-2", className)} {...p} />
);
