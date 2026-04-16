import { useEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { assessShipmentAsync, fetchAssessJob } from "@/lib/api";
import type { AssessJobResponse } from "@/types/shipment";

function makeIdempotencyKey(shipmentId: string) {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return `${shipmentId}-${crypto.randomUUID()}`;
  }
  return `${shipmentId}-${Date.now()}`;
}

interface Props {
  defaultShipmentId?: string;
}

export default function AsyncAssessPanel({ defaultShipmentId = "RD001" }: Props) {
  const [shipmentId, setShipmentId] = useState(defaultShipmentId);
  const [query, setQuery] = useState(`Assess shipment ${defaultShipmentId} asynchronously`);
  const [job, setJob] = useState<AssessJobResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const pollingRef = useRef<number | null>(null);

  useEffect(() => {
    setShipmentId(defaultShipmentId || "RD001");
    setQuery(`Assess shipment ${defaultShipmentId || "RD001"} asynchronously`);
  }, [defaultShipmentId]);

  const isPolling = useMemo(
    () => job?.status === "queued" || job?.status === "processing",
    [job?.status]
  );

  const stopPolling = () => {
    if (pollingRef.current) {
      window.clearInterval(pollingRef.current);
      pollingRef.current = null;
    }
  };

  const startPolling = (jobId: string) => {
    stopPolling();
    pollingRef.current = window.setInterval(async () => {
      try {
        const latest = await fetchAssessJob(jobId);
        setJob(latest);
        if (latest.status === "completed" || latest.status === "failed") {
          stopPolling();
        }
      } catch (err) {
        console.error(err);
        stopPolling();
      }
    }, 2500);
  };

  useEffect(() => () => stopPolling(), []);

  const handleRunAsyncAssess = async () => {
    setLoading(true);
    setError("");
    setJob(null);

    try {
      const idempotencyKey = makeIdempotencyKey(shipmentId.trim());
      const response = await assessShipmentAsync(
        {
          shipment_id: shipmentId.trim(),
          query: query.trim() || undefined,
        },
        idempotencyKey
      );

      setJob(response.job);

      if (response.job.status === "queued" || response.job.status === "processing") {
        startPolling(response.job.job_id);
      }
    } catch (err: any) {
      setError(err?.message || "Failed to start async assessment.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="rounded-xl border border-border/70 bg-card px-5 py-4 shadow-sm">
      <div className="mb-4">
        <h2 className="text-lg font-semibold text-foreground">Async Assessment</h2>
        <p className="text-sm text-muted-foreground">
          Trigger a background job and track status live.
        </p>
      </div>

      <div className="grid gap-3 md:grid-cols-[180px,1fr,180px]">
        <Input
          value={shipmentId}
          onChange={(e) => setShipmentId(e.target.value)}
          placeholder="Shipment ID"
        />
        <Input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Assessment query"
        />
        <Button onClick={handleRunAsyncAssess} disabled={loading || !shipmentId.trim()}>
          {loading ? "Starting..." : "Run Async Assess"}
        </Button>
      </div>

      {error ? (
        <div className="mt-4 rounded-md border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive">
          {error}
        </div>
      ) : null}

      {job ? (
        <div className="mt-4 rounded-lg border border-border p-4 space-y-3">
          <div className="grid gap-3 md:grid-cols-4">
            <div>
              <div className="text-xs text-muted-foreground">Job ID</div>
              <div className="text-sm font-medium break-all">{job.job_id}</div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Status</div>
              <div className="text-sm font-medium">{job.status}</div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Shipment</div>
              <div className="text-sm font-medium">{job.shipment_id}</div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Mode</div>
              <div className="text-sm font-medium">{job.transport_mode || "—"}</div>
            </div>
          </div>

          {isPolling ? (
            <div className="text-sm text-muted-foreground">Polling job status…</div>
          ) : null}

          {job.error_message ? (
            <div className="rounded-md border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive">
              {job.error_message}
            </div>
          ) : null}

          {job.result_json ? (
            <pre className="max-h-80 overflow-auto rounded-md bg-muted p-3 text-xs whitespace-pre-wrap break-words">
              {JSON.stringify(job.result_json, null, 2)}
            </pre>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
