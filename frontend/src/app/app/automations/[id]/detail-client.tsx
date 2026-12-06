"use client";

import { Copy, FlaskConical, Pause, Pencil, Play, Trash2 } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { ActivityList } from "@/components/activity-list";
import { Alert, Badge, Button, Card, EmptyState, Field, Input, MediaThumb, Modal, PageHeader, Spinner, Stat } from "@/components/ui";
import { del, post } from "@/lib/api";
import { formatDate, formatNumber, reasonText } from "@/lib/format";
import type { ActivityItem, Rule } from "@/lib/types";
import { useApi } from "@/lib/use-api";

function CreatedBanner() {
  const created = useSearchParams().get("created");
  return created ? <Alert tone="success" title="Automation saved">New comments on this post will now be handled automatically.</Alert> : null;
}

function Simulator({ rule, onDone }: { rule: Rule; onDone: () => void }) {
  const [text, setText] = useState(rule.trigger_type === "keyword" ? `${rule.keywords[0] ?? ""} please` : "Love this!");
  const [username, setUsername] = useState("test_fan");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ event_state: string; skip_reason: string | null; deliveries: { action: string; state: string; text: string | null; error: string | null }[] } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      setResult(await post("/api/v1/dev/simulate-comment", { media_id: rule.media?.id, text, commenter_username: username }));
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Simulation failed");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card className="border-sky-200 bg-sky-50/40">
      <div className="flex items-center gap-2">
        <FlaskConical className="h-4 w-4 text-sky-700" aria-hidden />
        <h2 className="font-semibold">Comment simulator</h2>
        <Badge tone="blue">Development only</Badge>
      </div>
      <p className="mt-1 text-sm text-muted">Sends a signed, Instagram-shaped webhook through the real pipeline using the mock Meta client. Nothing reaches Instagram.</p>
      <div className="mt-4 grid gap-3 sm:grid-cols-[1fr_160px_auto] sm:items-end">
        <Field label="Comment text" htmlFor="sim-text"><Input id="sim-text" value={text} onChange={(e) => setText(e.target.value)} /></Field>
        <Field label="Commenter" htmlFor="sim-user"><Input id="sim-user" value={username} onChange={(e) => setUsername(e.target.value.replace(/[^\w.]/g, ""))} /></Field>
        <Button onClick={run} loading={busy} disabled={!text.trim()}>Simulate</Button>
      </div>
      {error && <div className="mt-3"><Alert tone="error">{error}</Alert></div>}
      {result && (
        <div className="mt-3 rounded-lg border border-border bg-white p-3 text-sm">
          <p className="font-medium">Result: {result.event_state}{result.skip_reason && ` — ${reasonText(result.skip_reason)}`}</p>
          {result.deliveries.map((d) => (
            <p key={d.action} className="mt-1 text-muted">
              {d.action === "private_reply" ? "DM" : "Public reply"}: <b>{d.state}</b>{d.error ? ` (${d.error})` : ""}
            </p>
          ))}
        </div>
      )}
    </Card>
  );
}

export function AutomationDetail() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { data: rule, error, loading, reload } = useApi<Rule>(`/api/v1/rules/${id}`);
  const activity = useApi<{ items: ActivityItem[]; next_cursor: string | null }>(`/api/v1/activity?rule_id=${id}&limit=20`);
  const dev = useApi<{ simulator_enabled: boolean }>("/api/v1/dev/status");
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const act = async (key: string, fn: () => Promise<unknown>, after?: () => void) => {
    setBusy(key);
    setActionError(null);
    try {
      await fn();
      if (after) after();
      else await reload();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Action failed");
    } finally {
      setBusy(null);
    }
  };

  if (loading && !rule) return <Spinner />;
  if (error || !rule) return <Alert tone="error">{error ?? "Automation not found"}</Alert>;
  const s = rule.stats;

  return (
    <>
      <PageHeader
        title={rule.name}
        description={`@${rule.account?.username ?? ""} · updated ${formatDate(rule.updated_at, true)}`}
        actions={
          <>
            {rule.status === "active" ? (
              <Button variant="secondary" loading={busy === "pause"} onClick={() => act("pause", () => post(`/api/v1/rules/${rule.id}/pause`))}><Pause className="h-4 w-4" aria-hidden /> Pause</Button>
            ) : (
              <Button loading={busy === "activate"} onClick={() => act("activate", () => post(`/api/v1/rules/${rule.id}/activate`))}><Play className="h-4 w-4" aria-hidden /> Activate</Button>
            )}
            <Link href={`/app/automations/${rule.id}/edit`} className="inline-flex items-center gap-2 rounded-lg border border-border bg-white px-4 py-2 text-sm font-medium hover:bg-zinc-50"><Pencil className="h-4 w-4" aria-hidden /> Edit</Link>
            <Button variant="ghost" loading={busy === "dup"} onClick={() => act("dup", async () => { const c = await post<Rule>(`/api/v1/rules/${rule.id}/duplicate`); router.push(`/app/automations/${c.id}/edit`); }, () => undefined)} aria-label="Duplicate"><Copy className="h-4 w-4" /></Button>
            <Button variant="ghost" onClick={() => setConfirmDelete(true)} aria-label="Delete"><Trash2 className="h-4 w-4 text-red-600" /></Button>
          </>
        }
      />
      <div className="space-y-6">
        <Suspense fallback={null}><CreatedBanner /></Suspense>
        {actionError && <Alert tone="error" onClose={() => setActionError(null)}>{actionError}</Alert>}
        {rule.status !== "active" && (
          <Alert tone="warning" title="This automation is paused">
            {rule.paused_reason === "plan_limit" ? "It was paused because your plan's active automation limit was lowered." : rule.paused_reason === "account_disconnected" ? "The Instagram account was disconnected. Reconnect it, then activate." : "Comments on this post are not being answered."}
          </Alert>
        )}
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
          <Stat label="Matched" value={formatNumber(s.matched ?? 0)} />
          <Stat label="DMs sent" value={formatNumber(s.dms_sent ?? 0)} tone="green" />
          <Stat label="DMs failed" value={formatNumber(s.dms_failed ?? 0)} tone={s.dms_failed ? "red" : undefined} />
          <Stat label="Public replies" value={formatNumber(s.replies_sent ?? 0)} />
          <Stat label="Skipped" value={formatNumber(s.skipped ?? 0)} hint="duplicates, limits…" />
        </div>
        <div className="grid gap-6 lg:grid-cols-3">
          <Card className="space-y-3 text-sm">
            <MediaThumb url={rule.media?.thumbnail_url} caption={rule.media?.caption} kind={rule.media?.media_product_type} className="w-full" />
            <p className="line-clamp-3 text-muted">{rule.media?.caption}</p>
            <div><p className="font-medium">Trigger</p><p className="text-muted">{rule.trigger_type === "any" ? "Any comment" : `${rule.keywords.join(", ")} (${rule.match_mode.replace("_", " ")})`}</p></div>
            <div><p className="font-medium">Private DM</p><p className="whitespace-pre-wrap break-words text-muted">{rule.dm_enabled ? `${rule.dm_message}${rule.link_url ? `\n${rule.link_label ? rule.link_label + ": " : ""}${rule.link_url}` : ""}` : "Off"}</p></div>
            <div><p className="font-medium">Public reply</p><p className="text-muted">{rule.reply_enabled ? rule.reply_variations.join(" · ") : "Off"}</p></div>
          </Card>
          <Card className="lg:col-span-2">
            <h2 className="mb-2 font-semibold">Recent activity</h2>
            {activity.loading && !activity.data ? <Spinner /> : activity.data?.items.length ? <ActivityList items={activity.data.items} /> : <EmptyState title="No comments yet" description="Matching comments on this post will appear here." />}
          </Card>
        </div>
        {dev.data?.simulator_enabled && rule.account?.is_mock && <Simulator rule={rule} onDone={() => { void reload(); void activity.reload(); }} />}
      </div>
      <Modal open={confirmDelete} onClose={() => setConfirmDelete(false)} title="Delete automation?">
        <p className="text-sm">This removes “{rule.name}”. Activity history stays, but can no longer be linked to this automation.</p>
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setConfirmDelete(false)}>Cancel</Button>
          <Button variant="danger" loading={busy === "delete"} onClick={() => act("delete", () => del(`/api/v1/rules/${rule.id}`), () => router.push("/app/automations"))}>Delete</Button>
        </div>
      </Modal>
    </>
  );
}
