"use client";

import { useState, type ReactNode } from "react";
import { cn } from "@/lib/format";

/** One idea per card: a plain heading, then its content. Used for every section of the lead drawer. */
export function Card({ title, aside, tone, children }: { title?: string; aside?: ReactNode; tone?: "good" | "warn" | "note"; children: ReactNode }) {
  return (
    <section
      className={cn(
        "rounded-xl border bg-surface p-4",
        tone === "good" && "border-emerald-200 bg-emerald-50/40",
        tone === "warn" && "border-amber-200 bg-amber-50/50",
        tone === "note" && "border-line bg-sunken/60",
        !tone && "border-line",
      )}
    >
      {title && (
        <div className="mb-2.5 flex items-baseline justify-between gap-3">
          <h3 className="text-sm font-semibold text-ink">{title}</h3>
          {aside}
        </div>
      )}
      {children}
    </section>
  );
}

/** Long text cut to a few lines with a "Read more" link. Short text is shown as it is. */
export function ClampText({ text, lines = 3, className }: { text: string; lines?: 3 | 4; className?: string }) {
  const [open, setOpen] = useState(false);
  const long = text.length > lines * 75 || text.split("\n").length > lines;
  return (
    <div>
      <p className={cn("whitespace-pre-line text-sm leading-relaxed", className, !open && long && (lines === 3 ? "line-clamp-3" : "line-clamp-4"))}>{text}</p>
      {long && (
        <button type="button" onClick={() => setOpen(!open)} className="mt-1.5 text-xs font-medium text-accent hover:underline">
          {open ? "Show less" : "Read more"}
        </button>
      )}
    </div>
  );
}
