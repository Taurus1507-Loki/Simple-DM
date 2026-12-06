import type { Metadata } from "next";
import { Prose } from "@/components/site";

export const metadata: Metadata = { title: "Terms of service" };

export default function TermsPage() {
  return (
    <Prose title="Terms of service" updated="6 December 2026">
      <p className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
        Draft for pre-launch review. Have this reviewed by a qualified lawyer before accepting paying customers.
      </p>
      <h2>The service</h2>
      <p>
        CommentLink lets you automatically reply, privately and/or publicly, to people who comment on your Instagram
        professional account&apos;s posts, using Instagram&apos;s official APIs.
      </p>
      <h2>Your responsibilities</h2>
      <ul>
        <li>You must own or be authorised to manage each Instagram account you connect.</li>
        <li>You must follow Instagram&apos;s Terms of Use, Community Guidelines and Platform Terms.</li>
        <li>You must not use CommentLink to send spam, misleading content, malware, or links to illegal products or services.</li>
        <li>You are responsible for affiliate and advertising disclosures required by law (for example, ASCI guidelines in India).</li>
      </ul>
      <h2>Limits and availability</h2>
      <p>
        Instagram controls message delivery and may limit, delay or reject messages. We don&apos;t guarantee that every message will
        be delivered or read, or that delivery will be instant. Plan limits are described on the pricing page.
      </p>
      <h2>Billing</h2>
      <ul>
        <li>Paid plans renew automatically each billing period until cancelled.</li>
        <li>When you cancel, you keep paid features until the end of the current period.</li>
        <li>Prices exclude applicable taxes, which are shown at checkout.</li>
        <li>Refunds are handled case by case through support.</li>
      </ul>
      <h2>Suspension</h2>
      <p>We may suspend accounts that violate these terms or put the platform or other customers at risk.</p>
      <h2>Liability</h2>
      <p>To the extent permitted by law, our liability is limited to the fees you paid in the three months before the claim.</p>
      <h2>Changes</h2>
      <p>We will notify you by email of material changes to these terms.</p>
    </Prose>
  );
}
