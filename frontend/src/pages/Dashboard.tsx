import { useState, useCallback, useEffect, useMemo } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { fetchShipments, assessShipment } from "@/lib/api";
import type { Shipment, AssessmentResponse } from "@/types/shipment";
import TopBar from "@/components/TopBar";
import MapPanel from "@/components/MapPanel";
import RiskGauge from "@/components/RiskGauge";
import SignalsPanel from "@/components/SignalsPanel";
import ExplanationPanel from "@/components/ExplanationPanel";
import FreshnessPanel from "@/components/FreshnessPanel";
import ErrorBanner from "@/components/ErrorBanner";
import SelectedShipmentCard from "@/components/dashboard/SelectedShipmentCard";
import { Loader2, Route } from "lucide-react";

function buildAssessQuery(s: Shipment) {
  if (s.transport_mode === "road") return `Assess road shipment #${s.shipment_id}`;
  if (s.transport_mode === "air") return `Assess air shipment #${s.shipment_id}`;
  return `Assess risk for shipment #${s.shipment_id}`;
}

function getRoadReroutingLabel(assessment: AssessmentResponse | null): string | null {
  if (!assessment) return null;

  if (typeof assessment.rerouting_label === "string" && assessment.rerouting_label.trim()) {
    return assessment.rerouting_label;
  }

  if (
    typeof assessment.alternate_route_note === "string" &&
    assessment.alternate_route_note.trim()
  ) {
    return assessment.alternate_route_note;
  }

  if (Array.isArray(assessment.proactive_mitigation_strategies)) {
    const reroute = assessment.proactive_mitigation_strategies.find(
      (item) =>
        typeof item === "string" &&
        (item.toLowerCase().includes("rerout") ||
          item.toLowerCase().includes("alternate route"))
    );

    if (typeof reroute === "string" && reroute.trim()) {
      return reroute;
    }
  }

  return null;
}

export default function Dashboard() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [selected, setSelected] = useState<Shipment | null>(null);
  const [assessment, setAssessment] = useState<AssessmentResponse | null>(null);
  const [assessError, setAssessError] = useState<any>(null);

  const shipmentIdFromUrl = searchParams.get("shipment");

  const {
    data: shipmentsData,
    isLoading: shipmentsLoading,
    error: shipmentsError,
    refetch: refetchShipments,
  } = useQuery({
    queryKey: ["shipments"],
    queryFn: fetchShipments,
  });

  const shipments = useMemo(() => shipmentsData?.shipments ?? [], [shipmentsData]);

  useEffect(() => {
    if (!shipmentIdFromUrl || shipments.length === 0) return;
    const found = shipments.find((s) => s.shipment_id === shipmentIdFromUrl) ?? null;
    setSelected(found);
    setAssessment(null);
    setAssessError(null);
  }, [shipmentIdFromUrl, shipments]);

  const mutation = useMutation({
    mutationFn: assessShipment,
    onSuccess: (data) => {
      setAssessment(data);
      setAssessError(null);
    },
    onError: (err) => {
      setAssessError(err);
    },
  });

  const handleNewAssessment = useCallback(() => {
    setAssessment(null);
    setAssessError(null);
  }, []);

  const handleAssess = useCallback(() => {
    if (!selected) return;
    setAssessError(null);
    mutation.mutate({
      query: buildAssessQuery(selected),
      shipment_id: selected.shipment_id,
      transport_mode: selected.transport_mode,
    });
  }, [selected, mutation]);

  const handleClearSelection = useCallback(() => {
    setSelected(null);
    setAssessment(null);
    setAssessError(null);
    searchParams.delete("shipment");
    setSearchParams(searchParams, { replace: true });
  }, [searchParams, setSearchParams]);

  const roadReroutingLabel =
    selected?.transport_mode === "road"
      ? getRoadReroutingLabel(assessment) || "Assess the selected road shipment to view rerouting guidance."
      : null;

  if (shipmentsLoading) {
    return (
      <div className="flex flex-col h-screen bg-background">
        <TopBar onNewAssessment={handleNewAssessment} />
        <div className="flex-1 flex items-center justify-center">
          <Loader2 className="h-8 w-8 animate-spin text-primary" />
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col h-screen bg-background">
      <TopBar onNewAssessment={handleNewAssessment} />

      <main className="flex-1 min-h-0 overflow-auto">
        <div className="px-4 py-4 space-y-4">
          {shipmentsError ? <ErrorBanner error={shipmentsError} onRetry={() => refetchShipments()} /> : null}

          <SelectedShipmentCard
            shipment={selected}
            onAssess={selected ? handleAssess : undefined}
            onClear={selected ? handleClearSelection : undefined}
            isAssessing={mutation.isPending}
          />

          {selected?.transport_mode === "road" ? (
            <div className="rounded-xl border border-border/70 bg-card px-5 py-4 shadow-sm">
              <div className="flex items-start gap-3">
                <div className="rounded-lg bg-primary/10 p-2 text-primary">
                  <Route className="h-5 w-5" />
                </div>
                <div className="min-w-0">
                  <h3 className="text-base font-semibold text-foreground">Rerouting</h3>
                  <p className="mt-1 text-sm text-muted-foreground break-words">{roadReroutingLabel}</p>
                </div>
              </div>
            </div>
          ) : null}

          {assessError ? (
            <ErrorBanner
              error={assessError}
              onRetry={() => {
                if (selected) handleAssess();
              }}
            />
          ) : null}

          <div className="flex flex-1 min-h-0">
            <div className="flex-1 min-w-0">
              <div className="rounded-lg border border-border overflow-hidden h-full bg-card min-h-[620px]">
                {mutation.isPending ? (
                  <div className="flex items-center justify-center h-[620px]">
                    <div className="text-center">
                      <Loader2 className="h-8 w-8 animate-spin text-primary mx-auto mb-2" />
                      <p className="text-sm text-muted-foreground">Assessing shipment risk…</p>
                    </div>
                  </div>
                ) : (
                  <MapPanel assessment={assessment} selectedShipment={selected} />
                )}
              </div>
            </div>

            {assessment ? (
              <aside className="w-64 border-l border-border bg-card flex-shrink-0 overflow-auto">
                <RiskGauge assessment={assessment} />
              </aside>
            ) : (
              <aside className="w-64 border-l border-border bg-card flex-shrink-0 overflow-auto p-5">
                <h3 className="text-base font-semibold text-foreground">Assessment</h3>
                <p className="mt-2 text-sm text-muted-foreground">
                  Open a shipment from the Shipments page and press Assess Risk to view the result.
                </p>
              </aside>
            )}
          </div>

          {assessment ? (
            <div className="border-t border-border bg-card">
              <div className="grid grid-cols-3 divide-x divide-border max-h-72 overflow-auto">
                <SignalsPanel signals={assessment.signals_summary} mode={assessment.transport_mode} />
                <ExplanationPanel assessment={assessment} />
                <FreshnessPanel freshness={assessment.data_freshness} />
              </div>
            </div>
          ) : null}
        </div>
      </main>
    </div>
  );
}
