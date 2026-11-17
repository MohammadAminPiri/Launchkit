import type { Metadata } from "next";

export const metadata: Metadata = { title: "Datenschutz" };

// PLACEHOLDER. Describes what this codebase actually does with personal data, as a
// starting point for a real privacy policy (GDPR Art. 13). Not legal advice: have
// it reviewed, and update it whenever you add a processor or a new kind of data.
export default function DatenschutzPage() {
  return (
    <article className="mx-auto grid max-w-2xl gap-4">
      <h1 className="text-3xl font-semibold tracking-tight">Datenschutzerklärung</h1>
      <p className="rounded-md border border-dashed p-3 text-sm">
        Placeholder: complete the bracketed values and have this reviewed before going live.
      </p>

      <h2 className="text-xl font-semibold">Controller</h2>
      <p>[Name and address of the controller, contact email, data protection officer if any]</p>

      <h2 className="text-xl font-semibold">Data we process</h2>
      <ul className="grid list-disc gap-1 pl-5">
        <li>Account: email address and a password hash (argon2id). We never store the password.</li>
        <li>Organizations: name, members and their roles, pending invitations (email address).</li>
        <li>Sessions: a hashed refresh token per sign-in, with creation and expiry time.</li>
        <li>Billing: the Stripe customer and subscription ids and the subscription status.</li>
        <li>Server logs: IP address and request path. [Retention period]</li>
      </ul>

      <h2 className="text-xl font-semibold">Cookies</h2>
      <p>
        Two strictly necessary cookies keep you signed in (access_token, refresh_token). They are
        not readable by scripts and are not used for tracking. There are no analytics or
        advertising cookies.
      </p>

      <h2 className="text-xl font-semibold">Processors</h2>
      <ul className="grid list-disc gap-1 pl-5">
        <li>Stripe (payments). Card details are entered on Stripe&apos;s pages and never reach us.</li>
        <li>[Email delivery provider]</li>
        <li>[Hosting provider and server location]</li>
      </ul>

      <h2 className="text-xl font-semibold">Deleting your data</h2>
      <p>
        You can delete your account at any time under Settings. This removes your account, your
        sessions, and every organization in which you are the only member, and cancels its
        subscription. Invoices already issued are retained by Stripe and by us for as long as
        tax and commercial law require. [Retention period]
      </p>

      <h2 className="text-xl font-semibold">Your rights</h2>
      <p>
        You have the right to access, rectification, erasure, restriction, data portability and
        objection, and to lodge a complaint with a supervisory authority. Contact: [email].
      </p>
    </article>
  );
}
