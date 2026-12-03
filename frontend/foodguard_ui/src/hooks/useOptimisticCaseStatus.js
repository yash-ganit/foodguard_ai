import { useCallback, useRef, useState } from "react";

/**
 * Tracks optimistic case-status overrides so the UI reflects a write's
 * known outcome immediately, instead of waiting for the next dashboard
 * poll (which only reflects reality once the Kafka workflow consumer has
 * applied the change). Each override is cleared automatically once a
 * polled/refetched dashboard snapshot confirms the case has reached that
 * status (or moved beyond it) — the server is always the source of truth;
 * this only smooths over the delay before it catches up.
 *
 * Usage:
 *   const { applyOverlay, setOptimisticStatus, reconcile } = useOptimisticCaseStatus();
 *   const displayedCases = applyOverlay(dashboard.cases);
 *   setOptimisticStatus(caseId, "ASSIGNED");       // right after a write succeeds
 *   reconcile(freshDashboard.cases);               // right after every poll/refetch
 */
export function useOptimisticCaseStatus() {
  const [overrides, setOverrides] = useState({});
  // Guards against a poll in flight when the override was set from
  // incorrectly clearing it before that poll's (stale) response arrives.
  const settingAtRef = useRef({});

  const setOptimisticStatus = useCallback((caseId, status) => {
    settingAtRef.current[caseId] = Date.now();
    setOverrides((current) => ({ ...current, [caseId]: status }));
  }, []);

  const clearOptimisticStatus = useCallback((caseId) => {
    setOverrides((current) => {
      if (!(caseId in current)) return current;
      const next = { ...current };
      delete next[caseId];
      return next;
    });
  }, []);

  // Call with each fresh server snapshot (poll tick or explicit refetch).
  // Drops any override whose case is missing (closed cases leave the
  // active list) or whose server status is no longer "behind" the
  // override, i.e. the consumer has caught up or moved further.
  const reconcile = useCallback((serverCases) => {
    setOverrides((current) => {
      if (Object.keys(current).length === 0) return current;
      const byId = new Map(serverCases.map((item) => [item.id, item]));
      let changed = false;
      const next = { ...current };
      for (const caseId of Object.keys(current)) {
        const serverCase = byId.get(caseId);
        // Case closed/removed from the active list, or the server already
        // reports this status (or anything else) \u2014 either way the poll is
        // now authoritative for this case, so drop the override.
        if (!serverCase || serverCase.status === next[caseId]) {
          delete next[caseId];
          delete settingAtRef.current[caseId];
          changed = true;
        }
      }
      return changed ? next : current;
    });
  }, []);

  const applyOverlay = useCallback(
    (cases) => {
      if (Object.keys(overrides).length === 0) return cases;
      return cases.map((item) =>
        item.id in overrides
          ? { ...item, status: overrides[item.id] }
          : item,
      );
    },
    [overrides],
  );

  return { applyOverlay, setOptimisticStatus, clearOptimisticStatus, reconcile };
}
