"use client";

import { type FormEvent, useState, useSyncExternalStore } from "react";
import { ApiError } from "./api";

// False in the server-rendered HTML, true once React runs in the browser.
const noSubscription = () => () => {};
const useHydrated = () => useSyncExternalStore(noSubscription, () => true, () => false);

/**
 * Form handling shared by every form. Spread `formProps` onto the <form>:
 *
 *   const { formProps, error, pending } = useSubmit(async (fields) => { ... });
 *   <form {...formProps}>
 *
 * It collects the named fields, runs the callback, and tracks `pending` and `error`.
 * Field validation is the browser's (required, type, minLength); the API validates
 * again and its message is shown.
 *
 * Two safety properties come with formProps, which is why forms must not wire
 * onSubmit by hand:
 *
 * - Before the page's JavaScript has loaded, a plain <form> submits natively with
 *   GET, which would put the fields, password included, into the URL. So the form
 *   is `inert` (cannot be used) until React is running, and its method is "post" as
 *   a second line of defence.
 * - The form is cleared after a successful submit. Next.js keeps a page mounted
 *   (hidden) after navigating away, so a typed password would otherwise reappear
 *   when the page is shown again, e.g. after signing out.
 */
export function useSubmit(action: (fields: Record<string, string>) => Promise<void>) {
  const [error, setError] = useState<ApiError | null>(null);
  const [pending, setPending] = useState(false);
  const hydrated = useHydrated();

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

  const formProps = { onSubmit, method: "post" as const, inert: !hydrated };
  return { formProps, error, pending };
}
