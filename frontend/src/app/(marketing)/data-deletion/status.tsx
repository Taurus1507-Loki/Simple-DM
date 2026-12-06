"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Alert } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/format";

export function DeletionStatus() {
  const code = useSearchParams().get("code");
  const [result, setResult] = useState<{ status: string; completed_at: string | null } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!code) return;
    api<{ status: string; completed_at: string | null }>(`/api/v1/data-deletion/${encodeURIComponent(code)}`)
      .then(setResult)
      .catch((e: Error) => setError(e.message));
  }, [code]);

  if (!code) return null;
  if (error) return <Alert tone="error" title={`Request ${code}`}>{error}</Alert>;
  if (!result) return <Alert tone="info">Checking request {code}…</Alert>;
  return (
    <Alert tone={result.status === "completed" ? "success" : "info"} title={`Request ${code}: ${result.status}`}>
      {result.completed_at ? `Completed on ${formatDate(result.completed_at, true)}.` : "We are processing this request."}
    </Alert>
  );
}
