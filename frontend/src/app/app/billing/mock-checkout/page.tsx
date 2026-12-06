"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Alert, Badge, Button, Card, Spinner } from "@/components/ui";
import { post } from "@/lib/api";

function MockCheckout() {
  const subscriptionId = useSearchParams().get("subscription_id") ?? "";
  const router = useRouter();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const complete = async (outcome: "success" | "failure") => {
    setBusy(outcome);
    setError(null);
    try {
      await post("/api/v1/billing/mock/complete", { subscription_id: subscriptionId, outcome });
      router.push("/app/billing");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Mock checkout failed");
      setBusy(null);
    }
  };

  return (
    <Card className="mx-auto max-w-md space-y-4">
      <div className="flex items-center gap-2">
        <h1 className="text-lg font-semibold">Test checkout</h1>
        <Badge tone="blue">Mock payment provider</Badge>
      </div>
      <p className="text-sm text-muted">
        This page stands in for Razorpay during development. Choosing an outcome sends a <b>signed</b> Razorpay-style webhook
        through the same verification and subscription code used in production. No money moves.
      </p>
      <p className="text-xs text-muted">Subscription: {subscriptionId}</p>
      {error && <Alert tone="error">{error}</Alert>}
      <div className="flex gap-2">
        <Button className="flex-1" loading={busy === "success"} disabled={!subscriptionId} onClick={() => complete("success")}>Simulate successful payment</Button>
        <Button className="flex-1" variant="secondary" loading={busy === "failure"} disabled={!subscriptionId} onClick={() => complete("failure")}>Simulate failure</Button>
      </div>
    </Card>
  );
}

export default function MockCheckoutPage() {
  return (
    <Suspense fallback={<Spinner />}>
      <MockCheckout />
    </Suspense>
  );
}
