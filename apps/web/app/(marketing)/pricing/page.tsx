import type { Metadata } from "next";
import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export const metadata: Metadata = { title: "Pricing" };

/**
 * The Pro price text comes from PRO_PRICE_DISPLAY (.env, next to STRIPE_PRICE_ID_PRO),
 * read when the page is requested, so changing it needs a restart but no rebuild.
 * It is display text only: what is charged is the Stripe price.
 */
async function ProPrice() {
  await connection(); // render per request instead of baking the value in at build time
  return process.env.PRO_PRICE_DISPLAY || "See checkout";
}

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
    price: (
      <Suspense fallback="…">
        <ProPrice />
      </Suspense>
    ),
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
