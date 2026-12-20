"use client";

import { Loader2 } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/format";

type Variant = "primary" | "secondary" | "ghost" | "danger";

const VARIANTS: Record<Variant, string> = {
  primary: "bg-ink text-white hover:bg-ink/90 shadow-card disabled:bg-ink/40",
  secondary: "bg-surface text-ink border border-line2 hover:bg-sunken shadow-card disabled:text-ink3 disabled:hover:bg-surface",
  ghost: "text-ink2 hover:bg-sunken hover:text-ink disabled:text-ink3 disabled:hover:bg-transparent",
  danger: "bg-surface text-bad border border-red-200 hover:bg-red-50 disabled:text-ink3",
};

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: "sm" | "md";
  loading?: boolean;
  icon?: ReactNode;
}

// `icon` is still accepted so existing call sites compile, but buttons are text-only: it is never drawn.
export function Button({ variant = "secondary", size = "md", loading, icon: _icon, children, className, disabled, type = "button", ...rest }: Props) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      className={cn(
        "inline-flex select-none items-center justify-center gap-2 whitespace-nowrap rounded-lg font-medium transition active:scale-[0.98] disabled:active:scale-100",
        size === "sm" ? "h-8 px-3 text-sm" : "h-9 px-3.5 text-sm",
        VARIANTS[variant],
        className,
      )}
      {...rest}
    >
      {loading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : null}
      {children}
    </button>
  );
}

export function IconButton({ label, children, className, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { label: string }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      className={cn("inline-flex h-8 w-8 items-center justify-center rounded-lg text-ink2 transition hover:bg-sunken hover:text-ink", className)}
      {...rest}
    >
      {children}
    </button>
  );
}
