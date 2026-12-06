"use client";

import { Activity, CreditCard, Camera as Instagram, LayoutDashboard, LogOut, Settings, Shield, Workflow, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Suspense, useEffect, useState, type ReactNode } from "react";
import { useSession } from "@/components/session";
import { Logo } from "@/components/site";
import { Alert, Spinner } from "@/components/ui";
import { post } from "@/lib/api";
import { cn } from "@/lib/format";

type NavItem = { href: string; label: string; icon: LucideIcon };

const nav: NavItem[] = [
  { href: "/app", label: "Dashboard", icon: LayoutDashboard },
  { href: "/app/automations", label: "Automations", icon: Workflow },
  { href: "/app/activity", label: "Activity", icon: Activity },
  { href: "/app/accounts", label: "Accounts", icon: Instagram },
  { href: "/app/billing", label: "Billing", icon: CreditCard },
  { href: "/app/settings", label: "Settings", icon: Settings },
];
const adminItem: NavItem = { href: "/admin", label: "Admin", icon: Shield };

const isActive = (pathname: string | null, href: string) =>
  !!pathname && (href === "/app" ? pathname === "/app" : pathname.startsWith(href));

/** Sidebar links. Reads the pathname (runtime URL data), so it renders inside its own Suspense boundary. */
function SideNavLinks({ items, pathname }: { items: NavItem[]; pathname: string | null }) {
  return (
    <>
      {items.map(({ href, label, icon: Icon }) => (
        <Link
          key={href}
          href={href}
          aria-current={isActive(pathname, href) ? "page" : undefined}
          className={cn(
            "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium",
            isActive(pathname, href) ? "bg-brand-soft text-violet-800" : "text-zinc-600 hover:bg-zinc-100",
          )}
        >
          <Icon className="h-4 w-4" aria-hidden /> {label}
        </Link>
      ))}
    </>
  );
}

function MobileNavLinks({ pathname }: { pathname: string | null }) {
  return (
    <>
      {nav.slice(0, 5).map(({ href, label, icon: Icon }) => (
        <Link
          key={href}
          href={href}
          aria-current={isActive(pathname, href) ? "page" : undefined}
          className={cn("flex flex-col items-center gap-0.5 py-2 text-[11px]", isActive(pathname, href) ? "text-brand" : "text-zinc-500")}
        >
          <Icon className="h-5 w-5" aria-hidden />
          {label}
        </Link>
      ))}
    </>
  );
}

function ActiveSideNav({ items }: { items: NavItem[] }) {
  return <SideNavLinks items={items} pathname={usePathname()} />;
}

function ActiveMobileNav() {
  return <MobileNavLinks pathname={usePathname()} />;
}

function VerifyBanner() {
  const [sent, setSent] = useState(false);
  // Only rendered after the session loads on the client, so sessionStorage is available.
  const [devUrl, setDevUrl] = useState<string | null>(() =>
    typeof window === "undefined" ? null : sessionStorage.getItem("dev_verification_url"),
  );
  const resend = async () => {
    const r = await post<{ dev_verification_url: string | null }>("/api/v1/auth/resend-verification");
    setSent(true);
    if (r.dev_verification_url) setDevUrl(r.dev_verification_url);
  };
  return (
    <Alert tone="warning" title="Verify your email to connect Instagram">
      Check your inbox for the verification link.{" "}
      {sent ? "New link sent." : <button onClick={resend} className="font-medium underline">Resend email</button>}
      {devUrl && (
        <span className="ml-2">
          · <a className="font-medium underline" href={devUrl}>Dev: open verification link</a>
        </span>
      )}
    </Alert>
  );
}

export function AppShell({ children, admin = false }: { children: ReactNode; admin?: boolean }) {
  const { user, loading, logout } = useSession();
  const router = useRouter();

  useEffect(() => {
    if (!loading && !user) router.replace(`/login?next=${encodeURIComponent(window.location.pathname)}`);
  }, [loading, user, router]);

  const ready = !loading && !!user;
  const forbidden = ready && admin && !user.is_platform_admin;
  const items = user?.is_platform_admin ? [...nav, adminItem] : nav;

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r border-border bg-white p-4 md:flex">
        <Logo className="mb-8 px-2" />
        <nav className="flex-1 space-y-1" aria-label="App">
          <Suspense fallback={<SideNavLinks items={items} pathname={null} />}>
            <ActiveSideNav items={items} />
          </Suspense>
        </nav>
        <div className="border-t border-border pt-4">
          <p className="truncate px-2 text-sm font-medium">{user?.full_name || user?.email || " "}</p>
          <p className="truncate px-2 text-xs text-muted">{user?.workspaces[0]?.name ?? " "}</p>
          <button onClick={logout} className="mt-3 flex w-full items-center gap-2 rounded-lg px-2 py-2 text-sm text-zinc-600 hover:bg-zinc-100">
            <LogOut className="h-4 w-4" aria-hidden /> Log out
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center justify-between border-b border-border bg-white px-4 md:hidden">
          <Logo />
          <button onClick={logout} aria-label="Log out" className="rounded-lg p-2 hover:bg-zinc-100">
            <LogOut className="h-4 w-4" />
          </button>
        </header>
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 pb-24 pt-6 md:px-8 md:pb-10">
          {ready && !user.email_verified && (
            <div className="mb-6">
              <VerifyBanner />
            </div>
          )}
          {!ready && <Spinner label="Loading your workspace" />}
          {forbidden && <Alert tone="error">Not found.</Alert>}
          {/* {children} always stays in the tree (Next.js instant-navigation validation; lets page data load
              in parallel with the session check). proxy.ts already redirected requests without a session cookie. */}
          <div hidden={!ready || forbidden}>{children}</div>
        </main>
        <nav className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 border-t border-border bg-white md:hidden" aria-label="App mobile">
          <Suspense fallback={<MobileNavLinks pathname={null} />}>
            <ActiveMobileNav />
          </Suspense>
        </nav>
      </div>
    </div>
  );
}
