"use client";

import { Plus, Sparkles, X } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { api } from "@/lib/api";
import { cn } from "@/lib/format";
import { LIB_DISQUALIFIERS, LIB_INDUSTRIES, LIB_PAINS, LIB_REGIONS, LIB_ROLES, LIB_SERVICES } from "@/lib/library";

export type PickerField = "services" | "industries" | "roles" | "regions" | "pains" | "disqualifiers";

const LIBRARY: Record<PickerField, string[]> = {
  services: LIB_SERVICES,
  industries: LIB_INDUSTRIES,
  roles: LIB_ROLES,
  regions: LIB_REGIONS,
  pains: LIB_PAINS,
  disqualifiers: LIB_DISQUALIFIERS,
};

/** Library matches for what was typed: starts-with first, then word starts, then anywhere. */
export function matchLibrary(list: string[], query: string, skip: Set<string>, limit = 8): string[] {
  const q = query.trim().toLowerCase();
  if (q.length < 1) return [];
  const starts: string[] = [];
  const words: string[] = [];
  const inside: string[] = [];
  for (const item of list) {
    const k = item.toLowerCase();
    if (skip.has(k)) continue;
    if (k.startsWith(q)) starts.push(item);
    else if (k.split(/[\s/-]+/).some((w) => w.startsWith(q))) words.push(item);
    else if (q.length >= 2 && k.includes(q)) inside.push(item);
  }
  const seen = new Set<string>();
  return [...starts, ...words, ...inside]
    .filter((x) => !seen.has(x.toLowerCase()) && Boolean(seen.add(x.toLowerCase())))
    .slice(0, limit);
}

interface Props {
  label: string;
  hint?: string;
  value: string[];
  onChange: (v: string[]) => void;
  suggestions: string[];
  /** Pills shown first because the AI picked them from the founder's own pages. */
  highlight?: string[];
  single?: boolean;
  /** Optional safety limit. There is none by default: pick as many as you like. */
  max?: number;
  placeholder?: string;
  /** Turns on the as-you-type dropdown (big built-in list, plus AI when the account has its own key). */
  field?: PickerField;
}

/** Pick from suggestion pills or type your own. Selected items sit on top, suggestions below. */
export function PillPicker({ label, hint, value, onChange, suggestions, highlight = [], single, max, placeholder = "Type to search, or add your own and press Enter", field }: Props) {
  const [draft, setDraft] = useState("");
  const [showAll, setShowAll] = useState(false);
  const [focused, setFocused] = useState(false);
  const [active, setActive] = useState(-1);
  const [aiItems, setAiItems] = useState<string[]>([]);
  const listId = useId();
  const seq = useRef(0);
  const chosen = new Set(value.map((v) => v.toLowerCase()));
  const hot = new Set(highlight.map((h) => h.toLowerCase()));
  const open = suggestions.filter((s) => !chosen.has(s.toLowerCase()));
  const visible = showAll ? open : open.slice(0, 10);

  const typed = draft.trim().replace(/\s+/g, " ");
  const skip = useMemo(() => new Set(value.map((v) => v.toLowerCase())), [value]);
  const local = useMemo(() => (field ? matchLibrary([...suggestions, ...LIBRARY[field]], typed, skip) : []), [field, suggestions, typed, skip]);
  const ai = aiItems.filter((a) => !skip.has(a.toLowerCase()) && !local.some((l) => l.toLowerCase() === a.toLowerCase()));
  const options = [...local, ...ai].slice(0, 12);
  const exact = options.some((o) => o.toLowerCase() === typed.toLowerCase());
  const rows = typed ? [...options, ...(exact || skip.has(typed.toLowerCase()) ? [] : [typed])] : [];
  const dropdown = Boolean(field) && focused && rows.length > 0;

  // Ask the AI for more matches once the person pauses. Silent when the account has no AI key of its own.
  useEffect(() => {
    if (!field || typed.length < 2) {
      setAiItems([]);
      return;
    }
    const mine = ++seq.current;
    const t = setTimeout(() => {
      api
        .post<{ items: string[]; ai: boolean }>("/profile/suggest", { field, query: typed.slice(0, 60), have: value.slice(0, 80) })
        .then((r) => {
          if (mine === seq.current) setAiItems(r.items ?? []);
        })
        .catch(() => {
          if (mine === seq.current) setAiItems([]);
        });
    }, 450);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [field, typed]);

  const add = (raw: string) => {
    const item = raw.trim().replace(/\s+/g, " ").slice(0, 60);
    if (!item || chosen.has(item.toLowerCase())) return;
    if (single) return onChange([item]);
    if (max && value.length >= max) return;
    onChange([...value, item]);
  };
  const pick = (item: string) => {
    add(item);
    setDraft("");
    setAiItems([]);
    setActive(-1);
  };
  const remove = (item: string) => onChange(value.filter((v) => v !== item));
  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (dropdown && (e.key === "ArrowDown" || e.key === "ArrowUp")) {
      e.preventDefault();
      setActive((a) => (e.key === "ArrowDown" ? (a + 1) % rows.length : (a - 1 + rows.length) % rows.length));
    } else if (e.key === "Escape" && dropdown) {
      setFocused(false);
    } else if ((e.key === "Enter" || e.key === ",") && draft.trim()) {
      e.preventDefault();
      pick(dropdown && active >= 0 && e.key === "Enter" ? rows[active] : draft.replace(/,$/, ""));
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

      <div className="relative">
        <input
          value={draft}
          onChange={(e) => {
            setDraft(e.target.value);
            setActive(-1);
          }}
          onKeyDown={onKey}
          onFocus={() => setFocused(true)}
          onBlur={() => {
            // Small delay so a click on a dropdown row lands before the list closes.
            setTimeout(() => setFocused(false), 120);
            if (draft.trim()) {
              add(draft);
              setDraft("");
            }
          }}
          role={field ? "combobox" : undefined}
          aria-expanded={field ? dropdown : undefined}
          aria-controls={field ? listId : undefined}
          aria-autocomplete={field ? "list" : undefined}
          placeholder={single && value.length ? "Or type a different one" : placeholder}
          aria-label={`Add your own: ${label}`}
          autoComplete="off"
          className="h-9 w-full rounded-lg border border-line2 bg-surface px-3 text-base text-ink placeholder:text-ink3 transition focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20"
        />
        {dropdown && (
          <ul id={listId} role="listbox" className="absolute left-0 right-0 top-full z-20 mt-1 max-h-64 overflow-auto rounded-lg border border-line2 bg-surface py-1 shadow-lg">
            {rows.map((r, i) => {
              const custom = i === options.length;
              return (
                <li key={`${r}-${i}`} role="option" aria-selected={i === active}>
                  <button
                    type="button"
                    onMouseDown={(e) => e.preventDefault()}
                    onClick={() => pick(r)}
                    className={cn("flex w-full items-center gap-2 px-3 py-2 text-left text-sm", i === active ? "bg-ink/5 text-ink" : "text-ink2 hover:bg-ink/5 hover:text-ink")}
                  >
                    <Plus className="h-3.5 w-3.5 shrink-0 text-ink3" aria-hidden />
                    {custom ? <span>Add &ldquo;{r}&rdquo;</span> : r}
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </fieldset>
  );
}
