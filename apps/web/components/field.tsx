import type { ComponentProps } from "react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { ApiError } from "@/lib/api";

/** A labelled input. `name` doubles as the id and as the key useSubmit reports. */
export function Field({ label, name, ...props }: ComponentProps<typeof Input> & { label: string; name: string }) {
  return (
    <div className="grid gap-2">
      <Label htmlFor={name}>{label}</Label>
      <Input id={name} name={name} {...props} />
    </div>
  );
}

/** The API error for a form, announced to screen readers. Renders nothing when null. */
export function FormError({ error }: { error: ApiError | null }) {
  return error ? (
    <p role="alert" className="text-sm text-destructive">
      {error.message}
    </p>
  ) : null;
}

/** A native <select> styled to sit next to the shadcn inputs. */
export function Select({ className = "", ...props }: ComponentProps<"select">) {
  return (
    <select
      className={`h-9 rounded-md border border-input bg-background px-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50 ${className}`}
      {...props}
    />
  );
}
