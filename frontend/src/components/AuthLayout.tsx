import { CheckCircle2 } from "lucide-react";
import type { ReactNode } from "react";
import { Logo } from "@/components/Shell";

const POINTS = [
  "Paste a profile or a link. Get a fit score with the reasons behind it.",
  "Personal messages in your voice, from your own template.",
  "A reply coach that tells you what they mean and what to say next.",
];

/** Split screen for sign in and sign up: a calm form on the right, the promise on the left. */
export function AuthLayout({ title, subtitle, children, footer }: { title: string; subtitle: string; children: ReactNode; footer: ReactNode }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-[1fr_minmax(420px,520px)]">
      <aside className="relative hidden flex-col justify-between overflow-hidden bg-ink p-12 text-white lg:flex">
        <div className="invert-0 [&_span]:text-white [&_span:first-child]:bg-white [&_span:first-child]:text-ink">
          <Logo />
        </div>
        <div className="max-w-md">
          <h2 className="text-[34px] font-semibold leading-[1.1] tracking-tight">Know who to contact, and exactly what to say.</h2>
          <ul className="mt-8 space-y-4">
            {POINTS.map((p) => (
              <li key={p} className="flex items-start gap-3 text-[15px] leading-relaxed text-white/75">
                <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-white/90" aria-hidden />
                {p}
              </li>
            ))}
          </ul>
        </div>
        <p className="text-xs text-white/40">Your leads and messages stay private to your account.</p>
        <div className="pointer-events-none absolute -right-32 -top-32 h-96 w-96 rounded-full bg-accent/30 blur-3xl" aria-hidden />
      </aside>

      <main className="flex items-center justify-center px-5 py-10">
        <div className="w-full max-w-sm animate-rise">
          <div className="mb-8 lg:hidden">
            <Logo />
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink">{title}</h1>
          <p className="mt-1.5 text-sm text-ink2">{subtitle}</p>
          <div className="mt-7">{children}</div>
          <p className="mt-6 text-center text-sm text-ink2">{footer}</p>
        </div>
      </main>
    </div>
  );
}
