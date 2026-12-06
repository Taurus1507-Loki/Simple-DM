"use client";

import { Download, MessageSquare } from "lucide-react";
import { useState } from "react";
import { ActivityList } from "@/components/activity-list";
import { Alert, Button, Card, EmptyState, PageHeader, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { cn } from "@/lib/format";
import type { ActivityItem } from "@/lib/types";
import { useApi } from "@/lib/use-api";

const FILTERS = [
  { v: "", label: "All" },
  { v: "complete", label: "Sent" },
  { v: "failed", label: "Failed" },
  { v: "skipped", label: "Skipped" },
];

type Page = { items: ActivityItem[]; next_cursor: string | null };

const pagePath = (state: string, cursor?: string) => {
  const q = new URLSearchParams({ limit: "25" });
  if (state) q.set("state", state);
  if (cursor) q.set("cursor", cursor);
  return `/api/v1/activity?${q}`;
};

export default function ActivityPage() {
  const [state, setState] = useState("");
  const first = useApi<Page>(pagePath(state));
  // Additional pages loaded with keyset cursors; reset whenever the filter changes.
  const [more, setMore] = useState<Page[]>([]);
  const [loadingMore, setLoadingMore] = useState(false);
  const [moreError, setMoreError] = useState<string | null>(null);

  const pages = first.data ? [first.data, ...more] : [];
  const items = pages.flatMap((p) => p.items);
  const cursor = pages.length ? pages[pages.length - 1].next_cursor : null;

  const changeFilter = (v: string) => {
    setMore([]);
    setState(v);
  };

  const loadMore = async () => {
    if (!cursor) return;
    setLoadingMore(true);
    try {
      const page = await api<Page>(pagePath(state, cursor));
      setMore((m) => [...m, page]);
      setMoreError(null);
    } catch (e) {
      setMoreError(e instanceof Error ? e.message : "Couldn't load more");
    } finally {
      setLoadingMore(false);
    }
  };

  return (
    <>
      <PageHeader
        title="Activity"
        description="Every comment we received and what happened. Comment text is removed automatically after your plan's history window."
        actions={
          <a href="/api/v1/activity/export" className="inline-flex items-center gap-2 rounded-lg border border-border bg-white px-4 py-2 text-sm font-medium hover:bg-zinc-50">
            <Download className="h-4 w-4" aria-hidden /> Export CSV
          </a>
        }
      />
      <div className="mb-4 flex gap-1 rounded-lg border border-border bg-white p-1 text-sm sm:inline-flex" role="tablist">
        {FILTERS.map((f) => (
          <button key={f.v} role="tab" aria-selected={state === f.v} onClick={() => changeFilter(f.v)} className={cn("flex-1 rounded-md px-3 py-1.5", state === f.v ? "bg-brand text-white" : "text-zinc-600")}>
            {f.label}
          </button>
        ))}
      </div>
      {(first.error || moreError) && <div className="mb-4"><Alert tone="error">{first.error ?? moreError}</Alert></div>}
      <Card>
        {first.loading && !first.data ? (
          <Spinner />
        ) : !items.length ? (
          <EmptyState icon={<MessageSquare className="h-8 w-8" />} title="Nothing here yet" description="Comments on posts with automations will appear here in real time." />
        ) : (
          <>
            <ActivityList items={items} />
            {cursor && (
              <div className="mt-4 flex justify-center">
                <Button variant="secondary" loading={loadingMore} onClick={loadMore}>Load more</Button>
              </div>
            )}
          </>
        )}
      </Card>
    </>
  );
}
