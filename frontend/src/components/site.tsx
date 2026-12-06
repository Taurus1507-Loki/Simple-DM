import { MessageCircleHeart } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

export function Logo({ className = "" }: { className?: string }) {
  return (
    <Link href="/" className={`inline-flex items-center gap-2 font-semibold tracking-tight ${className}`}>
      <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand text-white">
        <MessageCircleHeart className="h-4 w-4" aria-hidden />
      </span>
      CommentLink
    </Link>
  );
}

export function SiteHeader() {
  return (
    <header className="sticky top-0 z-30 border-b border-border/60 bg-white/80 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4">
        <Logo />
        <nav className="hidden items-center gap-6 text-sm text-zinc-600 md:flex" aria-label="Main">
          <Link href="/features" className="hover:text-foreground">Features</Link>
          <Link href="/pricing" className="hover:text-foreground">Pricing</Link>
          <Link href="/help" className="hover:text-foreground">Help</Link>
        </nav>
        <div className="flex items-center gap-2">
          <Link href="/login" className="rounded-lg px-3 py-2 text-sm font-medium hover:bg-zinc-100">Log in</Link>
          <Link href="/register" className="rounded-lg bg-brand px-3 py-2 text-sm font-medium text-white hover:bg-violet-800">
            Start free
          </Link>
        </div>
      </div>
    </header>
  );
}

export function SiteFooter() {
  return (
    <footer className="mt-auto border-t border-border bg-white">
      <div className="mx-auto grid max-w-6xl gap-8 px-4 py-10 text-sm sm:grid-cols-4">
        <div className="space-y-2">
          <Logo />
          <p className="text-muted">Comment-to-DM automation for creators. Uses the official Instagram API.</p>
        </div>
        <div className="space-y-2">
          <p className="font-medium">Product</p>
          <Link href="/features" className="block text-muted hover:text-foreground">Features</Link>
          <Link href="/pricing" className="block text-muted hover:text-foreground">Pricing</Link>
        </div>
        <div className="space-y-2">
          <p className="font-medium">Support</p>
          <Link href="/help" className="block text-muted hover:text-foreground">Help centre</Link>
          <Link href="/data-deletion" className="block text-muted hover:text-foreground">Data deletion</Link>
        </div>
        <div className="space-y-2">
          <p className="font-medium">Legal</p>
          <Link href="/privacy" className="block text-muted hover:text-foreground">Privacy policy</Link>
          <Link href="/terms" className="block text-muted hover:text-foreground">Terms of service</Link>
        </div>
      </div>
      <p className="border-t border-border py-4 text-center text-xs text-muted">
        CommentLink is an independent product and is not affiliated with or endorsed by Meta or Instagram.
      </p>
    </footer>
  );
}

export function MarketingShell({ children }: { children: ReactNode }) {
  return (
    <>
      <SiteHeader />
      <main className="flex-1">{children}</main>
      <SiteFooter />
    </>
  );
}

export function Prose({ title, updated, children }: { title: string; updated?: string; children: ReactNode }) {
  return (
    <article className="mx-auto max-w-3xl px-4 py-12">
      <h1 className="text-3xl font-semibold tracking-tight">{title}</h1>
      {updated && <p className="mt-2 text-sm text-muted">Last updated {updated}</p>}
      <div className="mt-8 space-y-4 text-[15px] leading-7 text-zinc-700 [&_h2]:mt-8 [&_h2]:text-lg [&_h2]:font-semibold [&_h2]:text-foreground [&_li]:ml-5 [&_li]:list-disc">
        {children}
      </div>
    </article>
  );
}
