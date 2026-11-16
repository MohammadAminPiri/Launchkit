"use client";

import { type FormEvent, useState } from "react";
import { ApiError } from "./api";

/**
 * Form submit handling shared by every form: collects the named fields, runs
 * `action`, and tracks `pending` and `error`. Field validation is the browser's
 * (required, type, minLength); the API validates again and its message is shown.
 *
 * The form is cleared after a successful submit. Next.js keeps a page mounted
 * (hidden) after navigating away, so without this a typed password would stay in
 * the login form and reappear when the page is shown again, e.g. after signing out.
 */
export function useSubmit(action: (fields: Record<string, string>) => Promise<void>) {
  const [error, setError] = useState<ApiError | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = Object.fromEntries(new FormData(form)) as Record<string, string>;
    setPending(true);
    setError(null);
    try {
      await action(fields);
      form.reset();
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "network", "Could not reach the server."));
    } finally {
      setPending(false);
    }
  }

  return { onSubmit, error, pending };
}
