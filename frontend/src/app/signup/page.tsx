"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { useAuthStatus } from "@/components/AuthGate";
import { AuthLayout } from "@/components/AuthLayout";
import { Banner } from "@/components/ui/Misc";
import { Button } from "@/components/ui/Button";
import { Field, Input } from "@/components/ui/Fields";
import { api } from "@/lib/api";
import { afterAuth } from "@/lib/auth";
import { cn } from "@/lib/format";

function strength(pw: string): { label: string; level: number } {
  if (!pw) return { label: "", level: 0 };
  let score = 0;
  if (pw.length >= 8) score++;
  if (pw.length >= 12) score++;
  if (/[a-z]/.test(pw) && /[A-Z0-9]/.test(pw)) score++;
  if (/[^A-Za-z0-9]/.test(pw) || pw.length >= 16) score++;
  return { label: ["Too short", "Okay", "Good", "Strong", "Strong"][pw.length < 8 ? 0 : score], level: pw.length < 8 ? 0 : Math.min(score, 4) };
}

export default function SignupPage() {
  const router = useRouter();
  const { data: status } = useAuthStatus();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const s = strength(password);

  useEffect(() => {
    if (status?.authenticated) router.replace("/");
  }, [status, router]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.post("/auth/signup", { name, email, password, setup_code: code });
      await afterAuth();
      router.replace("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the account.");
      setBusy(false);
    }
  };

  const closed = status && !status.signup_open;
  return (
    <AuthLayout
      title={status?.first_user ? "Set up your workspace" : "Create your account"}
      subtitle="It takes about two minutes. No card needed."
      footer={
        <>
          Already have an account?{" "}
          <Link href="/login" className="font-medium text-ink underline underline-offset-2">
            Log in
          </Link>
        </>
      }
    >
      {closed ? (
        <Banner tone="warn">Sign-ups are closed on this server.</Banner>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          {status?.needs_setup_code && (
            <Banner tone="info">
              This server already holds leads from before accounts existed. To claim them, enter the setup password below. It is the value of
              <b> APP_PASSWORD </b> saved on your server (on Render: your service, Environment tab). It is not the password you are choosing for your account.
            </Banner>
          )}
          <Field label="Your name">
            <Input autoFocus autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} placeholder="Hamza Ali" />
          </Field>
          <Field label="Work email">
            <Input type="email" autoComplete="email" inputMode="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@company.com" />
          </Field>
          <Field label="Password" hint="At least 8 characters.">
            <Input type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
            {password && (
              <span className="mt-2 flex items-center gap-2" aria-live="polite">
                <span className="flex flex-1 gap-1" aria-hidden>
                  {[1, 2, 3, 4].map((i) => (
                    <i key={i} className={cn("h-1 flex-1 rounded-full transition", s.level >= i ? (s.level <= 1 ? "bg-amber-400" : "bg-emerald-500") : "bg-line")} />
                  ))}
                </span>
                <span className="text-xs text-ink3">{s.label}</span>
              </span>
            )}
          </Field>
          {status?.needs_setup_code && (
            <Field label="Setup password (APP_PASSWORD from your server)" hint="Shown as you type so you can check it. Pasting with extra spaces is fine.">
              <Input
                type="text"
                name="server-setup-code"
                autoComplete="off"
                autoCapitalize="off"
                autoCorrect="off"
                spellCheck={false}
                data-1p-ignore
                data-lpignore="true"
                value={code}
                onChange={(e) => setCode(e.target.value)}
                placeholder="Paste it from Render"
              />
            </Field>
          )}
          {error && (
            <p role="alert" className="text-sm text-bad">
              {error}
            </p>
          )}
          <Button type="submit" variant="primary" loading={busy} disabled={!email || password.length < 8 || (!!status?.needs_setup_code && !code)} className="h-10 w-full">
            Create account
          </Button>
        </form>
      )}
    </AuthLayout>
  );
}
