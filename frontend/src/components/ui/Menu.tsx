"use client";

import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/format";

export interface MenuItem {
  label: string;
  onClick: () => void;
  tone?: "default" | "danger";
}

export function Menu({ label, items, className, down, quiet }: { label: string; items: MenuItem[]; className?: string; down?: boolean; quiet?: boolean }) {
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
      <button type="button" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((o) => !o)} className={cn("inline-flex h-9 items-center gap-1.5 rounded-lg px-3 text-sm font-medium transition", quiet ? "text-ink2 hover:bg-sunken hover:text-ink" : "border border-line2 bg-surface text-ink shadow-card hover:bg-sunken")}>
        {label}
      </button>
      {open && (
        <div role="menu" className={cn("absolute right-0 z-40 min-w-[200px] overflow-hidden rounded-xl bg-surface p-1 shadow-pop animate-fadeIn", down ? "top-full mt-1.5" : "bottom-full mb-1.5")}>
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
