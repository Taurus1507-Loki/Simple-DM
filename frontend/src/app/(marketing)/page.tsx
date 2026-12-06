import { ArrowRight, BadgeIndianRupee, CheckCircle2, MessageSquareText, ShieldCheck, Sparkles, Zap } from "lucide-react";
import Link from "next/link";
import { PricingTable } from "@/components/pricing-table";

const steps = [
  { title: "Connect Instagram", body: "Log in with Instagram's official login. We never ask for your password." },
  { title: "Pick a Reel or post", body: "Choose the post you're promoting and the words people should comment, like LINK or PRICE." },
  { title: "Write your DM", body: "Paste your product or affiliate link. Preview it, switch it on, done." },
];

export default function Home() {
  return (
    <>
      <section className="relative overflow-hidden">
        <div className="absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_top,_#ede9fe,_transparent_60%)]" />
        <div className="mx-auto grid max-w-6xl items-center gap-12 px-4 py-16 md:grid-cols-2 md:py-24">
          <div>
            <p className="inline-flex items-center gap-1.5 rounded-full bg-brand-soft px-3 py-1 text-xs font-medium text-violet-800">
              <Sparkles className="h-3.5 w-3.5" aria-hidden /> Built for Indian creators
            </p>
            <h1 className="mt-4 text-4xl font-semibold tracking-tight text-balance md:text-5xl">
              Turn every “LINK pls” comment into a DM with your product link
            </h1>
            <p className="mt-4 text-lg text-zinc-600">
              CommentLink replies automatically when followers comment a keyword on your Reels and posts — so you never miss a
              sale while you sleep.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link href="/register" className="inline-flex items-center gap-2 rounded-lg bg-brand px-5 py-3 font-medium text-white hover:bg-violet-800">
                Start free <ArrowRight className="h-4 w-4" aria-hidden />
              </Link>
              <Link href="/features" className="rounded-lg border border-border bg-white px-5 py-3 font-medium hover:bg-zinc-50">
                See how it works
              </Link>
            </div>
            <ul className="mt-6 flex flex-wrap gap-x-5 gap-y-2 text-sm text-zinc-600">
              {["Free plan, no card", "Setup in 2 minutes", "Official Instagram API"].map((t) => (
                <li key={t} className="flex items-center gap-1.5">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden /> {t}
                </li>
              ))}
            </ul>
          </div>
          <div className="mx-auto w-full max-w-sm rounded-[2rem] border border-border bg-white p-4 shadow-xl" aria-label="Example conversation">
            <div className="rounded-2xl bg-zinc-50 p-4">
              <p className="text-xs font-medium text-muted">Comment on your Reel</p>
              <div className="mt-2 flex gap-2">
                <div className="h-8 w-8 shrink-0 rounded-full bg-gradient-to-br from-amber-300 to-pink-400" />
                <p className="rounded-2xl bg-white px-3 py-2 text-sm shadow-sm">
                  <span className="font-semibold">priya.styles</span> LINK please 😍
                </p>
              </div>
              <div className="mt-2 ml-10 rounded-2xl bg-white px-3 py-2 text-sm text-zinc-600 shadow-sm">
                <span className="font-semibold text-foreground">you</span> Sent! Check your DMs 💌
              </div>
            </div>
            <div className="mt-4 rounded-2xl bg-zinc-50 p-4">
              <p className="text-xs font-medium text-muted">Direct message</p>
              <div className="mt-2 max-w-[85%] rounded-2xl rounded-bl-sm bg-brand px-3 py-2 text-sm text-white">
                Thanks for commenting! Here&apos;s the outfit: <span className="underline">example.com/kurta</span>
              </div>
            </div>
            <p className="mt-3 text-center text-[11px] text-muted">Illustration</p>
          </div>
        </div>
      </section>

      <section className="border-y border-border bg-white">
        <div className="mx-auto max-w-6xl px-4 py-16">
          <h2 className="text-center text-2xl font-semibold tracking-tight">Live in three steps</h2>
          <ol className="mt-10 grid gap-6 md:grid-cols-3">
            {steps.map((s, i) => (
              <li key={s.title} className="rounded-xl border border-border p-6">
                <span className="flex h-8 w-8 items-center justify-center rounded-full bg-brand-soft text-sm font-semibold text-violet-800">{i + 1}</span>
                <h3 className="mt-4 font-semibold">{s.title}</h3>
                <p className="mt-1 text-sm text-zinc-600">{s.body}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section className="mx-auto grid max-w-6xl gap-6 px-4 py-16 md:grid-cols-4">
        {[
          { icon: MessageSquareText, title: "Keyword or any comment", body: "Exact, whole-word or contains matching. Works with Hindi, Telugu and emoji." },
          { icon: Zap, title: "Reliable delivery", body: "Retries, duplicate protection and a clear log of every comment and DM." },
          { icon: ShieldCheck, title: "Safe by design", body: "Official API only, one DM per person per post, no spam tactics." },
          { icon: BadgeIndianRupee, title: "Honest INR pricing", body: "Fixed monthly price with clear DM limits. No AI surcharges." },
        ].map(({ icon: Icon, title, body }) => (
          <div key={title}>
            <Icon className="h-6 w-6 text-brand" aria-hidden />
            <h3 className="mt-3 font-semibold">{title}</h3>
            <p className="mt-1 text-sm text-zinc-600">{body}</p>
          </div>
        ))}
      </section>

      <section className="border-t border-border bg-white">
        <div className="mx-auto max-w-6xl px-4 py-16">
          <h2 className="text-center text-2xl font-semibold tracking-tight">Simple pricing</h2>
          <p className="mt-2 text-center text-zinc-600">Start free. Upgrade when your DMs grow.</p>
          <div className="mt-10">
            <PricingTable />
          </div>
        </div>
      </section>
    </>
  );
}
