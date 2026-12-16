"use client";

import { Check, Copy, Loader2 } from "lucide-react";
import { useState } from "react";
import type { ReactNode } from "react";
import { cn, fitTone, STAGES } from "@/lib/format";
import type { Stage } from "@/lib/types";

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={cn("h-4 w-4 animate-spin text-ink3", className)} aria-label="Loading" />;
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("shimmer rounded-md", className)} aria-hidden />;
}

export function Kbd({ children }: { children: ReactNode }) {
  return <kbd className="inline-flex h-5 min-w-5 items-center justify-center rounded border border-line2 bg-surface px-1 font-mono text-2xs text-ink2">{children}</kbd>;
}

export function StagePill({ stage }: { stage: Stage }) {
  const s = STAGES[stage] ?? STAGES.new;
  return <span className={cn("inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset", s.tone)}>{s.label}</span>;
}

export function FitMeter({ score, compact }: { score: number; compact?: boolean }) {
  const tone = fitTone(score);
  return (
    <div className="flex items-center gap-2" title={`Fit score ${score} out of 100`}>
      <span className={cn("w-7 text-right text-sm font-semibold tabular-nums", tone.text)}>{score}</span>
      <span className={cn("h-1.5 overflow-hidden rounded-full bg-line", compact ? "w-12" : "w-24")}>
        <span className={cn("block h-full rounded-full", tone.bar)} style={{ width: `${score}%` }} />
      </span>
    </div>
  );
}

export function Avatar({ name, size = 36 }: { name: string; size?: number }) {
  const letters = name.trim().split(/\s+/).filter(Boolean);
  const text = letters.length ? ((letters[0][0] ?? "") + (letters.length > 1 ? letters[letters.length - 1][0] : "")).toUpperCase() : "?";
  return (
    <span className="inline-flex shrink-0 items-center justify-center rounded-full bg-sunken font-medium text-ink2 ring-1 ring-inset ring-line" style={{ width: size, height: size, fontSize: size * 0.36 }} aria-hidden>
      {text}
    </span>
  );
}

export function CopyButton({ text, label = "Copy", className }: { text: string; label?: string; className?: string }) {
  const [done, setDone] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const el = document.createElement("textarea");
      el.value = text;
      el.style.position = "fixed";
      el.style.opacity = "0";
      document.body.appendChild(el);
      el.select();
      document.execCommand("copy");
      el.remove();
    }
    setDone(true);
    setTimeout(() => setDone(false), 1600);
  };
  return (
    <button type="button" onClick={copy} disabled={!text} className={cn("inline-flex h-7 items-center gap-1.5 rounded-md px-2 text-xs font-medium transition", done ? "bg-emerald-50 text-emerald-700" : "text-ink2 hover:bg-sunken hover:text-ink", "disabled:opacity-40", className)}>
      {done ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
      {done ? "Copied" : label}
    </button>
  );
}

export function EmptyState({ icon, title, body, children }: { icon: ReactNode; title: string; body: ReactNode; children?: ReactNode }) {
  return (
    <div className="mx-auto flex max-w-md flex-col items-center px-6 py-16 text-center animate-fadeIn">
      <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-sunken text-ink2 ring-1 ring-inset ring-line">{icon}</div>
      <h2 className="text-[17px] font-semibold text-ink">{title}</h2>
      <p className="mt-1.5 text-base text-ink2">{body}</p>
      {children && <div className="mt-5 flex flex-wrap items-center justify-center gap-2">{children}</div>}
    </div>
  );
}

export function Banner({ tone = "info", children, action }: { tone?: "info" | "warn" | "error"; children: ReactNode; action?: ReactNode }) {
  const tones = { info: "bg-blue-50 text-blue-900 ring-blue-200", warn: "bg-amber-50 text-amber-900 ring-amber-200", error: "bg-red-50 text-red-900 ring-red-200" };
  return (
    <div className={cn("flex items-center justify-between gap-3 rounded-xl px-3.5 py-2.5 text-sm ring-1 ring-inset", tones[tone])}>
      <div>{children}</div>
      {action}
    </div>
  );
}

export function SectionTitle({ children, aside }: { children: ReactNode; aside?: ReactNode }) {
  return (
    <div className="mb-2 flex items-center justify-between">
      <h3 className="text-xs font-semibold uppercase tracking-wider text-ink3">{children}</h3>
      {aside}
    </div>
  );
}
