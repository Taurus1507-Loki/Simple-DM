import type { Metadata } from "next";
import { Suspense } from "react";
import { DeletionStatus } from "./status";
import { Prose } from "@/components/site";

export const metadata: Metadata = { title: "Data deletion" };

export default function DataDeletionPage() {
  return (
    <Prose title="Data deletion">
      <Suspense fallback={null}>
        <DeletionStatus />
      </Suspense>
      <h2>If you are a CommentLink customer</h2>
      <ul>
        <li>Disconnect Instagram: Accounts → Disconnect. This immediately deletes the stored Instagram access token and stops all automations.</li>
        <li>Delete everything: Settings → Delete account. This removes your workspaces, connected accounts, automations and activity logs. Billing records are kept only as required by law.</li>
        <li>Removing CommentLink from Instagram (Instagram app → Settings → Website permissions → Apps and websites) also triggers deletion of your data through Meta&apos;s data deletion callback.</li>
      </ul>
      <h2>If you commented on a creator&apos;s post</h2>
      <p>
        When you comment on a post that uses CommentLink, we receive your comment text, Instagram username and an
        Instagram-scoped ID to decide whether to reply. This is removed automatically within 90 days. To request earlier
        deletion, contact us with your Instagram username.
      </p>
      <h2>Confirmation codes</h2>
      <p>Deletion requests made through Meta return a confirmation code. Open this page with your code to check its status.</p>
    </Prose>
  );
}
