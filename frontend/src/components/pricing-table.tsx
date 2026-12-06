"use client";

import { Check } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Alert, Spinner } from "@/components/ui";
import { cn, formatINR, formatNumber } from "@/lib/format";
import type { Plan } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export function PricingTable({ onChoose, currentPlan, busyPlan }: { onChoose?: (code: string, interval: "monthly" | "yearly") => void; currentPlan?: string; busyPlan?: string | null }) {
  const { data: plans, error, loading } = useApi<Plan[]>("/api/v1/plans");
  const [yearly, setYearly] = useState(false);
  if (loading) return <Spinner label="Loading plans" />;
  if (error || !plans) return <Alert tone="error">Couldn&apos;t load plans. {error}</Alert>;
  const anyYearly = plans.some((p) => p.price_yearly_paise);
  return (
    <div>
      {anyYearly && (
        <div className="mb-6 flex justify-center">
          <div className="inline-flex rounded-lg border border-border bg-white p-1 text-sm" role="group" aria-label="Billing period">
            {(["monthly", "yearly"] as const).map((k) => (
              <button
                key={k}
                onClick={() => setYearly(k === "yearly")}
                aria-pressed={yearly === (k === "yearly")}
                className={cn("rounded-md px-3 py-1.5 font-medium capitalize", yearly === (k === "yearly") ? "bg-brand text-white" : "text-zinc-600")}
              >
                {k}
              </button>
            ))}
          </div>
        </div>
      )}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {plans.map((p) => {
          const isFree = p.price_monthly_paise === 0;
          const price = yearly && p.price_yearly_paise ? p.price_yearly_paise : p.price_monthly_paise;
          const highlight = p.code === "creator";
          const current = currentPlan === p.code;
          return (
            <div key={p.code} className={cn("flex flex-col rounded-xl border bg-white p-6", highlight ? "border-brand ring-2 ring-brand/20" : "border-border")}>
              {highlight && <span className="mb-2 self-start rounded-full bg-brand-soft px-2 py-0.5 text-xs font-medium text-violet-800">Most popular</span>}
              <h3 className="text-lg font-semibold">{p.name}</h3>
              <p className="text-sm text-muted">{p.description}</p>
              <p className="mt-4">
                <span className="text-3xl font-semibold">{formatINR(price)}</span>
                <span className="text-sm text-muted">{isFree ? "" : yearly && p.price_yearly_paise ? "/year" : "/month"}</span>
              </p>
              {!isFree && <p className="text-xs text-muted">+ applicable taxes</p>}
              <ul className="mt-5 flex-1 space-y-2 text-sm">
                <li className="flex gap-2"><Check className="h-4 w-4 shrink-0 text-emerald-600" aria-hidden />{formatNumber(p.dm_limit)} DMs / month</li>
                <li className="flex gap-2"><Check className="h-4 w-4 shrink-0 text-emerald-600" aria-hidden />{p.account_limit} Instagram account{p.account_limit > 1 ? "s" : ""}</li>
                <li className="flex gap-2"><Check className="h-4 w-4 shrink-0 text-emerald-600" aria-hidden />{p.active_rule_limit} active automations</li>
                {p.features.slice(1).map((f) => (
                  <li key={f} className="flex gap-2"><Check className="h-4 w-4 shrink-0 text-emerald-600" aria-hidden />{f}</li>
                ))}
              </ul>
              {onChoose ? (
                <button
                  disabled={current || isFree || busyPlan === p.code}
                  onClick={() => onChoose(p.code, yearly ? "yearly" : "monthly")}
                  className={cn("mt-6 rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-50", highlight ? "bg-brand text-white hover:bg-violet-800" : "border border-border hover:bg-zinc-50")}
                >
                  {current ? "Current plan" : isFree ? "Included" : busyPlan === p.code ? "Opening checkout…" : `Choose ${p.name}`}
                </button>
              ) : (
                <Link href="/register" className={cn("mt-6 rounded-lg px-4 py-2 text-center text-sm font-medium", highlight ? "bg-brand text-white hover:bg-violet-800" : "border border-border hover:bg-zinc-50")}>
                  {isFree ? "Start free" : `Get ${p.name}`}
                </Link>
              )}
            </div>
          );
        })}
      </div>
      <p className="mt-6 text-center text-xs text-muted">
        One credit = one DM successfully accepted by Instagram. Public replies paired with a DM are free. No automatic overage charges — when you hit the limit, new sends pause until the next cycle or an upgrade.
      </p>
    </div>
  );
}
