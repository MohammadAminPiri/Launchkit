"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "./api";

/**
 * Load data for a page: `const { data, error, reload } = useApi<Thing[]>("/things")`.
 * `data` is null until the first response. Call `reload()` after a change.
 * Pass null as the path to skip the request.
 */
export function useApi<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!path) return;
    let stale = false; // the path changed or the page closed before the response
    api<T>(path).then(
      (result) => {
        if (stale) return;
        setData(result);
        setError(null);
      },
      (e) => !stale && setError(e),
    );
    return () => {
      stale = true;
    };
  }, [path, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  return { data, error, reload };
}
