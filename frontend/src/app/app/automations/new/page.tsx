"use client";

import { RuleEditor } from "@/components/rule-editor";
import { PageHeader } from "@/components/ui";

export default function NewAutomationPage() {
  return (
    <>
      <PageHeader title="New automation" description="Reply automatically when people comment on a post." />
      <RuleEditor />
    </>
  );
}
