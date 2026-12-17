"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { useAuthStatus } from "@/components/AuthGate";
import { AuthLayout } from "@/components/AuthLayout";
import { Button } from "@/components/ui/Button";
import { Field, Input } from "@/components/ui/Fields";
import { api } from "@/lib/api";
import { afterAuth } from "@/lib/auth";

export default function LoginPage() {
  const router = useRouter();
  const { data: status } = useAuthStatus();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (status?.authenticated) router.replace("/");
  }, [status, router]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.post("/auth/login", { email, password });
      await afterAuth();
      router.replace("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not log in.");
      setBusy(false);
    }
  };

  return (
    <AuthLayout
      title="Welcome back"
      subtitle="Log in to pick up where you left off."
      footer={
        status?.signup_open ? (
          <>
            New here?{" "}
            <Link href="/signup" className="font-medium text-ink underline underline-offset-2">
              Create an account
            </Link>
          </>
        ) : (
          "Sign-ups are closed."
        )
      }
    >
      <form onSubmit={submit} className="space-y-4">
        {status?.first_user && (
          <div className="rounded-xl border border-line bg-sunken p-3 text-sm text-ink2">
            No account exists on this server yet, so there is nothing to log in to.{" "}
            <Link href="/signup" className="font-medium text-ink underline underline-offset-2">
              Create the first account
            </Link>
            .
          </div>
        )}
        <Field label="Email">
          <Input type="email" autoFocus autoComplete="email" inputMode="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@company.com" />
        </Field>
        <Field label="Password" error={error}>
          <Input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <Button type="submit" variant="primary" loading={busy} disabled={!email || !password} className="h-10 w-full">
          Log in
        </Button>
      </form>
    </AuthLayout>
  );
}
