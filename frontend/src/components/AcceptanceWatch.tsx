"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef } from "react";
import { useToast } from "@/components/ui/Toast";
import { displayName } from "@/lib/format";
import { useLeads } from "@/lib/hooks";
import { dueForReminder, isWaiting, markChecked, remindersOn } from "@/lib/waiting";

/**
 * Reminds you to check LinkedIn for accepted requests. It cannot see LinkedIn, so it only prompts: one grouped reminder
 * (not one per person), every 30 minutes on the first day, then less often. Works while Leadscope is open in a tab.
 */
export function AcceptanceWatch() {
  const router = useRouter();
  const toast = useToast();
  const { data: leads } = useLeads();
  const baseTitle = useRef("");
  const latest = useRef(leads);
  latest.current = leads;

  useEffect(() => {
    if (!baseTitle.current) baseTitle.current = document.title.replace(/^\(\d+\)\s/, "");
    const tick = () => {
      const all = latest.current ?? [];
      const waiting = all.filter(isWaiting);
      document.title = waiting.length && remindersOn() ? `(${waiting.length}) ${baseTitle.current}` : baseTitle.current;
      if (!remindersOn()) return;
      const due = dueForReminder(all);
      if (!due.length) return;
      markChecked(due.map((l) => l.id));
      const first = displayName(due[0]);
      const text = due.length === 1 ? `Has ${first} accepted your request?` : `Has ${first} or ${due.length - 1} other accept${due.length === 2 ? "s" : ""} your request?`;
      toast.success(`${text} Check LinkedIn.`, { label: "Check now", run: () => router.push("/today") });
      try {
        if ("Notification" in window && Notification.permission === "granted") {
          const n = new Notification("Leadscope", { body: `${text} Open LinkedIn, then tell Leadscope.`, tag: "leadscope-accept" });
          n.onclick = () => {
            window.focus();
            router.push("/today");
            n.close();
          };
        }
      } catch {
        /* notifications not available here */
      }
    };
    tick();
    const t = setInterval(tick, 30_000);
    const onVisible = () => document.visibilityState === "visible" && tick();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      clearInterval(t);
      document.removeEventListener("visibilitychange", onVisible);
      document.title = baseTitle.current;
    };
  }, [router, toast]);

  return null;
}
