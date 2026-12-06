"use client";

import { Camera as Instagram, Plus, Workflow } from "lucide-react";
import Link from "next/link";
import { ActivityList } from "@/components/activity-list";
import { Alert, Badge, ButtonLink, Card, DemoBadge, EmptyState, PageHeader, Progress, Spinner, Stat } from "@/components/ui";
import { formatDate, formatNumber } from "@/lib/format";
import type { ActivityItem, Usage } from "@/lib/types";
import { useApi } from "@/lib/use-api";

type Dashboard = {
  window_days: number;
  totals: {
    comments_processed: number;
    matched: number;
    dms_sent: number;
    dms_failed: number;
    replies_sent: number;
    duplicates_prevented: number;
    quota_blocked: number;
    pending: number;
  };
  active_automations: number;
  accounts: { id: string; username: string; status: string; is_mock: boolean }[];
  usage: Usage;
  series: { date: string; comments: number; dms: number }[];
  recent: ActivityItem[];
};

function Chart({ series }: { series: Dashboard["series"] }) {
  const max = Math.max(1, ...series.map((s) => Math.max(s.comments, s.dms)));
  return (
    <div>
      <div className="flex h-36 items-end gap-[3px]" role="img" aria-label="Comments and DMs per day">
        {series.map((s) => (
          <div key={s.date} className="group relative flex h-full flex-1 items-end gap-px" title={`${s.date}: ${s.comments} comments, ${s.dms} DMs`}>
            <div className="w-1/2 rounded-t bg-violet-200" style={{ height: `${(s.comments / max) * 100}%` }} />
            <div className="w-1/2 rounded-t bg-brand" style={{ height: `${(s.dms / max) * 100}%` }} />
          </div>
        ))}
      </div>
      <div className="mt-3 flex gap-4 text-xs text-muted">
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-violet-200" /> Comments</span>
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-brand" /> DMs sent</span>
      </div>
    </div>
  );
}

export default function DashboardPage() {
  const { data, error, loading } = useApi<Dashboard>("/api/v1/dashboard?days=30");
  if (loading && !data) return <Spinner label="Loading dashboard" />;
  if (error || !data) return <Alert tone="error" title="Couldn't load your dashboard">{error}</Alert>;

  const t = data.totals;
  const u = data.usage;
  const hasMock = data.accounts.some((a) => a.is_mock);
  const needsReconnect = data.accounts.filter((a) => a.status === "reauth_required");

  if (data.accounts.length === 0) {
    return (
      <>
        <PageHeader title="Dashboard" />
        <EmptyState
          icon={<Instagram className="h-10 w-10" />}
          title="Connect your Instagram account"
          description="Link a Professional (Creator or Business) account to start sending your links automatically."
          action={<ButtonLink href="/app/accounts">Connect Instagram</ButtonLink>}
        />
      </>
    );
  }

  return (
    <>
      <PageHeader
        title="Dashboard"
        description={`Last ${data.window_days} days`}
        actions={<ButtonLink href="/app/automations/new"><Plus className="h-4 w-4" aria-hidden /> New automation</ButtonLink>}
      />
      <div className="space-y-6">
        {hasMock && (
          <Alert tone="info" title="You're using a demo Instagram account">
            Numbers include simulated comments from the development simulator. Demo results are not real Instagram deliveries.
          </Alert>
        )}
        {needsReconnect.map((a) => (
          <Alert key={a.id} tone="error" title={`@${a.username} needs to be reconnected`}>
            Automations for this account are on hold. <Link href="/app/accounts" className="font-medium underline">Reconnect now</Link>
          </Alert>
        ))}
        {u.percent >= 80 && (
          <Alert tone={u.percent >= 100 ? "error" : "warning"} title={u.percent >= 100 ? "Monthly DM limit reached" : "You've used over 80% of your DMs"}>
            {u.percent >= 100 ? "New DMs are paused until " + formatDate(u.period_end) + ". " : ""}
            <Link href="/app/billing" className="font-medium underline">Upgrade your plan</Link>
          </Alert>
        )}

        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Stat label="Comments processed" value={formatNumber(t.comments_processed)} />
          <Stat label="Matched" value={formatNumber(t.matched)} />
          <Stat label="DMs sent" value={formatNumber(t.dms_sent)} tone="green" />
          <Stat label="DMs failed" value={formatNumber(t.dms_failed)} tone={t.dms_failed ? "red" : undefined} />
          <Stat label="Public replies" value={formatNumber(t.replies_sent)} />
          <Stat label="Duplicates prevented" value={formatNumber(t.duplicates_prevented)} />
          <Stat label="Active automations" value={`${data.active_automations} / ${u.active_rules_limit}`} />
          <Stat label="Blocked by limit" value={formatNumber(t.quota_blocked)} tone={t.quota_blocked ? "red" : undefined} />
        </div>

        <div className="grid gap-6 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="font-semibold">Activity</h2>
              {hasMock && <DemoBadge />}
            </div>
            <Chart series={data.series} />
          </Card>
          <Card>
            <h2 className="font-semibold">Plan usage</h2>
            <p className="mt-1 text-sm text-muted">{u.plan.name} plan · resets {formatDate(u.period_end)}</p>
            <div className="mt-4 space-y-4 text-sm">
              <div>
                <div className="mb-1 flex justify-between"><span>DMs</span><span className="tabular-nums">{formatNumber(u.dm_used + u.dm_reserved)} / {formatNumber(u.dm_limit)}</span></div>
                <Progress value={u.percent} />
              </div>
              <div>
                <div className="mb-1 flex justify-between"><span>Instagram accounts</span><span>{u.accounts_used} / {u.accounts_limit}</span></div>
                <Progress value={(u.accounts_used / u.accounts_limit) * 100} />
              </div>
              <div>
                <div className="mb-1 flex justify-between"><span>Active automations</span><span>{u.active_rules_used} / {u.active_rules_limit}</span></div>
                <Progress value={u.active_rules_limit ? (u.active_rules_used / u.active_rules_limit) * 100 : 100} />
              </div>
            </div>
            <div className="mt-5 space-y-2 border-t border-border pt-4">
              {data.accounts.map((a) => (
                <div key={a.id} className="flex items-center justify-between text-sm">
                  <span className="flex items-center gap-2"><Instagram className="h-4 w-4 text-muted" aria-hidden />@{a.username}</span>
                  <Badge tone={a.status === "active" ? "green" : a.status === "reauth_required" ? "red" : "gray"}>
                    {a.status === "active" ? "Healthy" : a.status === "reauth_required" ? "Reconnect" : "Disconnected"}
                  </Badge>
                </div>
              ))}
            </div>
          </Card>
        </div>

        <Card>
          <div className="mb-2 flex items-center justify-between">
            <h2 className="font-semibold">Recent activity</h2>
            <Link href="/app/activity" className="text-sm text-brand hover:underline">View all</Link>
          </div>
          {data.recent.length ? (
            <ActivityList items={data.recent} />
          ) : (
            <EmptyState
              icon={<Workflow className="h-8 w-8" />}
              title="No comments yet"
              description={data.active_automations ? "When someone comments on a post with an active automation, it shows up here." : "Create your first automation to start replying."}
              action={!data.active_automations ? <ButtonLink href="/app/automations/new">Create automation</ButtonLink> : undefined}
            />
          )}
        </Card>
      </div>
    </>
  );
}
