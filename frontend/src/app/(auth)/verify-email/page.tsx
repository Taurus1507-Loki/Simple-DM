"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { useSession } from "@/components/session";
import { Alert, Spinner } from "@/components/ui";
import { post } from "@/lib/api";

function Verify() {
  const token = useSearchParams().get("token");
  const { refresh } = useSession();
  const [state, setState] = useState<"loading" | "ok" | "error">("loading");
  const [message, setMessage] = useState("");
  const started = useRef(false);

  useEffect(() => {
    if (started.current || !token) return;
    started.current = true;
    post("/api/v1/auth/verify-email", { token })
      .then(() => {
        setState("ok");
        void refresh();
      })
      .catch((e: Error) => {
        setState("error");
        setMessage(e.message);
      });
  }, [token, refresh]);

  if (token && state === "loading") return <Spinner label="Verifying your email" />;
  if (!token || state === "error")
    return (
      <Alert tone="error" title="Couldn't verify your email">
        {token ? message : "This link is missing its token."} You can request a new link from your dashboard.
      </Alert>
    );
  return (
    <div className="space-y-4">
      <Alert tone="success" title="Email verified">You can now connect your Instagram account.</Alert>
      <Link href="/app/onboarding" className="block rounded-lg bg-brand px-4 py-2 text-center text-sm font-medium text-white">Continue</Link>
    </div>
  );
}

export default function VerifyEmailPage() {
  return (
    <>
      <h1 className="mb-6 text-xl font-semibold">Email verification</h1>
      <Suspense fallback={<Spinner />}>
        <Verify />
      </Suspense>
    </>
  );
}
