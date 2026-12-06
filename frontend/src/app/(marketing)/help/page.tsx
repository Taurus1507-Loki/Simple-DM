import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Help centre" };

const sections: { title: string; items: [string, string][] }[] = [
  {
    title: "Getting started",
    items: [
      ["Which Instagram accounts work?", "Professional accounts (Creator or Business). Personal accounts can be switched to Professional for free in the Instagram app under Settings → Account type and tools."],
      ["Do you need my Instagram password?", "No. You connect through Instagram's official login page. We never see or store your password."],
      ["Why didn't my old comments get a DM?", "Automations only react to new comments that arrive after you switch them on. Instagram also only allows a private reply within 7 days of a comment."],
    ],
  },
  {
    title: "Automations",
    items: [
      ["What's the difference between matching modes?", "Whole word: LINK matches “link please” but not “blink” (recommended). Exact: the whole comment must be the keyword. Contains: matches anywhere, even inside other words."],
      ["Will someone get my DM twice?", "No. By default each person receives your DM once per post, however many times they comment."],
      ["Why does the public reply say “check your DM” only sometimes?", "We only post the public reply after Instagram accepts the DM, so followers are never told to check a message that wasn't sent."],
      ["Where do my DMs appear for followers?", "Usually in their Message Requests folder if they don't follow you or haven't messaged you before."],
    ],
  },
  {
    title: "Troubleshooting",
    items: [
      ["My account says “Reconnect required”", "Instagram access expired or was removed. Open Accounts and click Reconnect. Your automations are kept and resume once reconnected."],
      ["A DM shows as failed", "Open Activity to see the reason. Common causes: the comment was deleted, the commenter restricts messages, or Instagram limits were hit."],
      ["I hit my monthly limit", "New sends pause until your next cycle. Upgrade on the Billing page to continue immediately."],
    ],
  },
];

export default function HelpPage() {
  return (
    <div className="mx-auto max-w-3xl px-4 py-16">
      <h1 className="text-3xl font-semibold tracking-tight">Help centre</h1>
      <p className="mt-2 text-zinc-600">
        Can&apos;t find an answer? Signed-in users can contact support from{" "}
        <Link href="/app/settings#support" className="text-brand underline">Settings → Support</Link>.
      </p>
      {sections.map((s) => (
        <section key={s.title} className="mt-10">
          <h2 className="text-lg font-semibold">{s.title}</h2>
          <div className="mt-3 divide-y divide-border rounded-xl border border-border bg-white">
            {s.items.map(([q, a]) => (
              <details key={q} className="group p-5">
                <summary className="cursor-pointer font-medium">{q}</summary>
                <p className="mt-2 text-sm text-zinc-600">{a}</p>
              </details>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
