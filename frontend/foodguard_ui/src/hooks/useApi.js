import { useCallback, useEffect, useRef, useState } from "react";
import { apiGet } from "../api.js";

/**
 * GET hook with loading/error state and optional polling.
 * `deps` drives refetching (in addition to `path`); pass `pollMs` to refresh
 * periodically (e.g. the dashboard's 10s auto refresh).
 */
export function useApiGet(path, { deps = [], enabled = true, pollMs = 0 } = {}) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(enabled);
  const [error, setError] = useState("");
  const pollRef = useRef(null);
  const versionRef = useRef(0);

  const load = useCallback(
    async (currentVersion) => {
      if (!enabled || !path) return;
      try {
        const result = await apiGet(path);
        if (currentVersion !== versionRef.current) return;
        setData(result);
        setError("");
      } catch (requestError) {
        if (currentVersion !== versionRef.current) return;
        setError(requestError.message);
      } finally {
        if (currentVersion === versionRef.current) setLoading(false);
      }
    },
    [path, enabled],
  );

  const refetch = useCallback(() => {
    versionRef.current += 1;
    const current = versionRef.current;
    setLoading(true);
    load(current);
  }, [load]);

  useEffect(() => {
    if (!enabled) {
      setLoading(false);
      return undefined;
    }
    versionRef.current += 1;
    const current = versionRef.current;
    setLoading(true);
    setError("");
    load(current);
    if (pollMs > 0) {
      pollRef.current = window.setInterval(() => {
        versionRef.current += 1;
        load(versionRef.current);
      }, pollMs);
    }
    return () => {
      versionRef.current += 1;
      if (pollRef.current) window.clearInterval(pollRef.current);
      pollRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, enabled, pollMs, load, ...deps]);

  return { data, loading, error, refetch };
}
