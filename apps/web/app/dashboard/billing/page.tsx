"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { FormError } from "@/components/field";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api, type ApiError } from "@/lib/api";
import { useSession } from "@/lib/session";
import { useApi } from "@/lib/use-api";

type Org = {
  plan: "free" | "pro";
  subscription_status: string | null;
  current_period_end: string | null;
  cancel_at_period_end: boolean;
};

function statusLine(org: Org): string {
  const date = org.current_period_end && new Date(org.current_period_end).toLocaleDateString();
  if (org.plan === "free") return "You are on the Free plan.";
  if (org.subscription_status === "past_due")
    return "The last payment failed. Update your payment method to keep Pro.";
  if (org.cancel_at_period_end) return `Pro until ${date}. The subscription will not renew.`;
  return `Pro. Renews on ${date}.`;
}

export default function BillingPage() {
  const { org, reload: reloadSession } = useSession();
  const isOwner = org.role === "owner";
  const base = `/orgs/${org.org_id}`;
  const details = useApi<Org>(base);
  const [error, setError] = useState<ApiError | null>(null);
  const [redirecting, setRedirecting] = useState(false);

  const plan = details.data?.plan;
  const reloadDetails = details.reload;

  // Back from Stripe (?checkout=success or ?portal=return). Whatever was done there
  // reaches the API through a webhook, usually within a second or two but possibly
  // after this page has loaded. So re-check for a while instead of showing old data.
  const params = useSearchParams();
  const backFromStripe = params.has("checkout") || params.has("portal");
  const waiting = params.get("checkout") === "success" && plan === "free";
  useEffect(() => {
    if (!backFromStripe) return;
    const poll = setInterval(reloadDetails, 1500);
    const giveUp = setTimeout(() => clearInterval(poll), 30_000);
    return () => {
      clearInterval(poll);
      clearTimeout(giveUp);
    };
  }, [backFromStripe, reloadDetails]);

  // Keep the sidebar and overview (which read the session) in step with this page.
  useEffect(() => {
    if (plan && plan !== org.plan) reloadSession();
  }, [plan, org.plan, reloadSession]);

  /** Ask the API for a Stripe URL (checkout or portal) and go there. */
  async function goToStripe(path: string) {
    setError(null);
    setRedirecting(true);
    try {
      const { url } = await api<{ url: string }>(`${base}/billing/${path}`, { method: "POST" });
      window.location.assign(url);
    } catch (e) {
      setError(e as ApiError);
      setRedirecting(false);
    }
  }

  return (
    <>
      <h1 className="text-2xl font-semibold tracking-tight">Billing</h1>
      <Card>
        <CardHeader>
          <CardTitle>Plan</CardTitle>
          <CardDescription aria-live="polite">
            {waiting
              ? "Payment received. Activating Pro…"
              : details.data && statusLine(details.data)}
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4">
          <FormError error={details.error ?? error} />
          {!isOwner && (
            <p className="text-sm text-muted-foreground">Only an owner can manage billing.</p>
          )}
          {isOwner && details.data && (
            <div className="flex flex-wrap gap-3">
              {plan === "free" && !waiting && (
                <Button disabled={redirecting} onClick={() => goToStripe("checkout")}>
                  Upgrade to Pro
                </Button>
              )}
              {details.data.subscription_status && (
                <Button
                  variant="outline"
                  disabled={redirecting}
                  onClick={() => goToStripe("portal")}
                >
                  Manage billing
                </Button>
              )}
            </div>
          )}
        </CardContent>
      </Card>
    </>
  );
}
