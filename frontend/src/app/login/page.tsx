"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Logo } from "@/components/Shell";
import { Button } from "@/components/ui/Button";
import { Field, Input } from "@/components/ui/Fields";
import { api } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.get<{ required: boolean; authenticated: boolean }>("/auth/status").then((s) => {
      if (!s.required || s.authenticated) router.replace("/");
    }).catch(() => {});
  }, [router]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.post("/auth/login", { password });
      router.replace("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not sign in.");
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center px-4">
      <form onSubmit={submit} className="w-full max-w-sm animate-rise rounded-2xl border border-line bg-surface p-7 shadow-card">
        <Logo />
        <h1 className="mt-6 text-lg font-semibold text-ink">Welcome back</h1>
        <p className="mt-1 text-sm text-ink2">Enter your password to open your workspace.</p>
        <Field label="Password" error={error} className="mt-5">
          <Input type="password" autoFocus autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <Button type="submit" variant="primary" loading={busy} disabled={!password} className="mt-5 w-full">
          Sign in
        </Button>
      </form>
    </div>
  );
}
