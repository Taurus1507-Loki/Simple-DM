import type { Metadata } from "next";
import { Prose } from "@/components/site";

export const metadata: Metadata = { title: "Privacy policy" };

export default function PrivacyPage() {
  return (
    <Prose title="Privacy policy" updated="6 December 2026">
      <p className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
        Draft for pre-launch review. Have this reviewed by a qualified lawyer (including for India&apos;s Digital Personal Data
        Protection Act, 2023) before public launch.
      </p>
      <h2>Who we are</h2>
      <p>CommentLink (&quot;we&quot;) provides Instagram comment-to-DM automation for creators and businesses (&quot;customers&quot;).</p>
      <h2>Information we collect</h2>
      <ul>
        <li>Account information: your name, email address and a securely hashed password.</li>
        <li>Instagram connection data: your Instagram professional account ID, username, profile picture URL, and an access token issued by Instagram (encrypted at rest). We never receive your Instagram password.</li>
        <li>Post information: IDs, captions and links of your posts so you can choose where automations run.</li>
        <li>Comment events: when someone comments on your post, Instagram sends us the comment ID, the commenter&apos;s Instagram-scoped ID and username, and the comment text, so we can decide whether to reply.</li>
        <li>Billing information: plan, payment status and invoice records. Card and UPI details are handled by our payment provider and never stored by us.</li>
      </ul>
      <h2>How we use information</h2>
      <ul>
        <li>To run the automations you configure (matching comments and sending the replies you wrote).</li>
        <li>To show you activity logs and usage, and to enforce plan limits.</li>
        <li>To keep the service secure, prevent abuse and comply with law.</li>
      </ul>
      <p>We do not sell personal data, use it for advertising, or train AI models on it.</p>
      <h2>Retention</h2>
      <ul>
        <li>Raw webhook payloads: deleted after 7 days.</li>
        <li>Comment text and commenter usernames in activity logs: removed after 90 days (or sooner depending on your plan&apos;s history window).</li>
        <li>Billing records: kept as required by tax law.</li>
        <li>Backups: deleted data may persist in encrypted backups for up to 30 days before being overwritten.</li>
      </ul>
      <h2>Your choices</h2>
      <p>
        You can disconnect Instagram at any time (this deletes the stored access token), delete your workspace, or delete your
        account from Settings. Commenters can request deletion of their data by contacting us. See our data deletion page for
        details.
      </p>
      <h2>Sub-processors</h2>
      <p>Hosting, database, email delivery and payment providers process data on our behalf under contract. A current list is available on request.</p>
      <h2>Contact</h2>
      <p>For privacy questions or requests, contact us through the support form or the email listed on this site.</p>
    </Prose>
  );
}
