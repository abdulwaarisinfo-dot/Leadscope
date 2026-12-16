"use client";

import { Plus, Sparkles, X } from "lucide-react";
import { useState } from "react";
import type { KeyboardEvent } from "react";
import { cn } from "@/lib/format";

interface Props {
  label: string;
  hint?: string;
  value: string[];
  onChange: (v: string[]) => void;
  suggestions: string[];
  /** Pills shown first because the AI picked them from the founder's own pages. */
  highlight?: string[];
  single?: boolean;
  max?: number;
  placeholder?: string;
}

/** Pick from suggestion pills or type your own. Selected items sit on top, suggestions below. */
export function PillPicker({ label, hint, value, onChange, suggestions, highlight = [], single, max = 12, placeholder = "Add your own and press Enter" }: Props) {
  const [draft, setDraft] = useState("");
  const [showAll, setShowAll] = useState(false);
  const chosen = new Set(value.map((v) => v.toLowerCase()));
  const hot = new Set(highlight.map((h) => h.toLowerCase()));
  const open = suggestions.filter((s) => !chosen.has(s.toLowerCase()));
  const visible = showAll ? open : open.slice(0, 10);

  const add = (raw: string) => {
    const item = raw.trim().replace(/\s+/g, " ").slice(0, 60);
    if (!item || chosen.has(item.toLowerCase())) return;
    if (single) return onChange([item]);
    if (value.length >= max) return;
    onChange([...value, item]);
  };
  const remove = (item: string) => onChange(value.filter((v) => v !== item));
  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if ((e.key === "Enter" || e.key === ",") && draft.trim()) {
      e.preventDefault();
      add(draft.replace(/,$/, ""));
      setDraft("");
    } else if (e.key === "Backspace" && !draft && value.length && !single) {
      remove(value[value.length - 1]);
    }
  };

  return (
    <fieldset className="space-y-2.5">
      <legend className="text-sm font-medium text-ink">{label}</legend>
      {hint && <p className="-mt-1 text-xs text-ink3">{hint}</p>}

      {value.length > 0 && (
        <ul className="flex flex-wrap gap-1.5" aria-label={`Selected: ${label}`}>
          {value.map((v) => (
            <li key={v}>
              <button type="button" onClick={() => remove(v)} aria-label={`Remove ${v}`} className="group inline-flex h-8 items-center gap-1.5 rounded-full bg-ink pl-3 pr-2 text-sm font-medium text-white transition hover:bg-ink/85">
                {v}
                <X className="h-3.5 w-3.5 opacity-60 group-hover:opacity-100" aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      )}

      <div className="flex flex-wrap gap-1.5" role="group" aria-label={`Suggestions: ${label}`}>
        {visible.map((s) => (
          <button
            key={s}
            type="button"
            aria-pressed={false}
            onClick={() => add(s)}
            className={cn(
              "inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-sm transition active:scale-[0.97]",
              hot.has(s.toLowerCase()) ? "border-accent/30 bg-accent/[0.06] text-ink hover:bg-accent/10" : "border-line2 bg-surface text-ink2 hover:border-ink/30 hover:text-ink",
            )}
          >
            {hot.has(s.toLowerCase()) ? <Sparkles className="h-3.5 w-3.5 text-accent" aria-hidden /> : <Plus className="h-3.5 w-3.5 text-ink3" aria-hidden />}
            {s}
          </button>
        ))}
        {open.length > 10 && (
          <button type="button" onClick={() => setShowAll((v) => !v)} className="h-8 rounded-full px-2.5 text-sm font-medium text-ink2 underline underline-offset-2 hover:text-ink">
            {showAll ? "Show fewer" : `${open.length - 10} more`}
          </button>
        )}
      </div>

      <input
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={onKey}
        onBlur={() => {
          if (draft.trim()) {
            add(draft);
            setDraft("");
          }
        }}
        placeholder={single && value.length ? "Or type a different one" : placeholder}
        aria-label={`Add your own: ${label}`}
        className="h-9 w-full rounded-lg border border-line2 bg-surface px-3 text-base text-ink placeholder:text-ink3 transition focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20"
      />
    </fieldset>
  );
}
