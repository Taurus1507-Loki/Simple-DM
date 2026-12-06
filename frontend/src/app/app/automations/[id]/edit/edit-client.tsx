"use client";

import { useParams } from "next/navigation";
import { RuleEditor } from "@/components/rule-editor";
import { Alert, PageHeader, Spinner } from "@/components/ui";
import type { Rule } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export function EditAutomation() {
  const { id } = useParams<{ id: string }>();
  const { data: rule, error, loading } = useApi<Rule>(`/api/v1/rules/${id}`);
  if (loading && !rule) return <Spinner />;
  if (error || !rule) return <Alert tone="error">{error ?? "Not found"}</Alert>;
  return (
    <>
      <PageHeader title={`Edit “${rule.name}”`} description="Changes apply to new comments immediately." />
      <RuleEditor existing={rule} />
    </>
  );
}
