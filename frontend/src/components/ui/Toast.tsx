"use client";

import { AlertCircle, CheckCircle2 } from "lucide-react";
import { createContext, useCallback, useContext, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { cn } from "@/lib/format";

interface ToastItem {
  id: number;
  message: string;
  tone: "success" | "error";
  action?: { label: string; run: () => void };
}

interface Ctx {
  success: (message: string, action?: ToastItem["action"]) => void;
  error: (message: string) => void;
}

const ToastContext = createContext<Ctx | null>(null);
let nextId = 1;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const push = useCallback((item: Omit<ToastItem, "id">, ms: number) => {
    const id = nextId++;
    setItems((cur) => [...cur.slice(-2), { ...item, id }]);
    setTimeout(() => setItems((cur) => cur.filter((t) => t.id !== id)), ms);
  }, []);
  const api = useMemo<Ctx>(
    () => ({
      success: (message, action) => push({ message, tone: "success", action }, action ? 6000 : 3200),
      error: (message) => push({ message, tone: "error" }, 6000),
    }),
    [push],
  );
  return (
    <ToastContext.Provider value={api}>
      {children}
      <div className="pointer-events-none fixed inset-x-0 bottom-4 z-[60] flex flex-col items-center gap-2 px-4" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} role="status" className={cn("pointer-events-auto flex max-w-md items-center gap-2.5 rounded-xl bg-ink px-3.5 py-2.5 text-sm text-white shadow-pop animate-rise")}>
            {t.tone === "success" ? <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" /> : <AlertCircle className="h-4 w-4 shrink-0 text-red-400" />}
            <span>{t.message}</span>
            {t.action && (
              <button className="ml-1 font-medium text-white/90 underline underline-offset-2 hover:text-white" onClick={() => { t.action?.run(); setItems((c) => c.filter((x) => x.id !== t.id)); }}>
                {t.action.label}
              </button>
            )}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): Ctx {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used inside ToastProvider");
  return ctx;
}
