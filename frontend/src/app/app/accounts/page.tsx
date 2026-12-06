"use client";

import { Camera as Instagram, RefreshCw, Trash2, Unplug } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Alert, Badge, Button, Card, EmptyState, Modal, PageHeader, Spinner, type Tone } from "@/components/ui";
import { del, post } from "@/lib/api";
import { formatDate } from "@/lib/format";
import type { IgAccount } from "@/lib/types";
import { useApi } from "@/lib/use-api";

const HEALTH: Record<string, { tone: Tone; label: string; help?: string }> = {
  healthy: { tone: "green", label: "Healthy" },
  token_expiring: { tone: "yellow", label: "Access expiring soon", help: "We renew access automatically. If it fails, reconnect." },
  webhooks_not_subscribed: { tone: "yellow", label: "Not receiving comments", help: "Reconnect to re-enable comment notifications." },
  reconnect_required: { tone: "red", label: "Reconnect required" },
  disconnected: { tone: "gray", label: "Disconnected" },
};

const ERRORS: Record<string, string> = {
  denied: "You cancelled the Instagram permission screen. No account was connected.",
  invalid_state: "That connection link expired. Please try again.",
  missing_code: "Instagram didn't return an authorization code. Please try again.",
};

function ConnectResult() {
  const params = useSearchParams();
  const [hidden, setHidden] = useState(false);
  if (hidden) return null;
  const connected = params.get("connected");
  const error = params.get("error");
  if (connected)
    return (
      <Alert tone="success" title={`@${connected} connected`} onClose={() => setHidden(true)}>
        Your recent posts are ready for automations.
      </Alert>
    );
  if (error)
    return (
      <Alert tone="error" title="Couldn't connect Instagram" onClose={() => setHidden(true)}>
        {params.get("message") ?? ERRORS[error] ?? error}
      </Alert>
    );
  return null;
}

type Confirm = { type: "disconnect" | "remove"; account: IgAccount } | null;

export default function AccountsPage() {
  const { data: accounts, error, loading, reload } = useApi<IgAccount[]>("/api/v1/accounts");
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<Confirm>(null);

  const connect = async () => {
    setBusy("connect");
    setActionError(null);
    try {
      const { authorize_url } = await post<{ authorize_url: string }>("/api/v1/accounts/connect");
      window.location.href = authorize_url;
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Couldn't start connection");
      setBusy(null);
    }
  };

  const act = async (fn: () => Promise<unknown>, key: string) => {
    setBusy(key);
    setActionError(null);
    try {
      await fn();
      await reload();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Action failed");
    } finally {
      setBusy(null);
      setConfirm(null);
    }
  };

  const confirmAction = () => {
    if (!confirm) return;
    const id = confirm.account.id;
    void act(
      () => (confirm.type === "disconnect" ? post(`/api/v1/accounts/${id}/disconnect`) : del(`/api/v1/accounts/${id}`)),
      `confirm-${id}`,
    );
  };

  const sorted = [...(accounts ?? [])].sort((a, b) => Number(a.status === "disconnected") - Number(b.status === "disconnected"));

  return (
    <>
      <PageHeader
        title="Instagram accounts"
        description="Connect Professional (Creator or Business) accounts with Instagram's official login."
        actions={
          <Button onClick={connect} loading={busy === "connect"}>
            <Instagram className="h-4 w-4" aria-hidden /> Connect account
          </Button>
        }
      />
      <div className="space-y-4">
        <Suspense fallback={null}>
          <ConnectResult />
        </Suspense>
        {actionError && <Alert tone="error" onClose={() => setActionError(null)}>{actionError}</Alert>}
        {loading && !accounts ? (
          <Spinner />
        ) : error ? (
          <Alert tone="error">{error}</Alert>
        ) : sorted.length === 0 ? (
          <EmptyState
            icon={<Instagram className="h-10 w-10" />}
            title="No accounts connected"
            description="You'll be sent to Instagram to approve access to your posts, comments and messages. We never see your password."
            action={<Button onClick={connect} loading={busy === "connect"}>Connect Instagram</Button>}
          />
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {sorted.map((a) => {
              const h = HEALTH[a.health] ?? HEALTH.healthy;
              return (
                <Card key={a.id}>
                  <div className="flex items-start gap-3">
                    <div className="flex h-12 w-12 shrink-0 items-center justify-center overflow-hidden rounded-full bg-gradient-to-br from-amber-300 via-pink-500 to-violet-600 text-white">
                      {a.profile_picture_url ? (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img src={a.profile_picture_url} alt="" className="h-full w-full object-cover" />
                      ) : (
                        <Instagram className="h-5 w-5" aria-hidden />
                      )}
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="font-semibold">@{a.username}</p>
                        <Badge tone={h.tone}>{h.label}</Badge>
                        {a.is_mock && <Badge tone="blue">Demo account</Badge>}
                      </div>
                      <p className="mt-0.5 text-xs text-muted">
                        {a.status === "disconnected" ? "Disconnected" : `Connected ${formatDate(a.connected_at)}`}
                        {a.token_expires_in_days != null && a.status === "active" && ` · access renews in ${a.token_expires_in_days} days`}
                      </p>
                      {(a.status_reason || h.help) && <p className="mt-2 text-sm text-zinc-600">{a.status_reason ?? h.help}</p>}
                    </div>
                  </div>
                  <div className="mt-4 flex flex-wrap gap-2">
                    {a.status === "active" ? (
                      <>
                        <Button
                          variant="secondary"
                          loading={busy === `sync-${a.id}`}
                          onClick={() => act(() => post(`/api/v1/accounts/${a.id}/sync-media`), `sync-${a.id}`)}
                        >
                          <RefreshCw className="h-4 w-4" aria-hidden /> Refresh posts
                        </Button>
                        <Button variant="ghost" onClick={() => setConfirm({ type: "disconnect", account: a })}>
                          <Unplug className="h-4 w-4" aria-hidden /> Disconnect
                        </Button>
                      </>
                    ) : (
                      <>
                        <Button onClick={connect} loading={busy === "connect"}>Reconnect</Button>
                        {a.status === "disconnected" && (
                          <Button variant="ghost" onClick={() => setConfirm({ type: "remove", account: a })}>
                            <Trash2 className="h-4 w-4" aria-hidden /> Remove
                          </Button>
                        )}
                      </>
                    )}
                  </div>
                </Card>
              );
            })}
          </div>
        )}
        <p className="text-xs text-muted">
          Until Meta approves CommentLink (App Review), only Instagram accounts added as testers in the Meta developer app can connect.
        </p>
      </div>

      <Modal open={!!confirm} onClose={() => setConfirm(null)} title={confirm?.type === "remove" ? "Remove account?" : "Disconnect account?"}>
        {confirm && (
          <div className="space-y-4 text-sm">
            <p>
              {confirm.type === "disconnect"
                ? `Automations for @${confirm.account.username} will pause and the stored Instagram access will be deleted. Automations and history are kept so you can reconnect later.`
                : `This permanently deletes @${confirm.account.username}'s automations and activity history from CommentLink. This can't be undone.`}
            </p>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setConfirm(null)}>Cancel</Button>
              <Button variant="danger" loading={busy === `confirm-${confirm.account.id}`} onClick={confirmAction}>
                {confirm.type === "disconnect" ? "Disconnect" : "Remove permanently"}
              </Button>
            </div>
          </div>
        )}
      </Modal>
    </>
  );
}
