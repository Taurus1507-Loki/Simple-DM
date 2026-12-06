"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { useSession } from "@/components/session";
import { Alert, Badge, Button, Card, Field, Input, Modal, PageHeader, Textarea } from "@/components/ui";
import { patch, post } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { useApi } from "@/lib/use-api";

function useAction() {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setBusy(true);
    setMsg(null);
    try {
      await fn();
      setMsg({ tone: "success", text: ok });
      return true;
    } catch (e) {
      setMsg({ tone: "error", text: e instanceof Error ? e.message : "Something went wrong" });
      return false;
    } finally {
      setBusy(false);
    }
  };
  return { busy, msg, run, setMsg };
}

export default function SettingsPage() {
  const { user, refresh } = useSession();
  const router = useRouter();
  const ws = user?.workspaces[0];
  const [name, setName] = useState(user?.full_name ?? "");
  const [wsName, setWsName] = useState(ws?.name ?? "");
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [ticket, setTicket] = useState({ category: "support", subject: "", message: "" });
  const [del, setDel] = useState({ open: false, password: "", confirm: "" });
  const profile = useAction();
  const workspace = useAction();
  const password = useAction();
  const support = useAction();
  const danger = useAction();
  const tickets = useApi<{ id: string; subject: string; category: string; status: string; created_at: string }[]>("/api/v1/support");

  return (
    <>
      <PageHeader title="Settings" />
      <div className="max-w-2xl space-y-6">
        <Card className="space-y-4">
          <h2 className="font-semibold">Profile</h2>
          {profile.msg && <Alert tone={profile.msg.tone}>{profile.msg.text}</Alert>}
          <Field label="Email"><Input value={user?.email ?? ""} disabled /></Field>
          <Field label="Name" htmlFor="name"><Input id="name" value={name} maxLength={120} onChange={(e) => setName(e.target.value)} /></Field>
          <Button loading={profile.busy} onClick={() => profile.run(async () => { await patch("/api/v1/auth/me", { full_name: name }); await refresh(); }, "Profile saved")}>Save profile</Button>
        </Card>

        {ws?.role === "owner" && (
          <Card className="space-y-4">
            <h2 className="font-semibold">Workspace</h2>
            {workspace.msg && <Alert tone={workspace.msg.tone}>{workspace.msg.text}</Alert>}
            <Field label="Workspace name" htmlFor="ws"><Input id="ws" value={wsName} maxLength={120} onChange={(e) => setWsName(e.target.value)} /></Field>
            <Button loading={workspace.busy} onClick={() => workspace.run(async () => { await patch("/api/v1/workspace", { name: wsName }); await refresh(); }, "Workspace renamed")}>Save</Button>
          </Card>
        )}

        <Card className="space-y-4">
          <h2 className="font-semibold">Password</h2>
          {password.msg && <Alert tone={password.msg.tone}>{password.msg.text}</Alert>}
          <Field label="Current password" htmlFor="cpw"><Input id="cpw" type="password" autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} /></Field>
          <Field label="New password" htmlFor="npw" hint="At least 10 characters"><Input id="npw" type="password" autoComplete="new-password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} /></Field>
          <Button loading={password.busy} disabled={pw.new_password.length < 10} onClick={async () => { if (await password.run(() => post("/api/v1/auth/change-password", pw), "Password changed")) setPw({ current_password: "", new_password: "" }); }}>Change password</Button>
        </Card>

        <Card className="space-y-4" >
          <h2 id="support" className="font-semibold">Contact support</h2>
          {support.msg && <Alert tone={support.msg.tone}>{support.msg.text}</Alert>}
          <Field label="Topic" htmlFor="cat">
            <select id="cat" className="w-full rounded-lg border border-border bg-white px-3 py-2 text-sm" value={ticket.category} onChange={(e) => setTicket({ ...ticket, category: e.target.value })}>
              <option value="support">Question / help</option>
              <option value="bug">Report a problem</option>
              <option value="billing">Billing</option>
              <option value="abuse">Report abuse</option>
            </select>
          </Field>
          <Field label="Subject" htmlFor="subj"><Input id="subj" maxLength={200} value={ticket.subject} onChange={(e) => setTicket({ ...ticket, subject: e.target.value })} /></Field>
          <Field label="Message" htmlFor="msg"><Textarea id="msg" rows={4} maxLength={5000} value={ticket.message} onChange={(e) => setTicket({ ...ticket, message: e.target.value })} /></Field>
          <Button loading={support.busy} disabled={ticket.subject.length < 3 || ticket.message.length < 5} onClick={async () => { if (await support.run(() => post("/api/v1/support", ticket), "Thanks! We'll reply by email.")) { setTicket({ category: "support", subject: "", message: "" }); void tickets.reload(); } }}>Send</Button>
          {!!tickets.data?.length && (
            <ul className="divide-y divide-border border-t border-border pt-2 text-sm">
              {tickets.data.map((t) => (
                <li key={t.id} className="flex items-center justify-between py-2">
                  <span className="truncate">{t.subject}</span>
                  <span className="flex items-center gap-2 text-xs text-muted">{formatDate(t.created_at)} <Badge tone={t.status === "resolved" ? "green" : "yellow"}>{t.status.replace("_", " ")}</Badge></span>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card className="space-y-3 border-red-200">
          <h2 className="font-semibold text-red-700">Delete account</h2>
          <p className="text-sm text-muted">Permanently deletes your account, workspaces you own, connected Instagram accounts (and their stored access), automations and activity. Billing records required by law are kept. This can&apos;t be undone.</p>
          <Button variant="danger" onClick={() => setDel({ open: true, password: "", confirm: "" })}>Delete my account</Button>
        </Card>
      </div>

      <Modal open={del.open} onClose={() => setDel({ ...del, open: false })} title="Delete your account?">
        <div className="space-y-3">
          {danger.msg?.tone === "error" && <Alert tone="error">{danger.msg.text}</Alert>}
          <Field label="Password" htmlFor="dpw"><Input id="dpw" type="password" value={del.password} onChange={(e) => setDel({ ...del, password: e.target.value })} /></Field>
          <Field label='Type "DELETE" to confirm' htmlFor="dconf"><Input id="dconf" value={del.confirm} onChange={(e) => setDel({ ...del, confirm: e.target.value })} /></Field>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setDel({ ...del, open: false })}>Cancel</Button>
            <Button
              variant="danger"
              loading={danger.busy}
              disabled={del.confirm !== "DELETE" || !del.password}
              onClick={async () => {
                if (await danger.run(() => post("/api/v1/auth/delete-account", { password: del.password, confirm: del.confirm }), "Deleted")) {
                  await refresh();
                  router.push("/");
                }
              }}
            >
              Delete permanently
            </Button>
          </div>
        </div>
      </Modal>
    </>
  );
}
