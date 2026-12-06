import { Suspense } from "react";
import { Spinner } from "@/components/ui";
import { AutomationDetail } from "./detail-client";

export default function AutomationDetailPage() {
  // The client component reads the route param (runtime URL data), so it streams in behind Suspense.
  return (
    <Suspense fallback={<Spinner />}>
      <AutomationDetail />
    </Suspense>
  );
}
