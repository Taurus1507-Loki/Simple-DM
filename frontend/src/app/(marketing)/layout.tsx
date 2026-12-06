import type { ReactNode } from "react";
import { MarketingShell } from "@/components/site";

export default function MarketingLayout({ children }: { children: ReactNode }) {
  return <MarketingShell>{children}</MarketingShell>;
}
