"use client";

import Link from "next/link";
import { useState } from "react";
import { Alert, Button, Field, Input } from "@/components/ui";
import { post } from "@/lib/api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [devUrl, setDevUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await post<{ dev_reset_url: string | null }>("/api/v1/auth/forgot-password", { email });
      setSent(true);
      setDevUrl(res.dev_reset_url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <h1 className="text-xl font-semibold">Reset your password</h1>
      {sent ? (
        <div className="mt-6 space-y-3">
          <Alert tone="success">If an account exists for {email}, we&apos;ve emailed a reset link. It expires in 1 hour.</Alert>
          {devUrl && (
            <Alert tone="info" title="Development mode">
              Email is printed to the API console. <a href={devUrl} className="underline">Open reset link</a>
            </Alert>
          )}
        </div>
      ) : (
        <form onSubmit={submit} className="mt-6 space-y-4">
          {error && <Alert tone="error">{error}</Alert>}
          <Field label="Email" htmlFor="email">
            <Input id="email" type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
          </Field>
          <Button type="submit" className="w-full" loading={busy}>Send reset link</Button>
        </form>
      )}
      <p className="mt-6 text-center text-sm"><Link href="/login" className="text-brand hover:underline">Back to log in</Link></p>
    </>
  );
}
