import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export const cn = (...inputs: ClassValue[]) => twMerge(clsx(inputs));

export function formatINR(paise: number | null | undefined): string {
  if (paise == null) return "—";
  const rupees = paise / 100;
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: rupees % 1 === 0 ? 0 : 2,
  }).format(rupees);
}

export const formatNumber = (n: number) => new Intl.NumberFormat("en-IN").format(n);

export function formatDate(iso: string | null | undefined, withTime = false): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    ...(withTime ? { hour: "numeric", minute: "2-digit" } : {}),
  });
}

export function timeAgo(iso: string): string {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

// Human-readable explanations for skip/failure reasons shown to creators.
export const REASONS: Record<string, string> = {
  no_keyword_match: "Comment didn't contain a trigger keyword",
  no_active_rule: "No active automation on this post",
  rule_disabled: "Automation is paused",
  self_comment: "Your own comment (ignored)",
  empty_text: "Comment had no text",
  duplicate_recipient: "Already sent this person a DM for this post",
  quota_exhausted: "Monthly DM limit reached — upgrade to keep sending",
  reply_window_expired: "Comment older than 7 days (Instagram limit)",
  no_actions_enabled: "Neither DM nor public reply is enabled",
  account_disconnected: "Instagram account is disconnected",
  dead_letter: "Processing failed repeatedly",
  dm_failed: "Instagram rejected the DM",
  dm_unknown: "Delivery status unknown (not retried to avoid duplicates)",
  dm_skipped: "DM was not sent",
  rule_paused: "Automation was paused before sending",
  account_inactive: "Instagram account needs reconnecting",
  dm_not_accepted: "Skipped because the DM did not go through",
};

export const reasonText = (r: string | null | undefined) => (r ? (REASONS[r] ?? r.replaceAll("_", " ")) : "");
