import type { ReactNode } from "react";
import { Logo } from "@/components/site";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <main className="flex flex-1 flex-col items-center justify-center bg-[radial-gradient(ellipse_at_top,_#ede9fe,_transparent_60%)] px-4 py-12">
      <Logo className="mb-8 text-lg" />
      <div className="w-full max-w-md rounded-2xl border border-border bg-white p-8 shadow-sm">{children}</div>
    </main>
  );
}
