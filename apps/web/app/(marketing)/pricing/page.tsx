import type { Metadata } from "next";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export const metadata: Metadata = { title: "Pricing" };

// Display only. What is actually charged is the Stripe price in STRIPE_PRICE_ID_PRO;
// keep this text in step with it.
const PLANS = [
  {
    name: "Free",
    price: "€0",
    blurb: "For trying things out.",
    features: ["One organization", "Unlimited members", "Email invitations"],
    cta: "Start free",
  },
  {
    name: "Pro",
    price: "€19 / month",
    blurb: "For teams that rely on it.",
    features: ["Everything in Free", "Member export (CSV)", "Cancel any time"],
    cta: "Start, then upgrade",
  },
];

export default function PricingPage() {
  return (
    <div className="grid gap-10">
      <div className="grid gap-3 text-center">
        <h1 className="text-4xl font-semibold tracking-tight">Pricing</h1>
        <p className="text-muted-foreground">
          Every account starts on Free. Upgrade an organization from its Billing page.
        </p>
      </div>
      <div className="mx-auto grid w-full max-w-3xl gap-4 md:grid-cols-2">
        {PLANS.map((plan) => (
          <Card key={plan.name}>
            <CardHeader>
              <CardTitle>{plan.name}</CardTitle>
              <CardDescription>{plan.blurb}</CardDescription>
            </CardHeader>
            <CardContent className="grid gap-4">
              <p className="text-3xl font-semibold tracking-tight">{plan.price}</p>
              <ul className="grid list-disc gap-1 pl-5 text-sm">
                {plan.features.map((feature) => (
                  <li key={feature}>{feature}</li>
                ))}
              </ul>
              <Button asChild variant={plan.name === "Pro" ? "default" : "outline"}>
                <Link href="/register">{plan.cta}</Link>
              </Button>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
