import { CheckCircle2, Clock, MessageCircle, MinusCircle, Reply, XCircle } from "lucide-react";
import { Badge, type Tone } from "@/components/ui";
import { reasonText, timeAgo } from "@/lib/format";
import type { ActivityItem, Delivery } from "@/lib/types";

const deliveryTone: Record<string, Tone> = {
  accepted: "green",
  failed: "red",
  unknown: "yellow",
  skipped: "gray",
  pending: "blue",
  retry_wait: "yellow",
  sending: "blue",
};
const deliveryLabel: Record<string, string> = {
  accepted: "sent",
  retry_wait: "retrying",
  unknown: "unconfirmed",
};

function DeliveryBadge({ d }: { d: Delivery }) {
  const Icon = d.action === "private_reply" ? MessageCircle : Reply;
  return (
    <Badge tone={deliveryTone[d.state] ?? "gray"} className="gap-1">
      <Icon className="h-3 w-3" aria-hidden />
      {d.action === "private_reply" ? "DM" : "Reply"} {deliveryLabel[d.state] ?? d.state}
    </Badge>
  );
}

function StateIcon({ item }: { item: ActivityItem }) {
  if (item.state === "complete") return <CheckCircle2 className="h-5 w-5 text-emerald-600" aria-label="Completed" />;
  if (item.state === "failed") return <XCircle className="h-5 w-5 text-red-600" aria-label="Failed" />;
  if (item.state === "skipped") return <MinusCircle className="h-5 w-5 text-zinc-400" aria-label="Skipped" />;
  return <Clock className="h-5 w-5 text-sky-600" aria-label="In progress" />;
}

export function ActivityList({ items }: { items: ActivityItem[] }) {
  return (
    <ul className="divide-y divide-border">
      {items.map((it) => {
        const failed = it.deliveries.find((d) => d.state === "failed" || d.state === "unknown");
        return (
          <li key={it.id} className="flex gap-3 py-3">
            <StateIcon item={it} />
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
                <span className="font-medium">@{it.commenter_username ?? "unknown"}</span>
                {it.rule_name && <span className="text-muted">on {it.rule_name}</span>}
                {it.simulated && <Badge tone="blue">Simulated</Badge>}
                <span className="ml-auto text-xs text-muted">{timeAgo(it.received_at)}</span>
              </div>
              {it.text && <p className="mt-0.5 truncate text-sm text-zinc-600">“{it.text}”</p>}
              <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                {it.deliveries.map((d) => (
                  <DeliveryBadge key={d.action} d={d} />
                ))}
                {it.state === "skipped" && <span className="text-xs text-muted">{reasonText(it.skip_reason)}</span>}
                {failed?.error_message && <span className="text-xs text-red-600">{failed.error_message}</span>}
              </div>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
