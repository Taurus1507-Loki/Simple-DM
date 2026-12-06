"use client";

import { useState } from "react";
import { Alert, Badge, Button, Card, Input, PageHeader, Spinner, Stat, Switch } from "@/components/ui";
import { post, put, patch } from "@/lib/api";
import { cn, formatDate, formatINR, formatNumber } from "@/lib/format";
import { useApi } from "@/lib/use-api";

const TABS = ["Overview", "Customers", "Instagram", "Plans", "Failures", "Support", "Expenses", "Audit"] as const;
type Tab = (typeof TABS)[number];

type Overview = {
  users: number; workspaces: number; suspended_workspaces: number; subscriptions_by_plan: Record<string, number>;
  mrr_paise: number; expenses_this_month_paise: number; margin_this_month_paise: number; comments_24h: number; dms_24h: number;
  failed_deliveries_24h: number; jobs: Record<string, number>; queue_age_seconds: number; instagram_accounts: Record<string, number>;
  open_tickets: number; settings: { sending_enabled: { enabled: boolean }; registration_enabled: { enabled: boolean } };
};

function useRun() {
  const [error, setError] = useState<string | null>(null);
  const run = async (fn: () => Promise<unknown>, after: () => unknown) => {
    setError(null);
    try {
      await fn();
      await after();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action failed");
    }
  };
  return { error, run, setError };
}

function OverviewTab() {
  const { data, loading, reload } = useApi<Overview>("/api/v1/admin/overview");
  const { error, run } = useRun();
  if (loading && !data) return <Spinner />;
  if (!data) return null;
  return (
    <div className="space-y-6">
      {error && <Alert tone="error">{error}</Alert>}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="MRR" value={formatINR(data.mrr_paise)} />
        <Stat label="Expenses (month)" value={formatINR(data.expenses_this_month_paise)} />
        <Stat label="Margin (month)" value={formatINR(data.margin_this_month_paise)} tone={data.margin_this_month_paise < 0 ? "red" : "green"} />
        <Stat label="Workspaces" value={formatNumber(data.workspaces)} hint={`${data.suspended_workspaces} suspended · ${data.users} users`} />
        <Stat label="Comments 24h" value={formatNumber(data.comments_24h)} />
        <Stat label="DMs 24h" value={formatNumber(data.dms_24h)} />
        <Stat label="Failed deliveries 24h" value={formatNumber(data.failed_deliveries_24h)} tone={data.failed_deliveries_24h ? "red" : undefined} />
        <Stat label="Queue age" value={`${data.queue_age_seconds}s`} tone={data.queue_age_seconds > 60 ? "red" : undefined} hint={Object.entries(data.jobs).map(([k, v]) => `${k}: ${v}`).join(" · ")} />
      </div>
      <div className="grid gap-6 md:grid-cols-2">
        <Card className="space-y-4">
          <h2 className="font-semibold">Kill switches</h2>
          {(["sending_enabled", "registration_enabled"] as const).map((k) => (
            <div key={k} className="flex items-center justify-between text-sm">
              <div>
                <p className="font-medium">{k === "sending_enabled" ? "Outgoing Instagram sends" : "Public registration"}</p>
                <p className="text-xs text-muted">{k === "sending_enabled" ? "Off = all DMs/replies held in queue (incident response)" : "Off = invite-only"}</p>
              </div>
              <Switch checked={data.settings[k].enabled} label={k} onChange={(v) => run(() => put(`/api/v1/admin/settings/${k}`, { enabled: v }), reload)} />
            </div>
          ))}
        </Card>
        <Card className="space-y-2 text-sm">
          <h2 className="font-semibold">Subscriptions</h2>
          {Object.entries(data.subscriptions_by_plan).map(([k, v]) => <p key={k} className="flex justify-between capitalize"><span>{k}</span><span>{v}</span></p>)}
          <h2 className="pt-3 font-semibold">Instagram accounts</h2>
          {Object.entries(data.instagram_accounts).map(([k, v]) => <p key={k} className="flex justify-between"><span>{k.replace("_", " ")}</span><span>{v}</span></p>)}
          <p className="pt-3">Open tickets: <b>{data.open_tickets}</b></p>
        </Card>
      </div>
    </div>
  );
}

type Customer = { workspace_id: string; workspace_name: string; status: string; suspended_reason: string | null; owner_id: string; owner_email: string; owner_status: string; email_verified: boolean; plan: string | null; subscription_status: string | null; accounts: number; dm_used: number; dm_limit: number; created_at: string };

function CustomersTab() {
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const { data, loading, reload } = useApi<Customer[]>(`/api/v1/admin/customers${search ? `?q=${encodeURIComponent(search)}` : ""}`);
  const { error, run } = useRun();
  const suspend = (c: Customer) => {
    const reason = window.prompt(`Reason for suspending ${c.workspace_name}?`);
    if (reason && reason.length >= 3) void run(() => post(`/api/v1/admin/workspaces/${c.workspace_id}/suspend`, { reason }), reload);
  };
  return (
    <div className="space-y-4">
      <form onSubmit={(e) => { e.preventDefault(); setSearch(q); }} className="flex max-w-md gap-2">
        <Input placeholder="Search email or workspace" value={q} onChange={(e) => setQ(e.target.value)} />
        <Button type="submit" variant="secondary">Search</Button>
      </form>
      {error && <Alert tone="error">{error}</Alert>}
      {loading && !data ? <Spinner /> : (
        <Card className="overflow-x-auto p-0">
          <table className="w-full text-left text-sm">
            <thead className="bg-zinc-50 text-xs uppercase text-muted"><tr><th className="p-3">Workspace</th><th>Owner</th><th>Plan</th><th>Accounts</th><th>DMs</th><th>Status</th><th /></tr></thead>
            <tbody className="divide-y divide-border">
              {data?.map((c) => (
                <tr key={c.workspace_id}>
                  <td className="p-3"><p className="font-medium">{c.workspace_name}</p><p className="text-xs text-muted">{formatDate(c.created_at)}</p></td>
                  <td>{c.owner_email}{!c.email_verified && <Badge tone="yellow" className="ml-1">unverified</Badge>}</td>
                  <td className="capitalize">{c.plan} <span className="text-xs text-muted">{c.subscription_status}</span></td>
                  <td>{c.accounts}</td>
                  <td className="tabular-nums">{formatNumber(c.dm_used)} / {formatNumber(c.dm_limit)}</td>
                  <td><Badge tone={c.status === "active" ? "green" : "red"}>{c.status}</Badge>{c.suspended_reason && <p className="text-xs text-muted">{c.suspended_reason}</p>}</td>
                  <td className="pr-3 text-right">
                    {c.status === "active" ? <Button variant="ghost" className="text-red-600" onClick={() => suspend(c)}>Suspend</Button> : <Button variant="ghost" onClick={() => run(() => post(`/api/v1/admin/workspaces/${c.workspace_id}/unsuspend`), reload)}>Unsuspend</Button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}

function SimpleTable({ path, columns }: { path: string; columns: { key: string; label: string; render?: (row: Record<string, unknown>) => React.ReactNode }[] }) {
  const { data, loading, error } = useApi<Record<string, unknown>[]>(path);
  if (loading && !data) return <Spinner />;
  if (error) return <Alert tone="error">{error}</Alert>;
  if (!data?.length) return <p className="py-8 text-center text-sm text-muted">Nothing to show.</p>;
  return (
    <Card className="overflow-x-auto p-0">
      <table className="w-full text-left text-sm">
        <thead className="bg-zinc-50 text-xs uppercase text-muted"><tr>{columns.map((c) => <th key={c.key} className="p-3">{c.label}</th>)}</tr></thead>
        <tbody className="divide-y divide-border">
          {data.map((row, i) => (
            <tr key={(row.id as string) ?? i}>{columns.map((c) => <td key={c.key} className="max-w-xs truncate p-3 align-top">{c.render ? c.render(row) : String(row[c.key] ?? "—")}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

type PlanRow = Record<string, unknown> & { code: string };

function PlansTab() {
  const { data, loading, reload } = useApi<PlanRow[]>("/api/v1/admin/plans");
  const [editing, setEditing] = useState<PlanRow | null>(null);
  const { error, run } = useRun();
  const numeric = ["price_monthly_paise", "price_yearly_paise", "dm_limit", "account_limit", "active_rule_limit", "history_days", "sort_order"];
  if (loading && !data) return <Spinner />;
  return (
    <div className="space-y-4">
      <Alert tone="info">Prices are stored in paise (₹1 = 100). Changes apply immediately; lowering automation limits pauses excess automations for affected customers.</Alert>
      {error && <Alert tone="error">{error}</Alert>}
      <div className="grid gap-4 md:grid-cols-2">
        {data?.map((p) => (
          <Card key={p.code} className="text-sm">
            <div className="flex items-center justify-between">
              <h3 className="font-semibold">{String(p.name)} <span className="text-muted">({p.code})</span></h3>
              <Button variant="secondary" onClick={() => setEditing({ ...p })}>Edit</Button>
            </div>
            <p className="mt-2">{formatINR(p.price_monthly_paise as number)}/mo · {formatINR(p.price_yearly_paise as number | null)}/yr</p>
            <p className="text-muted">{formatNumber(p.dm_limit as number)} DMs · {String(p.account_limit)} accounts · {String(p.active_rule_limit)} automations · {String(p.history_days)}d history</p>
            <p className="text-xs text-muted">Razorpay: {String(p.razorpay_plan_id_monthly ?? "not set")} / {String(p.razorpay_plan_id_yearly ?? "not set")}</p>
            {!p.is_active && <Badge tone="red">inactive</Badge>}
          </Card>
        ))}
      </div>
      {editing && (
        <Card className="space-y-3">
          <h3 className="font-semibold">Edit {editing.code}</h3>
          <div className="grid gap-3 sm:grid-cols-2">
            {["name", "description", ...numeric, "razorpay_plan_id_monthly", "razorpay_plan_id_yearly"].map((k) => (
              <label key={k} className="text-xs font-medium">
                {k}
                <Input
                  value={editing[k] == null ? "" : String(editing[k])}
                  onChange={(e) => setEditing({ ...editing, [k]: numeric.includes(k) ? (e.target.value === "" ? null : Number(e.target.value)) : e.target.value || null })}
                />
              </label>
            ))}
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={Boolean(editing.is_active)} onChange={(e) => setEditing({ ...editing, is_active: e.target.checked })} /> Active</label>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={Boolean(editing.is_public)} onChange={(e) => setEditing({ ...editing, is_public: e.target.checked })} /> Public</label>
          </div>
          <div className="flex gap-2">
            <Button onClick={() => { const body = { ...editing }; delete body.id; delete body.is_default; void run(() => put(`/api/v1/admin/plans/${editing.code}`, body), async () => { setEditing(null); await reload(); }); }}>Save plan</Button>
            <Button variant="secondary" onClick={() => setEditing(null)}>Cancel</Button>
          </div>
        </Card>
      )}
    </div>
  );
}

function FailuresTab() {
  const jobs = useApi<Record<string, unknown>[]>("/api/v1/admin/jobs?state=dead");
  const { error, run } = useRun();
  return (
    <div className="space-y-6">
      {error && <Alert tone="error">{error}</Alert>}
      <div>
        <h2 className="mb-2 font-semibold">Dead-lettered jobs</h2>
        {jobs.loading && !jobs.data ? <Spinner /> : !jobs.data?.length ? <p className="text-sm text-muted">No dead jobs. 🎉</p> : (
          <Card className="divide-y divide-border p-0">
            {jobs.data.map((j) => (
              <div key={String(j.id)} className="flex items-start gap-3 p-3 text-sm">
                <div className="min-w-0 flex-1"><p className="font-medium">{String(j.kind)} · {String(j.attempts)} attempts</p><p className="truncate text-xs text-red-600">{String(j.last_error)}</p></div>
                <Button variant="secondary" onClick={() => run(() => post(`/api/v1/admin/jobs/${j.id}/retry`), jobs.reload)}>Retry</Button>
              </div>
            ))}
          </Card>
        )}
      </div>
      <div>
        <h2 className="mb-2 font-semibold">Failed / unconfirmed deliveries</h2>
        <SimpleTable path="/api/v1/admin/failed-deliveries" columns={[
          { key: "updated_at", label: "When", render: (r) => formatDate(r.updated_at as string, true) },
          { key: "action", label: "Action" }, { key: "state", label: "State" }, { key: "attempts", label: "Attempts" },
          { key: "error_code", label: "Code" }, { key: "error_message", label: "Message" },
        ]} />
      </div>
    </div>
  );
}

function SupportTab() {
  const { data, loading, reload } = useApi<Record<string, unknown>[]>("/api/v1/admin/tickets");
  const { error, run } = useRun();
  if (loading && !data) return <Spinner />;
  if (!data?.length) return <p className="py-8 text-center text-sm text-muted">No tickets.</p>;
  return (
    <div className="space-y-3">
      {error && <Alert tone="error">{error}</Alert>}
      {data.map((t) => (
        <Card key={String(t.id)} className="text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={t.category === "abuse" ? "red" : t.category === "bug" ? "yellow" : "gray"}>{String(t.category)}</Badge>
            <p className="font-medium">{String(t.subject)}</p>
            <span className="ml-auto text-xs text-muted">{String(t.user_email ?? "")} · {formatDate(t.created_at as string, true)}</span>
          </div>
          <p className="mt-2 whitespace-pre-wrap text-zinc-700">{String(t.message)}</p>
          <div className="mt-3 flex gap-2">
            {(["open", "in_progress", "resolved"] as const).map((s) => (
              <button key={s} onClick={() => run(() => patch(`/api/v1/admin/tickets/${t.id}`, { status: s, admin_notes: t.admin_notes ?? null }), reload)} className={cn("rounded-full border px-3 py-1 text-xs", t.status === s ? "border-brand bg-brand-soft text-violet-800" : "border-border")}>{s.replace("_", " ")}</button>
            ))}
          </div>
        </Card>
      ))}
    </div>
  );
}

function ExpensesTab() {
  const { data, reload } = useApi<Record<string, unknown>[]>("/api/v1/admin/expenses");
  const [form, setForm] = useState({ month: new Date().toISOString().slice(0, 7), category: "", amount: "", note: "" });
  const { error, run } = useRun();
  return (
    <div className="space-y-4">
      {error && <Alert tone="error">{error}</Alert>}
      <Card className="grid gap-2 sm:grid-cols-5 sm:items-end">
        <Input aria-label="Month" value={form.month} onChange={(e) => setForm({ ...form, month: e.target.value })} placeholder="YYYY-MM" />
        <Input aria-label="Category" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} placeholder="e.g. Render API" />
        <Input aria-label="Amount in rupees" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} placeholder="₹ amount" inputMode="decimal" />
        <Input aria-label="Note" value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} placeholder="Note" />
        <Button onClick={() => run(() => post("/api/v1/admin/expenses", { month: form.month, category: form.category, amount_paise: Math.round(Number(form.amount) * 100), note: form.note || null }), async () => { setForm({ ...form, category: "", amount: "", note: "" }); await reload(); })}>Add expense</Button>
      </Card>
      <Card className="divide-y divide-border p-0 text-sm">
        {data?.map((e) => <div key={String(e.id)} className="flex justify-between p-3"><span>{String(e.month)} · {String(e.category)} {e.note ? <span className="text-muted">({String(e.note)})</span> : null}</span><span className="tabular-nums">{formatINR(e.amount_paise as number)}</span></div>)}
        {!data?.length && <p className="p-6 text-center text-muted">No expenses recorded.</p>}
      </Card>
    </div>
  );
}

export default function AdminPage() {
  const [tab, setTab] = useState<Tab>("Overview");
  return (
    <>
      <PageHeader title="Admin" description="Platform operations. Every change here is recorded in the audit log." />
      <div className="mb-6 flex gap-1 overflow-x-auto border-b border-border" role="tablist">
        {TABS.map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)} className={cn("whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium", tab === t ? "border-brand text-brand" : "border-transparent text-zinc-600")}>{t}</button>
        ))}
      </div>
      {tab === "Overview" && <OverviewTab />}
      {tab === "Customers" && <CustomersTab />}
      {tab === "Instagram" && (
        <SimpleTable path="/api/v1/admin/instagram-accounts" columns={[
          { key: "username", label: "Account", render: (r) => <>@{String(r.username)} {r.is_mock ? <Badge tone="blue">mock</Badge> : null}</> },
          { key: "workspace", label: "Workspace" },
          { key: "status", label: "Status", render: (r) => <Badge tone={r.status === "active" ? "green" : r.status === "reauth_required" ? "red" : "gray"}>{String(r.status)}</Badge> },
          { key: "webhook_subscribed", label: "Webhooks", render: (r) => (r.webhook_subscribed ? "yes" : "no") },
          { key: "token_expires_at", label: "Token expires", render: (r) => formatDate(r.token_expires_at as string) },
          { key: "duplicate_webhooks", label: "Dup. webhooks" },
        ]} />
      )}
      {tab === "Plans" && <PlansTab />}
      {tab === "Failures" && <FailuresTab />}
      {tab === "Support" && <SupportTab />}
      {tab === "Expenses" && <ExpensesTab />}
      {tab === "Audit" && (
        <SimpleTable path="/api/v1/admin/audit?limit=200" columns={[
          { key: "created_at", label: "When", render: (r) => formatDate(r.created_at as string, true) },
          { key: "action", label: "Action" }, { key: "target_type", label: "Target" }, { key: "target_id", label: "ID" },
          { key: "details", label: "Details", render: (r) => <code className="text-xs">{JSON.stringify(r.details)}</code> },
        ]} />
      )}
    </>
  );
}
