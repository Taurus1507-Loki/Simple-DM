export type Workspace = { id: string; name: string; role: string; status: string; onboarding_completed: boolean };

export type User = {
  id: string;
  email: string;
  full_name: string;
  email_verified: boolean;
  is_platform_admin: boolean;
  workspaces: Workspace[];
};

export type Plan = {
  code: string;
  name: string;
  description: string;
  price_monthly_paise: number;
  price_yearly_paise: number | null;
  currency: string;
  dm_limit: number;
  account_limit: number;
  active_rule_limit: number;
  history_days: number;
  features: string[];
};

export type IgAccount = {
  id: string;
  ig_user_id: string;
  username: string;
  profile_picture_url: string | null;
  account_type: string | null;
  status: "active" | "reauth_required" | "disconnected";
  status_reason: string | null;
  health: string;
  is_mock: boolean;
  webhook_subscribed: boolean;
  token_expires_in_days: number | null;
  connected_at: string | null;
};

export type Media = {
  id: string;
  meta_media_id: string;
  caption: string | null;
  media_type: string | null;
  media_product_type: string | null;
  permalink: string | null;
  thumbnail_url: string | null;
  posted_at: string | null;
  rule: { id: string; name: string; status: string } | null;
};

export type RuleStats = { matched: number; skipped: number; dms_sent: number; dms_failed: number; replies_sent: number };

export type Rule = {
  id: string;
  name: string;
  status: "active" | "paused" | "archived";
  paused_reason: string | null;
  trigger_type: "keyword" | "any";
  match_mode: "exact" | "whole_word" | "contains";
  keywords: string[];
  dm_enabled: boolean;
  dm_message: string;
  link_url: string | null;
  link_label: string | null;
  reply_enabled: boolean;
  reply_variations: string[];
  dedupe_scope: "per_media" | "per_comment";
  revision: number;
  created_at: string;
  updated_at: string;
  media: { id: string; caption: string | null; thumbnail_url: string | null; media_product_type: string | null; permalink: string | null } | null;
  account: { id: string; username: string; status: string; is_mock: boolean } | null;
  stats: RuleStats;
};

export type Delivery = {
  action: "private_reply" | "public_reply";
  state: string;
  attempts: number;
  error_code: string | null;
  error_message: string | null;
  sent_at: string | null;
};

export type ActivityItem = {
  id: string;
  received_at: string;
  state: string;
  skip_reason: string | null;
  commenter_username: string | null;
  text: string | null;
  rule_id: string | null;
  rule_name: string | null;
  simulated: boolean;
  deliveries: Delivery[];
};

export type Usage = {
  plan: { code: string; name: string };
  subscription_status: string;
  period_start: string;
  period_end: string;
  dm_limit: number;
  dm_used: number;
  dm_reserved: number;
  dm_blocked: number;
  percent: number;
  accounts_used: number;
  accounts_limit: number;
  active_rules_used: number;
  active_rules_limit: number;
  history_days: number;
};
