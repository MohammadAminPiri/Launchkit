import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

const FEATURES = [
  ["Accounts that are done", "Email verification, password reset and rotating sessions in httpOnly cookies."],
  ["Teams built in", "Organizations with owners and members, email invitations and per-organization data."],
  ["Billing that stays in sync", "Stripe Checkout and Customer Portal, with webhooks as the single source of truth."],
];

export default function LandingPage() {
  return (
    <div className="grid gap-16">
      <section className="grid justify-items-center gap-6 text-center">
        <h1 className="max-w-2xl text-4xl font-semibold tracking-tight text-balance md:text-5xl">
          Start with the boring parts already finished
        </h1>
        <p className="max-w-xl text-lg text-muted-foreground text-pretty">
          LaunchKit is a SaaS starter with sign-in, teams and subscriptions working end to end,
          so your first commit can be your product.
        </p>
        <div className="flex flex-wrap justify-center gap-3">
          <Button asChild size="lg">
            <Link href="/register">Create an account</Link>
          </Button>
          <Button asChild size="lg" variant="outline">
            <Link href="/pricing">See pricing</Link>
          </Button>
        </div>
      </section>
      <section aria-label="Features" className="grid gap-4 md:grid-cols-3">
        {FEATURES.map(([title, text]) => (
          <Card key={title}>
            <CardHeader>
              <CardTitle>{title}</CardTitle>
              <CardDescription>{text}</CardDescription>
            </CardHeader>
          </Card>
        ))}
      </section>
    </div>
  );
}
