import { useCallback } from "react";
import { useSearchParams } from "react-router-dom";

/** Filter state lives in the URL, so a view can be bookmarked, shared and survives reload. */
export function useUrlState(key: string, fallback = ""): [string, (value: string) => void] {
  const [params, setParams] = useSearchParams();
  const value = params.get(key) ?? fallback;
  const set = useCallback(
    (next: string) =>
      setParams(
        (prev) => {
          const copy = new URLSearchParams(prev);
          if (next && next !== fallback) copy.set(key, next);
          else copy.delete(key);
          if (key !== "page") copy.delete("page");
          return copy;
        },
        { replace: true },
      ),
    [key, fallback, setParams],
  );
  return [value, set];
}
