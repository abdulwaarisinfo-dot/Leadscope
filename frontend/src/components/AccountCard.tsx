"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Field, Input } from "@/components/ui/Fields";
import { useToast } from "@/components/ui/Toast";
import { api } from "@/lib/api";
import { useAuthStatus } from "./AuthGate";

/** Email, change password, delete account. Lives at the bottom of Settings. */
export function AccountCard() {
  const toast = useToast();
  const { data: status } = useAuthStatus();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [delPassword, setDelPassword] = useState("");
  const [delError, setDelError] = useState("");

  const changePassword = async () => {
    setBusy(true);
    setError("");
    try {
      await api.put("/auth/password", { current_password: current, new_password: next });
      setCurrent("");
      setNext("");
      toast.success("Password changed.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not change the password.");
    } finally {
      setBusy(false);
    }
  };

  const confirmDelete = async () => {
    setDelError("");
    try {
      const res = await fetch("/api/auth/account", { method: "DELETE", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password: delPassword }), credentials: "same-origin" });
      if (res.status === 204) {
        window.location.href = "/signup";
        return;
      }
      const body = await res.json().catch(() => null);
      setDelError(typeof body?.detail === "string" ? body.detail : "Could not delete the account.");
    } catch {
      setDelError("Cannot reach the server.");
    }
  };

  return (
    <section className="rounded-2xl border border-line bg-surface p-5 shadow-card">
      <h2 className="text-[15px] font-semibold text-ink">Account</h2>
      <p className="mt-0.5 text-sm text-ink2">{status?.user ? `Signed in as ${status.user.email}.` : ""}</p>

      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <Field label="Current password">
          <Input type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />
        </Field>
        <Field label="New password" hint="At least 8 characters." error={error}>
          <Input type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} />
        </Field>
      </div>
      <Button className="mt-3" onClick={changePassword} loading={busy} disabled={!current || next.length < 8}>
        Change password
      </Button>

      <div className="mt-6 border-t border-line pt-4">
        {!deleting ? (
          <Button variant="danger" onClick={() => setDeleting(true)}>
            Delete my account
          </Button>
        ) : (
          <div className="space-y-3">
            <p className="text-sm text-ink2">This permanently deletes your profile, leads, messages and settings. It cannot be undone. Export your leads first if you need them.</p>
            <Field label="Enter your password to confirm" error={delError}>
              <Input type="password" autoComplete="current-password" value={delPassword} onChange={(e) => setDelPassword(e.target.value)} />
            </Field>
            <div className="flex gap-2">
              <Button variant="danger" onClick={confirmDelete} disabled={!delPassword}>
                Delete everything
              </Button>
              <Button variant="ghost" onClick={() => setDeleting(false)}>
                Cancel
              </Button>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
