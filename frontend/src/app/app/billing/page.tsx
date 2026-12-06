"use client";

import { useState } from "react";
import { PricingTable } from "@/components/pricing-table";
import { Alert, Badge, Button, Card, Modal, PageHeader, Progress, Spinner } from "@/components/ui";
import { api, post } from "@/lib/api";
import { formatDate, formatINR, formatNumber } from "@/lib/format";
import type { Plan, Usage } from "@/lib/types";
import { useApi } from "@/lib/use-api";

type Billing = {
  plan: Plan;
  effective_plan: Plan;
  status: string;
  billing_interval: string;
  current_period_start: string;
  current_period_end: string;
  cancel_at_period_end: boolean;
  pending_plan: string | null;
  payments_mode: string;
  payments: { id: string; amount_paise: number; status: string; plan_code: string | null; invoice_number: string | null; paid_at: string | null; failure_reason: string | null; created_at: string }[];
};

type Invoice = { invoice_number: string; issued_at: string; workspace: string; billed_to: string; plan_code: string; amount_paise: number; provider_payment_id: string; seller: string; tax_note: string };

export default function BillingPage() {
  const { data: b, error, loading, reload } = useApi<Billing>("/api/v1/billing");
  const { data: usage } = useApi<Usage>("/api/v1/usage");
  const [busyPlan, setBusyPlan] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [canceling, setCanceling] = useState(false);
  const [invoice, setInvoice] = useState<Invoice | null>(null);

  const choose = async (code: string, interval: "monthly" | "yearly") => {
    setBusyPlan(code);
    setActionError(null);
    try {
      const r = await post<{ checkout_url: string | null }>("/api/v1/billing/checkout", { plan_code: code, interval });
      if (r.checkout_url) window.location.href = r.checkout_url;
      else setActionError("Checkout is not available right now.");
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Checkout failed");
      setBusyPlan(null);
    }
  };

  const cancel = async () => {
    setCanceling(true);
    try {
      await post("/api/v1/billing/cancel");
      await reload();
      setConfirmCancel(false);
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Cancellation failed");
    } finally {
      setCanceling(false);
    }
  };

  if (loading && !b) return <Spinner />;
  if (error || !b) return <Alert tone="error">{error}</Alert>;
  const isPaid = b.plan.price_monthly_paise > 0;

  return (
    <>
      <PageHeader title="Billing" description="Your plan, usage and payment history." />
      <div className="space-y-6">
        {b.payments_mode === "mock" && (
          <Alert tone="info" title="Test billing mode">Payments are simulated. No real money is charged until Razorpay live keys are configured.</Alert>
        )}
        {actionError && <Alert tone="error" onClose={() => setActionError(null)}>{actionError}</Alert>}
        {b.status === "past_due" && <Alert tone="error" title="Payment failed">We couldn&apos;t renew your subscription. Update your payment method in the Razorpay link sent to your email to keep your plan.</Alert>}
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <div className="flex items-center gap-2">
              <h2 className="text-lg font-semibold">{b.plan.name} plan</h2>
              <Badge tone={b.status === "active" ? "green" : b.status === "past_due" ? "red" : "gray"}>{b.status.replace("_", " ")}</Badge>
            </div>
            <p className="mt-1 text-sm text-muted">
              {isPaid ? `${formatINR(b.billing_interval === "yearly" ? b.plan.price_yearly_paise : b.plan.price_monthly_paise)} / ${b.billing_interval === "yearly" ? "year" : "month"} + taxes` : "Free forever"}
            </p>
            <p className="mt-3 text-sm">
              {b.cancel_at_period_end || b.status === "canceled"
                ? `Access to ${b.plan.name} ends on ${formatDate(b.current_period_end)}. You'll then move to Free.`
                : `Current period: ${formatDate(b.current_period_start)} – ${formatDate(b.current_period_end)}`}
            </p>
            {b.pending_plan && <p className="mt-2 text-xs text-muted">Checkout started for {b.pending_plan}. It activates once payment is confirmed.</p>}
            {isPaid && !b.cancel_at_period_end && b.status !== "canceled" && (
              <Button variant="ghost" className="mt-4 px-0 text-red-600" onClick={() => setConfirmCancel(true)}>Cancel subscription</Button>
            )}
          </Card>
          {usage && (
            <Card>
              <h2 className="text-lg font-semibold">This month</h2>
              <div className="mt-3 space-y-1 text-sm">
                <div className="flex justify-between"><span>DMs used</span><span className="tabular-nums">{formatNumber(usage.dm_used + usage.dm_reserved)} / {formatNumber(usage.dm_limit)}</span></div>
                <Progress value={usage.percent} />
                <p className="pt-1 text-xs text-muted">Resets {formatDate(usage.period_end)}. {usage.dm_blocked > 0 && `${usage.dm_blocked} comments skipped because the limit was reached.`}</p>
              </div>
            </Card>
          )}
        </div>

        <div>
          <h2 className="mb-4 text-lg font-semibold">Change plan</h2>
          <PricingTable onChoose={choose} currentPlan={b.status === "active" && !b.cancel_at_period_end ? b.plan.code : undefined} busyPlan={busyPlan} />
          <p className="mt-3 text-xs text-muted">Upgrades start a new billing period immediately. When moving to a smaller plan, extra automations are paused (never deleted).</p>
        </div>

        <Card>
          <h2 className="mb-3 font-semibold">Payment history</h2>
          {b.payments.length === 0 ? (
            <p className="text-sm text-muted">No payments yet.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-xs uppercase text-muted">
                  <tr><th className="py-2">Date</th><th>Plan</th><th>Amount</th><th>Status</th><th>Invoice</th></tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {b.payments.map((p) => (
                    <tr key={p.id}>
                      <td className="py-2">{formatDate(p.paid_at ?? p.created_at)}</td>
                      <td className="capitalize">{p.plan_code}</td>
                      <td className="tabular-nums">{formatINR(p.amount_paise)}</td>
                      <td><Badge tone={p.status === "captured" ? "green" : "red"}>{p.status === "captured" ? "Paid" : p.status}</Badge>{p.failure_reason && <span className="ml-2 text-xs text-muted">{p.failure_reason}</span>}</td>
                      <td>{p.invoice_number ? <button className="text-brand underline" onClick={async () => setInvoice(await api<Invoice>(`/api/v1/billing/invoices/${p.id}`))}>{p.invoice_number}</button> : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>

      <Modal open={confirmCancel} onClose={() => setConfirmCancel(false)} title="Cancel subscription?">
        <p className="text-sm">You&apos;ll keep {b.plan.name} until {formatDate(b.current_period_end)}, then move to the Free plan. Extra automations will be paused, not deleted.</p>
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setConfirmCancel(false)}>Keep plan</Button>
          <Button variant="danger" loading={canceling} onClick={cancel}>Cancel subscription</Button>
        </div>
      </Modal>

      <Modal open={!!invoice} onClose={() => setInvoice(null)} title={`Invoice ${invoice?.invoice_number ?? ""}`}>
        {invoice && (
          <div className="space-y-2 text-sm">
            <p><b>{invoice.seller}</b></p>
            <p>Billed to: {invoice.billed_to} ({invoice.workspace})</p>
            <p>Date: {formatDate(invoice.issued_at)}</p>
            <p>Plan: <span className="capitalize">{invoice.plan_code}</span></p>
            <p>Amount: <b>{formatINR(invoice.amount_paise)}</b></p>
            <p className="text-xs text-muted">Payment reference: {invoice.provider_payment_id}</p>
            <p className="text-xs text-amber-700">{invoice.tax_note}</p>
            <div className="flex justify-end pt-2"><Button variant="secondary" onClick={() => window.print()}>Print</Button></div>
          </div>
        )}
      </Modal>
    </>
  );
}
