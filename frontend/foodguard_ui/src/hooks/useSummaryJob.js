import { useCallback, useEffect, useRef, useState } from "react";
import { apiGet, apiSend } from "../api.js";
const POLL_INTERVAL_MS = 2000;
const MAX_POLLS = 90;

/**
 * Async violation-summary job flow for one inspection.
 * start() POSTs /inspections/{id}/summary-jobs, then polls the GET endpoint
 * every 2s (max ~90 polls) until the job is "done" or "error".
 */
export function useSummaryJob(inspectionId) {
  const [status, setStatus] = useState("idle"); // idle | running | done | error
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const activeRef = useRef(false);

  const stop = useCallback(() => {
    activeRef.current = false;
  }, []);

  useEffect(() => stop, [stop, inspectionId]);

  const poll = useCallback(async () => {
    for (let attempt = 0; attempt < MAX_POLLS && activeRef.current; attempt += 1) {
      await new Promise((resolve) => setTimeout(resolve, POLL_INTERVAL_MS));
      if (!activeRef.current) return;
      let job;
      try {
        job = await apiGet(
          `/inspections/${encodeURIComponent(inspectionId)}/summary-jobs`,
        );
      } catch (requestError) {
        if (!activeRef.current) return;
        setStatus("error");
        setError(requestError.message);
        return;
      }
      if (!activeRef.current) return;
      if (job.status === "done") {
        setResult(job.result);
        setStatus("done");
        return;
      }
      if (job.status === "error") {
        setStatus("error");
        setError(
          (job.result && job.result.error) ||
            "The summary job failed. Try again.",
        );
        return;
      }
    }
    if (activeRef.current) {
      setStatus("error");
      setError("The summary job timed out. Try again.");
    }
  }, [inspectionId]);

  const start = useCallback(async () => {
    setError("");
    setResult(null);
    setStatus("running");
    activeRef.current = true;
    try {
      const job = await apiSend(
        `/inspections/${encodeURIComponent(inspectionId)}/summary-jobs`,
        "POST",
        {},
      );
      // A 200 response carries a cached, completed job.
      if (job && job.status === "done" && job.result) {
        setResult(job.result);
        setStatus("done");
        activeRef.current = false;
        return;
      }
    } catch (requestError) {
      if (!activeRef.current) return;
      setStatus("error");
      setError(requestError.message);
      return;
    }
    poll();
  }, [inspectionId, poll]);

  return { status, result, error, start };
}
