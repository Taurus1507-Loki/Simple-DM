"use client";

import { Plus, Workflow } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Alert, Badge, ButtonLink, Card, EmptyState, MediaThumb, PageHeader, Spinner, Switch } from "@/components/ui";
import { post } from "@/lib/api";
import { cn, formatNumber } from "@/lib/format";
import type { Rule } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export default function AutomationsPage() {
  const [filter, setFilter] = useState<"all" | "active" | "paused">("all");
  const { data: rules, error, loading, reload } = useApi<Rule[]>("/api/v1/rules");
  const [actionError, setActionError] = useState<string | null>(null);

  const toggle = async (r: Rule) => {
    setActionError(null);
    try {
      await post(`/api/v1/rules/${r.id}/${r.status === "active" ? "pause" : "activate"}`);
      await reload();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Couldn't update");
    }
  };

  const shown = rules?.filter((r) => filter === "all" || r.status === filter) ?? [];

  return (
    <>
      <PageHeader
        title="Automations"
        description="One automation per post. Pause or edit anytime."
        actions={<ButtonLink href="/app/automations/new"><Plus className="h-4 w-4" aria-hidden /> New automation</ButtonLink>}
      />
      <div className="mb-4 flex gap-1 rounded-lg border border-border bg-white p-1 text-sm sm:inline-flex" role="tablist">
        {(["all", "active", "paused"] as const).map((k) => (
          <button key={k} role="tab" aria-selected={filter === k} onClick={() => setFilter(k)} className={cn("flex-1 rounded-md px-3 py-1.5 capitalize", filter === k ? "bg-brand text-white" : "text-zinc-600")}>
            {k}
          </button>
        ))}
      </div>
      {actionError && <div className="mb-4"><Alert tone="error" onClose={() => setActionError(null)}>{actionError}</Alert></div>}
      {loading && !rules ? (
        <Spinner />
      ) : error ? (
        <Alert tone="error">{error}</Alert>
      ) : !rules?.length ? (
        <EmptyState
          icon={<Workflow className="h-10 w-10" />}
          title="No automations yet"
          description="Pick a Reel, choose a keyword like LINK, and paste your product link. It takes about two minutes."
          action={<ButtonLink href="/app/automations/new">Create your first automation</ButtonLink>}
        />
      ) : !shown.length ? (
        <p className="py-10 text-center text-sm text-muted">No {filter} automations.</p>
      ) : (
        <div className="space-y-3">
          {shown.map((r) => (
            <Card key={r.id} className="flex items-center gap-4 p-4">
              <MediaThumb url={r.media?.thumbnail_url} caption={r.media?.caption} kind={r.media?.media_product_type} className="h-16 w-16 shrink-0" />
              <Link href={`/app/automations/${r.id}`} className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <p className="truncate font-semibold hover:underline">{r.name}</p>
                  <Badge tone={r.status === "active" ? "green" : "gray"}>{r.status === "active" ? "Active" : "Paused"}</Badge>
                  {r.paused_reason === "plan_limit" && <Badge tone="yellow">Paused: plan limit</Badge>}
                  {r.paused_reason === "account_disconnected" && <Badge tone="red">Account disconnected</Badge>}
                  {r.account?.is_mock && <Badge tone="blue">Demo</Badge>}
                </div>
                <p className="mt-0.5 truncate text-sm text-muted">
                  {r.trigger_type === "any" ? "Any comment" : r.keywords.join(", ")} · @{r.account?.username}
                </p>
                <p className="mt-1 text-xs text-muted">
                  {formatNumber(r.stats.matched ?? 0)} matched · {formatNumber(r.stats.dms_sent ?? 0)} DMs sent
                  {(r.stats.dms_failed ?? 0) > 0 && <span className="text-red-600"> · {r.stats.dms_failed} failed</span>}
                </p>
              </Link>
              <Switch checked={r.status === "active"} onChange={() => toggle(r)} label={`${r.status === "active" ? "Pause" : "Activate"} ${r.name}`} />
            </Card>
          ))}
        </div>
      )}
    </>
  );
}
