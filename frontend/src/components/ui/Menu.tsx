"use client";

import { MoreHorizontal } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/format";

export interface MenuItem {
  label: string;
  onClick: () => void;
  tone?: "default" | "danger";
}

export function Menu({ label, items, className }: { label: string; items: MenuItem[]; className?: string }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => !ref.current?.contains(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.stopPropagation();
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc, true);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", esc, true);
    };
  }, [open]);
  if (!items.length) return null;
  return (
    <div ref={ref} className={cn("relative", className)}>
      <button type="button" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((o) => !o)} className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-line2 bg-surface px-3 text-sm font-medium text-ink shadow-card transition hover:bg-sunken">
        <MoreHorizontal className="h-4 w-4" aria-hidden />
        {label}
      </button>
      {open && (
        <div role="menu" className="absolute bottom-full right-0 z-10 mb-1.5 min-w-[200px] overflow-hidden rounded-xl bg-surface p-1 shadow-pop animate-fadeIn">
          {items.map((it) => (
            <button key={it.label} role="menuitem" onClick={() => { setOpen(false); it.onClick(); }} className={cn("flex w-full items-center rounded-lg px-3 py-2 text-left text-sm transition hover:bg-sunken", it.tone === "danger" ? "text-bad" : "text-ink")}>
              {it.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
