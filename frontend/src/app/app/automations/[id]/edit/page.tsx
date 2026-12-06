import { Suspense } from "react";
import { Spinner } from "@/components/ui";
import { EditAutomation } from "./edit-client";

export default function EditAutomationPage() {
  return (
    <Suspense fallback={<Spinner />}>
      <EditAutomation />
    </Suspense>
  );
}
