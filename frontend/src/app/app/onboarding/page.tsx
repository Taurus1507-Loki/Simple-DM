"use client";

import { CheckCircle2, Circle } from "lucide-react";
import { useRouter } from "next/navigation";
import { useSession } from "@/components/session";
import { Button, ButtonLink, Card } from "@/components/ui";
import { post } from "@/lib/api";
import { cn } from "@/lib/format";
import type { IgAccount, Rule } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export default function OnboardingPage() {
  const { user } = useSession();
  const router = useRouter();
  const { data: accounts } = useApi<IgAccount[]>("/api/v1/accounts");
  const { data: rules } = useApi<Rule[]>("/api/v1/rules");

  const steps = [
    {
      done: Boolean(user?.email_verified),
      title: "Verify your email",
      body: "Click the link we emailed you. This protects your account.",
      action: null,
    },
    {
      done: Boolean(accounts?.some((a) => a.status === "active")),
      title: "Connect Instagram",
      body: "Use Instagram's official login. Your account must be Professional (Creator or Business).",
      action: <ButtonLink href="/app/accounts">Connect Instagram</ButtonLink>,
    },
    {
      done: Boolean(rules?.length),
      title: "Create your first automation",
      body: "Pick a Reel, choose a keyword like LINK and paste your product link.",
      action: <ButtonLink href="/app/automations/new">Create automation</ButtonLink>,
    },
  ];
  const current = steps.findIndex((s) => !s.done);

  const finish = async () => {
    await post("/api/v1/workspace/onboarding-complete");
    router.push("/app");
  };

  return (
    <div className="mx-auto max-w-2xl">
      <h1 className="text-2xl font-semibold tracking-tight">Welcome{user?.full_name ? `, ${user.full_name.split(" ")[0]}` : ""} 👋</h1>
      <p className="mt-1 text-muted">Three quick steps and your first automation is live.</p>
      <ol className="mt-8 space-y-3">
        {steps.map((s, i) => (
          <li key={s.title}>
            <Card className={cn("flex gap-4", i === current && "border-brand ring-2 ring-brand/10")}>
              {s.done ? <CheckCircle2 className="h-6 w-6 shrink-0 text-emerald-600" aria-label="Done" /> : <Circle className="h-6 w-6 shrink-0 text-zinc-300" aria-label="Not done" />}
              <div className="flex-1">
                <h2 className="font-semibold">{i + 1}. {s.title}</h2>
                <p className="mt-1 text-sm text-muted">{s.body}</p>
                {!s.done && i === current && s.action && <div className="mt-3">{s.action}</div>}
              </div>
            </Card>
          </li>
        ))}
      </ol>
      <div className="mt-8 flex justify-end gap-2">
        <Button variant="ghost" onClick={finish}>Skip for now</Button>
        {current === -1 && <Button onClick={finish}>Go to dashboard</Button>}
      </div>
    </div>
  );
}
