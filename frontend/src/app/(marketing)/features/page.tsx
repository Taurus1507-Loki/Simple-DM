import { Activity, Copy, Eye, Filter, Languages, Link2, Lock, MessageCircle, PauseCircle, RefreshCcw, ShieldCheck, Users } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Features" };

const features = [
  { icon: Filter, title: "Smart keyword matching", body: "Whole-word matching means LINK triggers on “link pls” but never on “blink”. Exact and contains modes too, or reply to every comment." },
  { icon: Languages, title: "Works in your language", body: "Unicode-aware matching handles Hindi, Telugu, Tamil, emoji and full-width text correctly." },
  { icon: MessageCircle, title: "Private DM + public reply", body: "Send your link privately and optionally reply publicly. The public “check your DM” reply only goes out if the DM succeeded." },
  { icon: Copy, title: "Reply variations", body: "Add several public replies; we rotate them so your comment section looks natural." },
  { icon: Link2, title: "Product & affiliate links", body: "Paste any http(s) link. We never open or modify your links." },
  { icon: Eye, title: "Live preview & tester", body: "See exactly what followers will receive, and test a sample comment before going live." },
  { icon: Users, title: "One DM per person", body: "Each follower gets your DM once per post, even if they comment ten times." },
  { icon: Activity, title: "Activity log", body: "Every comment, match, DM and failure with a plain-English reason." },
  { icon: PauseCircle, title: "Pause anytime", body: "Pause, resume, edit or duplicate automations in one tap." },
  { icon: RefreshCcw, title: "Automatic retries", body: "If Instagram is busy we retry safely with backoff, without ever double-sending." },
  { icon: Lock, title: "Your account stays yours", body: "Official Instagram login. No passwords, no browser bots, tokens encrypted at rest." },
  { icon: ShieldCheck, title: "Respects Instagram rules", body: "Only replies to people who commented, within Instagram's 7-day window, under conservative rate limits." },
];

export default function FeaturesPage() {
  return (
    <div className="mx-auto max-w-6xl px-4 py-16">
      <h1 className="text-3xl font-semibold tracking-tight">Everything you need, nothing you don&apos;t</h1>
      <p className="mt-2 max-w-2xl text-zinc-600">CommentLink does one job well: deliver your link to people who ask for it in the comments.</p>
      <div className="mt-10 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
        {features.map(({ icon: Icon, title, body }) => (
          <div key={title} className="rounded-xl border border-border bg-white p-6">
            <Icon className="h-5 w-5 text-brand" aria-hidden />
            <h2 className="mt-3 font-semibold">{title}</h2>
            <p className="mt-1 text-sm text-zinc-600">{body}</p>
          </div>
        ))}
      </div>
      <div className="mt-12 rounded-xl bg-brand p-8 text-center text-white">
        <h2 className="text-xl font-semibold">Ready to try it on your next Reel?</h2>
        <Link href="/register" className="mt-4 inline-block rounded-lg bg-white px-5 py-2.5 font-medium text-violet-800">Start free</Link>
      </div>
    </div>
  );
}
