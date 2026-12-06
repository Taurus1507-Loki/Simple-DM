"use client";

import { Check, Camera as Instagram, Plus, X } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { Alert, Badge, Button, ButtonLink, Card, EmptyState, Field, Input, MediaThumb, Spinner, Switch, Textarea } from "@/components/ui";
import { api, patch, post } from "@/lib/api";
import { cn, reasonText } from "@/lib/format";
import type { IgAccount, Media, Rule } from "@/lib/types";
import { useApi } from "@/lib/use-api";

type FormState = {
  name: string;
  trigger_type: "keyword" | "any";
  match_mode: "exact" | "whole_word" | "contains";
  keywords: string[];
  dm_enabled: boolean;
  dm_message: string;
  link_url: string;
  link_label: string;
  reply_enabled: boolean;
  reply_variations: string[];
  dedupe_scope: "per_media" | "per_comment";
};

const DEFAULTS: FormState = {
  name: "",
  trigger_type: "keyword",
  match_mode: "whole_word",
  keywords: ["LINK"],
  dm_enabled: true,
  dm_message: "Hey! Thanks for commenting 💜 Here's the link you asked for:",
  link_url: "",
  link_label: "",
  reply_enabled: true,
  reply_variations: ["Sent! Check your DMs 💌", "Just messaged you! 📩"],
  dedupe_scope: "per_media",
};

const MATCH_MODES = [
  { value: "whole_word", label: "Whole word", help: "LINK matches “link please”, not “blink” (recommended)" },
  { value: "exact", label: "Exact", help: "The whole comment must be the keyword" },
  { value: "contains", label: "Contains", help: "Matches anywhere, even inside words" },
] as const;

function validate(f: FormState, mediaId: string | null): string | null {
  if (!mediaId) return "Choose a post or Reel";
  if (!f.name.trim()) return "Give this automation a name";
  if (f.trigger_type === "keyword" && f.keywords.length === 0) return "Add at least one keyword";
  if (!f.dm_enabled && !f.reply_enabled) return "Turn on the DM, the public reply, or both";
  if (f.dm_enabled && !f.dm_message.trim()) return "Write your DM message";
  if (f.link_url && !/^https?:\/\/\S+\.\S+/.test(f.link_url)) return "Links must start with http:// or https://";
  if (f.reply_enabled && f.reply_variations.filter((r) => r.trim()).length === 0) return "Add at least one public reply";
  return null;
}

function KeywordInput({ keywords, onChange }: { keywords: string[]; onChange: (k: string[]) => void }) {
  const [draft, setDraft] = useState("");
  const add = () => {
    const parts = draft.split(",").map((p) => p.trim()).filter(Boolean);
    const next = [...keywords];
    for (const p of parts) if (!next.some((k) => k.toLowerCase() === p.toLowerCase()) && next.length < 20) next.push(p);
    onChange(next);
    setDraft("");
  };
  return (
    <div>
      <div className="flex gap-2">
        <Input
          value={draft}
          placeholder="Type a keyword and press Enter"
          maxLength={100}
          aria-label="Add keyword"
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === ",") {
              e.preventDefault();
              add();
            }
          }}
        />
        <Button type="button" variant="secondary" onClick={add} aria-label="Add keyword"><Plus className="h-4 w-4" /></Button>
      </div>
      <div className="mt-2 flex flex-wrap gap-2">
        {keywords.map((k) => (
          <span key={k} className="inline-flex items-center gap-1 rounded-full bg-brand-soft px-3 py-1 text-sm font-medium text-violet-800">
            {k}
            <button type="button" aria-label={`Remove ${k}`} onClick={() => onChange(keywords.filter((x) => x !== k))}><X className="h-3.5 w-3.5" /></button>
          </span>
        ))}
      </div>
    </div>
  );
}

function PhonePreview({ f, media }: { f: FormState; media: Media | null }) {
  const dm = f.dm_message.trim() + (f.link_url && !f.dm_message.includes(f.link_url) ? `\n\n${f.link_label ? f.link_label + ": " : ""}${f.link_url}` : "");
  return (
    <div className="mx-auto w-full max-w-xs rounded-[2rem] border border-border bg-white p-3 shadow-lg" aria-label="Message preview">
      <div className="rounded-2xl bg-zinc-50 p-3">
        <div className="flex items-center gap-2">
          <MediaThumb url={media?.thumbnail_url} kind={media?.media_product_type} className="h-10 w-10" />
          <p className="line-clamp-2 text-xs text-muted">{media?.caption ?? "Choose a post"}</p>
        </div>
        <div className="mt-3 text-xs">
          <p className="rounded-xl bg-white px-2.5 py-1.5 shadow-sm"><b>a_follower</b> {f.trigger_type === "any" ? "Love this! 😍" : `${f.keywords[0] ?? "LINK"} please`}</p>
          {f.reply_enabled && f.reply_variations[0] && (
            <p className="ml-6 mt-1.5 rounded-xl bg-white px-2.5 py-1.5 text-zinc-600 shadow-sm"><b className="text-foreground">you</b> {f.reply_variations[0]}</p>
          )}
        </div>
      </div>
      <div className="mt-3 min-h-24 rounded-2xl bg-zinc-50 p-3">
        <p className="mb-2 text-[11px] font-medium text-muted">Direct message</p>
        {f.dm_enabled ? (
          <p className="max-w-[90%] whitespace-pre-wrap break-words rounded-2xl rounded-bl-sm bg-brand px-3 py-2 text-xs text-white">{dm || "Your message…"}</p>
        ) : (
          <p className="text-xs text-muted">DM is turned off</p>
        )}
      </div>
      <p className="mt-2 text-center text-[10px] text-muted">Preview only — nothing is sent</p>
    </div>
  );
}

function Tester({ f }: { f: FormState }) {
  const [text, setText] = useState("");
  const [result, setResult] = useState<{ matched: boolean; reason: string | null; keyword: string | null } | null>(null);
  useEffect(() => {
    if (!text.trim()) return;
    const ctrl = new AbortController();
    const t = setTimeout(() => {
      api<{ match: typeof result }>("/api/v1/rules/preview", {
        method: "POST",
        signal: ctrl.signal,
        body: { name: "preview", trigger_type: f.trigger_type, match_mode: f.match_mode, keywords: f.trigger_type === "keyword" ? (f.keywords.length ? f.keywords : ["x"]) : [], dm_enabled: true, dm_message: "x", test_comment: text },
      })
        .then((r) => setResult(r.match))
        .catch(() => undefined);
    }, 300);
    return () => {
      clearTimeout(t);
      ctrl.abort();
    };
  }, [text, f.trigger_type, f.match_mode, f.keywords]);
  return (
    <Field label="Test a comment" htmlFor="tester" hint="Type a sample comment to check if it would trigger this automation">
      <Input id="tester" value={text} onChange={(e) => setText(e.target.value)} placeholder="e.g. link pls 🙏" />
      {result && text.trim() && (
        <p className={cn("mt-1 text-sm font-medium", result.matched ? "text-emerald-700" : "text-zinc-500")}>
          {result.matched ? `✓ Would trigger${result.keyword ? ` (matched “${result.keyword}”)` : ""}` : `✗ Would not trigger — ${reasonText(result.reason)}`}
        </p>
      )}
    </Field>
  );
}

function MediaPicker({ selected, onSelect }: { selected: string | null; onSelect: (m: Media) => void }) {
  const { data: accounts, loading } = useApi<IgAccount[]>("/api/v1/accounts");
  const active = accounts?.filter((a) => a.status === "active") ?? [];
  const [accountId, setAccountId] = useState<string | null>(null);
  const effective = accountId ?? active[0]?.id ?? null;
  const { data: media, loading: mediaLoading, error } = useApi<Media[]>(effective ? `/api/v1/accounts/${effective}/media` : null);

  if (loading) return <Spinner />;
  if (!active.length)
    return <EmptyState icon={<Instagram className="h-8 w-8" />} title="Connect Instagram first" action={<ButtonLink href="/app/accounts">Connect account</ButtonLink>} />;
  return (
    <div>
      {active.length > 1 && (
        <div className="mb-3 flex flex-wrap gap-2">
          {active.map((a) => (
            <button key={a.id} type="button" onClick={() => setAccountId(a.id)} className={cn("rounded-full border px-3 py-1 text-sm", effective === a.id ? "border-brand bg-brand-soft text-violet-800" : "border-border")}>
              @{a.username}
            </button>
          ))}
        </div>
      )}
      {active.find((a) => a.id === effective)?.is_mock && <p className="mb-2 text-xs text-sky-700">Demo account: these are sample posts, not real Instagram media.</p>}
      {mediaLoading ? (
        <Spinner label="Loading posts" />
      ) : error ? (
        <Alert tone="error">{error}</Alert>
      ) : !media?.length ? (
        <EmptyState title="No posts found" description="Post a Reel on Instagram, then click Refresh posts on the Accounts page." />
      ) : (
        <div className="grid grid-cols-3 gap-2 sm:grid-cols-4 lg:grid-cols-6">
          {media.map((m) => {
            const taken = m.rule?.status === "active";
            return (
              <button
                key={m.id}
                type="button"
                onClick={() => onSelect(m)}
                aria-pressed={selected === m.id}
                className={cn("relative rounded-lg text-left ring-offset-2 transition", selected === m.id ? "ring-2 ring-brand" : "hover:opacity-90")}
              >
                <MediaThumb url={m.thumbnail_url} caption={m.caption} kind={m.media_product_type} />
                {selected === m.id && <span className="absolute right-1.5 top-1.5 rounded-full bg-brand p-0.5 text-white"><Check className="h-3 w-3" /></span>}
                {taken && <span className="absolute inset-x-1 bottom-1 rounded bg-black/60 px-1 py-0.5 text-center text-[10px] text-white">Has automation</span>}
                <p className="mt-1 line-clamp-2 text-[11px] text-muted">{m.caption}</p>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function RuleEditor({ existing }: { existing?: Rule }) {
  const router = useRouter();
  const [f, setF] = useState<FormState>(() =>
    existing
      ? {
          name: existing.name,
          trigger_type: existing.trigger_type,
          match_mode: existing.match_mode,
          keywords: existing.keywords,
          dm_enabled: existing.dm_enabled,
          dm_message: existing.dm_message,
          link_url: existing.link_url ?? "",
          link_label: existing.link_label ?? "",
          reply_enabled: existing.reply_enabled,
          reply_variations: existing.reply_variations.length ? existing.reply_variations : [""],
          dedupe_scope: existing.dedupe_scope,
        }
      : DEFAULTS,
  );
  const [media, setMedia] = useState<Media | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const set = <K extends keyof FormState>(k: K, v: FormState[K]) => setF((p) => ({ ...p, [k]: v }));
  const mediaId = existing?.media?.id ?? media?.id ?? null;
  const previewMedia = useMemo<Media | null>(
    () => media ?? (existing?.media ? { ...existing.media, meta_media_id: "", media_type: null, posted_at: null, rule: null } : null),
    [media, existing],
  );

  const save = async (activate: boolean) => {
    const problem = validate(f, mediaId);
    if (problem) return setError(problem);
    setSaving(true);
    setError(null);
    const body = {
      ...f,
      keywords: f.trigger_type === "keyword" ? f.keywords : [],
      link_url: f.link_url.trim() || null,
      link_label: f.link_label.trim() || null,
      reply_variations: f.reply_enabled ? f.reply_variations.filter((r) => r.trim()) : [],
      dm_message: f.dm_enabled ? f.dm_message : "",
    };
    try {
      if (existing) {
        await patch(`/api/v1/rules/${existing.id}`, body);
        if (activate && existing.status !== "active") await post(`/api/v1/rules/${existing.id}/activate`);
        router.push(`/app/automations/${existing.id}`);
      } else {
        const rule = await post<Rule>("/api/v1/rules", { ...body, media_id: mediaId, activate });
        router.push(`/app/automations/${rule.id}?created=1`);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't save");
      setSaving(false);
    }
  };

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
      <div className="space-y-6">
        {!existing && (
          <Card>
            <h2 className="font-semibold">1. Choose a post or Reel</h2>
            <p className="mb-4 text-sm text-muted">Only new comments on this post will trigger the automation.</p>
            <MediaPicker
              selected={media?.id ?? null}
              onSelect={(m) => {
                setMedia(m);
                if (!f.name) set("name", (m.caption ?? "My automation").replace(/^\[DEMO\]\s*/, "").slice(0, 40));
              }}
            />
          </Card>
        )}

        <Card className="space-y-4">
          <h2 className="font-semibold">{existing ? "Trigger" : "2. When someone comments…"}</h2>
          <Field label="Automation name" htmlFor="name">
            <Input id="name" value={f.name} maxLength={120} onChange={(e) => set("name", e.target.value)} placeholder="e.g. Budget outfit Reel" />
          </Field>
          <div className="grid grid-cols-2 gap-2" role="radiogroup" aria-label="Trigger">
            {[
              { v: "keyword", t: "Specific keywords", d: "Reply when the comment includes a keyword" },
              { v: "any", t: "Any comment", d: "Reply to every comment on this post" },
            ].map((o) => (
              <button key={o.v} type="button" role="radio" aria-checked={f.trigger_type === o.v} onClick={() => set("trigger_type", o.v as FormState["trigger_type"])} className={cn("rounded-lg border p-3 text-left", f.trigger_type === o.v ? "border-brand bg-brand-soft/50" : "border-border")}>
                <p className="text-sm font-medium">{o.t}</p>
                <p className="text-xs text-muted">{o.d}</p>
              </button>
            ))}
          </div>
          {f.trigger_type === "keyword" && (
            <>
              <Field label="Keywords" hint="Not case-sensitive. Add up to 20.">
                <KeywordInput keywords={f.keywords} onChange={(k) => set("keywords", k)} />
              </Field>
              <Field label="Matching">
                <div className="space-y-2">
                  {MATCH_MODES.map((m) => (
                    <label key={m.value} className="flex cursor-pointer items-start gap-2 text-sm">
                      <input type="radio" name="match" className="mt-1" checked={f.match_mode === m.value} onChange={() => set("match_mode", m.value)} />
                      <span><span className="font-medium">{m.label}</span> <span className="text-muted">— {m.help}</span></span>
                    </label>
                  ))}
                </div>
              </Field>
            </>
          )}
          <Tester f={f} />
        </Card>

        <Card className="space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="font-semibold">{existing ? "Private DM" : "3. Send a private DM"}</h2>
              <p className="text-sm text-muted">Sent once per person per post.</p>
            </div>
            <Switch checked={f.dm_enabled} onChange={(v) => set("dm_enabled", v)} label="Send private DM" />
          </div>
          {f.dm_enabled && (
            <>
              <Field label="Message" htmlFor="dm" hint={`${f.dm_message.length}/900 characters`}>
                <Textarea id="dm" rows={4} maxLength={900} value={f.dm_message} onChange={(e) => set("dm_message", e.target.value)} />
              </Field>
              <div className="grid gap-4 sm:grid-cols-[1fr_180px]">
                <Field label="Link (optional)" htmlFor="link" hint="Product, affiliate or download link">
                  <Input id="link" type="url" inputMode="url" placeholder="https://" value={f.link_url} onChange={(e) => set("link_url", e.target.value)} />
                </Field>
                <Field label="Link label" htmlFor="label">
                  <Input id="label" maxLength={80} placeholder="Shop here" value={f.link_label} onChange={(e) => set("link_label", e.target.value)} />
                </Field>
              </div>
            </>
          )}
        </Card>

        <Card className="space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="font-semibold">Public reply</h2>
              <p className="text-sm text-muted">{f.dm_enabled ? "Posted only after the DM is delivered." : "Posted under the comment."}</p>
            </div>
            <Switch checked={f.reply_enabled} onChange={(v) => set("reply_enabled", v)} label="Post public reply" />
          </div>
          {f.reply_enabled && (
            <div className="space-y-2">
              {f.reply_variations.map((r, i) => (
                <div key={i} className="flex gap-2">
                  <Input aria-label={`Reply variation ${i + 1}`} value={r} maxLength={300} onChange={(e) => set("reply_variations", f.reply_variations.map((x, j) => (j === i ? e.target.value : x)))} />
                  {f.reply_variations.length > 1 && (
                    <Button type="button" variant="ghost" aria-label="Remove variation" onClick={() => set("reply_variations", f.reply_variations.filter((_, j) => j !== i))}><X className="h-4 w-4" /></Button>
                  )}
                </div>
              ))}
              {f.reply_variations.length < 10 && (
                <Button type="button" variant="secondary" onClick={() => set("reply_variations", [...f.reply_variations, ""])}><Plus className="h-4 w-4" /> Add variation</Button>
              )}
              <p className="text-xs text-muted">We pick one at random each time so replies look natural.</p>
            </div>
          )}
        </Card>

        <Card>
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" className="mt-1" checked={f.dedupe_scope === "per_comment"} onChange={(e) => set("dedupe_scope", e.target.checked ? "per_comment" : "per_media")} />
            <span><span className="font-medium">Allow repeat DMs to the same person</span> <span className="text-muted">— Instagram still allows only one private reply per comment. Leave off to send each person one DM per post (recommended).</span></span>
          </label>
        </Card>

        {error && <Alert tone="error">{error}</Alert>}
        <div className="flex flex-wrap justify-end gap-2">
          <Button variant="secondary" onClick={() => save(false)} loading={saving}>{existing ? "Save" : "Save as paused"}</Button>
          <Button onClick={() => save(true)} loading={saving}>{existing && existing.status === "active" ? "Save changes" : "Save & activate"}</Button>
        </div>
      </div>
      <div className="lg:sticky lg:top-6 lg:self-start">
        <p className="mb-2 flex items-center gap-2 text-sm font-medium">Live preview {existing?.account?.is_mock && <Badge tone="blue">Demo</Badge>}</p>
        <PhonePreview f={f} media={previewMedia} />
      </div>
    </div>
  );
}
