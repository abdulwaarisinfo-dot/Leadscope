"use client";

import { AlertTriangle, ArrowRight, Eraser, HelpCircle, Lightbulb, MessageSquareQuote, Send } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import useSWR from "swr";
import { Button } from "@/components/ui/Button";
import { Textarea } from "@/components/ui/Fields";
import { Banner, CopyButton, Kbd, Skeleton } from "@/components/ui/Misc";
import { useToast } from "@/components/ui/Toast";
import { api, fetcher } from "@/lib/api";
import { cn } from "@/lib/format";
import { refreshLeadViews, useSettings } from "@/lib/hooks";
import type { ChatMessage, CoachAdvice } from "@/lib/types";

type Kind = "client_reply" | "question";

export function CoachPanel({ id, firstName, contacted = true }: { id: number; firstName: string; contacted?: boolean }) {
  const toast = useToast();
  const { data: settings } = useSettings();
  const key = `/leads/${id}/coach`;
  const { data: messages, mutate, isLoading } = useSWR<ChatMessage[]>(key, fetcher);
  // Before anything was sent they cannot have written back, so start on "Ask anything".
  const [kind, setKind] = useState<Kind>(contacted ? "client_reply" : "question");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [confirmClear, setConfirmClear] = useState(false);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages?.length, busy]);

  const ready = settings?.llm_configured;

  const send = async () => {
    const message = text.trim();
    if (message.length < 2 || busy) return;
    setBusy(true);
    setError("");
    try {
      const next = await api.post<ChatMessage[]>(key, { message, kind });
      await mutate(next, false);
      setText("");
      await refreshLeadViews();
    } catch (e) {
      setError(e instanceof Error ? e.message : "The coach could not answer.");
    } finally {
      setBusy(false);
    }
  };

  const clear = async () => {
    try {
      await api.del(key);
      await mutate([], false);
      setConfirmClear(false);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not clear.");
    }
  };

  const empty = !isLoading && (messages?.length ?? 0) === 0;

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex-1 space-y-5 overflow-y-auto px-5 py-5">
        {settings && !ready && (
          <Banner tone="warn" action={<Link href="/settings" className="shrink-0 font-medium underline underline-offset-2">Add AI key</Link>}>
            The coach needs your AI key.
          </Banner>
        )}
        {isLoading && <Skeleton className="h-24 w-full rounded-2xl" />}
        {empty && (
          <div className="rounded-2xl border border-dashed border-line2 px-5 py-8 text-center">
            <div className="mx-auto mb-3 flex h-10 w-10 items-center justify-center rounded-xl bg-sunken text-ink2">
              <MessageSquareQuote className="h-5 w-5" aria-hidden />
            </div>
            <h3 className="text-[15px] font-semibold text-ink">Paste what {firstName} wrote back</h3>
            <p className="mx-auto mt-1 max-w-sm text-sm text-ink2">I tell you what they mean and give you the exact message to send. You can also ask me anything: price, objections, a proposal, how to run the call. I remember the whole chat.</p>
          </div>
        )}
        {messages?.map((m) => (m.role === "user" ? <UserBubble key={m.id} m={m} firstName={firstName} /> : <Advice key={m.id} data={m.data} fallback={m.content} />))}
        {busy && (
          <div className="flex items-center gap-2 text-sm text-ink2" role="status">
            <span className="inline-flex gap-1" aria-hidden>
              <i className="h-1.5 w-1.5 animate-pulse rounded-full bg-ink3" />
              <i className="h-1.5 w-1.5 animate-pulse rounded-full bg-ink3 [animation-delay:150ms]" />
              <i className="h-1.5 w-1.5 animate-pulse rounded-full bg-ink3 [animation-delay:300ms]" />
            </span>
            Thinking…
          </div>
        )}
        <div ref={end} />
      </div>

      <div className="border-t border-line bg-surface px-5 pb-4 pt-3">
        {error && (
          <div role="alert" className="mb-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-900 ring-1 ring-inset ring-red-200">
            {error}
          </div>
        )}
        <div className="mb-2 flex items-center justify-between">
          <div className="inline-flex rounded-lg bg-sunken p-0.5 text-sm" role="tablist" aria-label="What are you sending">
            {([["client_reply", `${firstName} wrote`], ["question", "Ask anything"]] as const).map(([k, label]) => (
              <button key={k} role="tab" aria-selected={kind === k} onClick={() => setKind(k)} className={cn("rounded-md px-2.5 py-1 font-medium transition", kind === k ? "bg-surface text-ink shadow-sm" : "text-ink2 hover:text-ink")}>
                {label}
              </button>
            ))}
          </div>
          {(messages?.length ?? 0) > 0 &&
            (confirmClear ? (
              <span className="flex items-center gap-1 text-xs text-ink2">
                Clear this chat?
                <Button size="sm" variant="danger" onClick={clear}>Clear</Button>
                <Button size="sm" variant="ghost" onClick={() => setConfirmClear(false)}>Keep</Button>
              </span>
            ) : (
              <Button size="sm" variant="ghost" icon={<Eraser className="h-3.5 w-3.5" />} onClick={() => setConfirmClear(true)} className="text-ink3">
                Clear
              </Button>
            ))}
        </div>
        <Textarea
          autoGrow
          minRows={3}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => (e.metaKey || e.ctrlKey) && e.key === "Enter" && send()}
          placeholder={kind === "client_reply" ? `Paste ${firstName}'s message here…` : "Ask anything. For example: they want a discount, what do I say? Or: should I even keep chasing this one?"}
          className="max-h-48 overflow-y-auto"
          aria-label={kind === "client_reply" ? "Their message" : "Your question"}
        />
        <div className="mt-2 flex items-center justify-between">
          <span className="hidden items-center gap-1 text-xs text-ink3 sm:flex">
            <Kbd>⌘</Kbd>
            <Kbd>↵</Kbd> to send
          </span>
          <Button variant="primary" onClick={send} loading={busy} disabled={text.trim().length < 2 || !ready} icon={!busy ? <Send className="h-4 w-4" /> : undefined} className="ml-auto">
            {kind === "client_reply" ? "What should I say?" : "Ask"}
          </Button>
        </div>
      </div>
    </div>
  );
}

function UserBubble({ m, firstName }: { m: ChatMessage; firstName: string }) {
  const theirs = m.kind === "client_reply";
  return (
    <div className={cn("flex", theirs ? "justify-start" : "justify-end")}>
      <div className={cn("max-w-[88%] rounded-2xl px-3.5 py-2.5", theirs ? "rounded-tl-md bg-sunken" : "rounded-tr-md bg-ink text-white")}>
        <p className={cn("mb-0.5 text-[11px] font-semibold uppercase tracking-wider", theirs ? "text-ink3" : "text-white/60")}>{theirs ? `${firstName} wrote` : "You asked"}</p>
        <p className="whitespace-pre-line text-sm leading-relaxed">{m.content}</p>
      </div>
    </div>
  );
}

function Advice({ data, fallback }: { data: CoachAdvice | null; fallback: string }) {
  const d: CoachAdvice = data ?? { read: "", answer: fallback, reply: "", ask_them: [], pricing: "", next_step: "", watch_out: [] };
  return (
    <article className="space-y-3 rounded-2xl border border-line bg-surface p-4 shadow-card">
      {d.read && (
        <Block icon={<Lightbulb className="h-3.5 w-3.5" />} title="What they mean">
          <p className="text-sm leading-relaxed text-ink">{d.read}</p>
        </Block>
      )}
      {d.answer &&
        (d.read ? (
          <Block title="Answer">
            <p className="whitespace-pre-line text-sm leading-relaxed text-ink">{d.answer}</p>
          </Block>
        ) : (
          <p className="whitespace-pre-line text-sm leading-relaxed text-ink">{d.answer}</p>
        ))}
      {d.reply && (
        <div className="rounded-xl bg-accent/[0.06] p-3 ring-1 ring-inset ring-accent/20">
          <div className="mb-1 flex items-center justify-between">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-accent">Say this</span>
            <CopyButton text={d.reply} />
          </div>
          <p className="whitespace-pre-line text-sm leading-relaxed text-ink">{d.reply}</p>
        </div>
      )}
      {d.ask_them.length > 0 && (
        <Block icon={<HelpCircle className="h-3.5 w-3.5" />} title="Ask them">
          <ul className="space-y-1.5">
            {d.ask_them.map((q) => (
              <li key={q} className="flex items-start justify-between gap-2 text-sm leading-relaxed text-ink">
                <span>{q}</span>
                <CopyButton text={q} />
              </li>
            ))}
          </ul>
        </Block>
      )}
      {d.pricing && (
        <Block title="On price">
          <p className="text-sm leading-relaxed text-ink">{d.pricing}</p>
        </Block>
      )}
      {d.next_step && (
        <Block icon={<ArrowRight className="h-3.5 w-3.5" />} title="Next step">
          <p className="text-sm leading-relaxed text-ink">{d.next_step}</p>
        </Block>
      )}
      {d.watch_out.length > 0 && (
        <Block icon={<AlertTriangle className="h-3.5 w-3.5 text-amber-600" />} title="Watch out">
          <ul className="space-y-1">
            {d.watch_out.map((w) => (
              <li key={w} className="text-sm leading-relaxed text-ink2">{w}</li>
            ))}
          </ul>
        </Block>
      )}
    </article>
  );
}

function Block({ title, icon, children }: { title: string; icon?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section>
      <h4 className="mb-1 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-ink3">
        {icon}
        {title}
      </h4>
      {children}
    </section>
  );
}
