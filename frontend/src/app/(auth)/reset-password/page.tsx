"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Alert, Button, Field, Input, Spinner } from "@/components/ui";
import { post } from "@/lib/api";

function ResetForm() {
  const token = useSearchParams().get("token") ?? "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (password.length < 10) return setError("Use at least 10 characters");
    if (password !== confirm) return setError("Passwords don't match");
    setBusy(true);
    setError(null);
    try {
      await post("/api/v1/auth/reset-password", { token, password });
      setDone(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reset failed");
    } finally {
      setBusy(false);
    }
  };

  if (done)
    return (
      <div className="space-y-4">
        <Alert tone="success">Password updated. For your security, you&apos;ve been signed out everywhere.</Alert>
        <Link href="/login" className="block rounded-lg bg-brand px-4 py-2 text-center text-sm font-medium text-white">Log in</Link>
      </div>
    );
  return (
    <form onSubmit={submit} className="space-y-4">
      {!token && <Alert tone="error">This reset link is incomplete. Request a new one.</Alert>}
      {error && <Alert tone="error">{error}</Alert>}
      <Field label="New password" htmlFor="pw" hint="At least 10 characters">
        <Input id="pw" type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
      </Field>
      <Field label="Confirm password" htmlFor="pw2">
        <Input id="pw2" type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} />
      </Field>
      <Button type="submit" className="w-full" loading={busy} disabled={!token}>Update password</Button>
    </form>
  );
}

export default function ResetPasswordPage() {
  return (
    <>
      <h1 className="mb-6 text-xl font-semibold">Choose a new password</h1>
      <Suspense fallback={<Spinner />}>
        <ResetForm />
      </Suspense>
    </>
  );
}
