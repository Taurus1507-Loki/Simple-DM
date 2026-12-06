import type { Metadata } from "next";
import { PricingTable } from "@/components/pricing-table";

export const metadata: Metadata = { title: "Pricing" };

const faqs = [
  ["What counts as a DM?", "Each private reply that Instagram accepts uses one credit. If a DM fails, the credit is returned."],
  ["What happens when I reach my limit?", "New comments are still logged, but no DMs are sent until your next cycle or an upgrade. We never charge overage automatically."],
  ["Can I cancel anytime?", "Yes. You keep your paid plan until the end of the period you paid for, then move to Free. Your automations are kept (extra ones are paused, never deleted)."],
  ["Are taxes included?", "Prices are shown before applicable taxes. The final amount, including taxes, is shown at checkout before you pay."],
];

export default function PricingPage() {
  return (
    <div className="mx-auto max-w-6xl px-4 py-16">
      <h1 className="text-center text-3xl font-semibold tracking-tight">Pricing that grows with you</h1>
      <p className="mt-2 text-center text-zinc-600">Every plan includes keyword triggers, custom DMs, public replies and activity logs.</p>
      <div className="mt-10">
        <PricingTable />
      </div>
      <div className="mx-auto mt-16 max-w-3xl">
        <h2 className="text-xl font-semibold">Questions</h2>
        <dl className="mt-4 divide-y divide-border rounded-xl border border-border bg-white">
          {faqs.map(([q, a]) => (
            <div key={q} className="p-5">
              <dt className="font-medium">{q}</dt>
              <dd className="mt-1 text-sm text-zinc-600">{a}</dd>
            </div>
          ))}
        </dl>
      </div>
    </div>
  );
}
