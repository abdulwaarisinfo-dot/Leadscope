"use client";

import { X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { InputHTMLAttributes, KeyboardEvent, ReactNode, TextareaHTMLAttributes } from "react";
import { cn } from "@/lib/format";

const base =
  "w-full rounded-lg border border-line2 bg-surface px-3 text-base text-ink placeholder:text-ink3 transition focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20 disabled:bg-sunken disabled:text-ink3";

export function Field({ label, hint, error, children, className }: { label?: string; hint?: ReactNode; error?: string; children: ReactNode; className?: string }) {
  return (
    <label className={cn("block", className)}>
      {label && <span className="mb-1.5 block text-sm font-medium text-ink">{label}</span>}
      {children}
      {error ? <span className="mt-1.5 block text-sm text-bad">{error}</span> : hint ? <span className="mt-1.5 block text-xs text-ink3">{hint}</span> : null}
    </label>
  );
}

export function Input({ className, ...rest }: InputHTMLAttributes<HTMLInputElement>) {
  return <input className={cn(base, "h-9", className)} {...rest} />;
}

export function Textarea({ className, autoGrow, minRows = 3, ...rest }: TextareaHTMLAttributes<HTMLTextAreaElement> & { autoGrow?: boolean; minRows?: number }) {
  const ref = useRef<HTMLTextAreaElement>(null);
  const value = rest.value;
  useEffect(() => {
    const el = ref.current;
    if (!autoGrow || !el) return;
    el.style.height = "auto";
    el.style.height = `${el.scrollHeight + 2}px`;
  }, [autoGrow, value]);
  return <textarea ref={ref} rows={minRows} className={cn(base, "py-2 leading-relaxed", className)} {...rest} />;
}

/** Add short items by typing and pressing Enter or comma. Backspace removes the last one. */
export function ChipInput({ value, onChange, placeholder }: { value: string[]; onChange: (v: string[]) => void; placeholder?: string }) {
  const [draft, setDraft] = useState("");
  const add = () => {
    const parts = draft.split(",").map((s) => s.trim()).filter(Boolean);
    if (!parts.length) return;
    onChange([...value, ...parts.filter((p) => !value.includes(p))]);
    setDraft("");
  };
  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault();
      add();
    } else if (e.key === "Backspace" && !draft && value.length) {
      onChange(value.slice(0, -1));
    }
  };
  return (
    <div className="flex min-h-9 flex-wrap items-center gap-1.5 rounded-lg border border-line2 bg-surface px-2 py-1.5 transition focus-within:border-accent focus-within:ring-2 focus-within:ring-accent/20">
      {value.map((v) => (
        <span key={v} className="inline-flex items-center gap-1 rounded-md bg-sunken py-0.5 pl-2 pr-1 text-sm text-ink">
          {v}
          <button type="button" aria-label={`Remove ${v}`} onClick={() => onChange(value.filter((x) => x !== v))} className="rounded p-0.5 text-ink3 hover:bg-line hover:text-ink">
            <X className="h-3 w-3" />
          </button>
        </span>
      ))}
      <input
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={onKey}
        onBlur={add}
        placeholder={value.length ? "" : placeholder}
        className="min-w-[8rem] flex-1 bg-transparent px-1 py-0.5 text-base outline-none placeholder:text-ink3"
      />
    </div>
  );
}

/** One item per line. Good for sentences, where commas are part of the text. */
export function LinesInput({ value, onChange, placeholder, minRows = 3 }: { value: string[]; onChange: (v: string[]) => void; placeholder?: string; minRows?: number }) {
  const [text, setText] = useState(value.join("\n"));
  const lastExternal = useRef(value.join("\n"));
  useEffect(() => {
    const incoming = value.join("\n");
    if (incoming !== lastExternal.current) {
      lastExternal.current = incoming;
      setText(incoming);
    }
  }, [value]);
  return (
    <Textarea
      minRows={minRows}
      autoGrow
      value={text}
      placeholder={placeholder}
      onChange={(e) => {
        setText(e.target.value);
        const next = e.target.value.split("\n").map((s) => s.trim()).filter(Boolean);
        lastExternal.current = next.join("\n");
        onChange(next);
      }}
    />
  );
}

export function Segmented<T extends string>({ value, onChange, options }: { value: T; onChange: (v: T) => void; options: { value: T; label: string }[] }) {
  return (
    <div role="radiogroup" className="inline-flex rounded-lg bg-sunken p-0.5">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          role="radio"
          aria-checked={value === o.value}
          onClick={() => onChange(o.value)}
          className={cn("rounded-md px-3 py-1 text-sm font-medium transition", value === o.value ? "bg-surface text-ink shadow-card" : "text-ink2 hover:text-ink")}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Checkbox({ checked, onChange, label, hint, disabled }: { checked: boolean; onChange: (v: boolean) => void; label: string; hint?: ReactNode; disabled?: boolean }) {
  return (
    <label className={cn("flex items-start gap-2.5", disabled ? "opacity-60" : "cursor-pointer")}>
      <input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} className="mt-0.5 h-4 w-4 rounded border-line2 accent-[rgb(var(--ink))]" />
      <span>
        <span className="block text-sm font-medium text-ink">{label}</span>
        {hint && <span className="block text-xs text-ink3">{hint}</span>}
      </span>
    </label>
  );
}
