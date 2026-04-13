import { useState, useCallback } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import { fetchShipments, assessShipment } from "@/lib/api";
import type { Shipment, AssessmentResponse } from "@/types/shipment";
import TopBar from "@/components/TopBar";
import ShipmentSelector from "@/components/ShipmentSelector";
import MapPanel from "@/components/MapPanel";
import RiskGauge from "@/components/RiskGauge";
import SignalsPanel from "@/components/SignalsPanel";
import ExplanationPanel from "@/components/ExplanationPanel";
import FreshnessPanel from "@/components/FreshnessPanel";
import ErrorBanner from "@/components/ErrorBanner";
import { AlertTriangle, Loader2, PackageCheck, Route, ShieldCheck } from "lucide-react";

function buildRetryQuery(s: Shipment) {
  if (s.transport_mode === "road") return `Assess road shipment #${s.shipment_id}`;
  if (s.transport_mode === "air") return `Assess air shipment #${s.shipment_id}`;
  return `Assess risk for shipment #${s.shipment_id}`;
}

export default function Dashboard() {
  const [selected, setSelected] = useState<Shipment | null>(null);
  const [assessment, setAssessment] = useState<AssessmentResponse | null>(null);
  const [assessError, setAssessError] = useState<any>(null);

  const { data: shipmentsData, isLoading: shipmentsLoading, error: shipmentsError, refetch: refetchShipments } = useQuery({
    queryKey: ["shipments"],
    queryFn: fetchShipments,
  });

  const mutation = useMutation({
    mutationFn: assessShipment,
    onSuccess: (data) => { setAssessment(data); setAssessError(null); },
    onError: (err) => { setAssessError(err); },
  });

  const handleAssess = useCallback((query: string) => {
    if (!selected) return;
    setAssessError(null);
    mutation.mutate({ query, shipment_id: selected.shipment_id, transport_mode: selected.transport_mode });
  }, [selected, mutation]);

  const handleNewAssessment = useCallback(() => {
    setAssessment(null);
    setAssessError(null);
    setSelected(null);
  }, []);

  const handleSelectFromTable = useCallback((s: Shipment) => {
    setSelected(s);
    setAssessment(null);
    setAssessError(null);
  }, []);

  const shipments = shipmentsData?.shipments ?? [];
  const heroMetrics = [
    { label: "Tracked shipments", value: shipments.length, icon: PackageCheck },
    { label: "Selected mode", value: selected?.transport_mode?.toUpperCase() ?? "—", icon: Route },
    { label: "Latest risk", value: assessment ? `${assessment.final_risk_score}` : "—", icon: AlertTriangle },
    { label: "Confidence", value: assessment?.score_confidence ?? "—", icon: ShieldCheck },
  ];

  return (
    <div className="flex flex-col h-screen bg-background">
      <TopBar onNewAssessment={handleNewAssessment} />

      <div className="flex flex-1 min-h-0">
        <aside className="w-72 border-r border-border bg-card flex-shrink-0 flex flex-col">
          {shipmentsLoading ? (
            <div className="flex items-center justify-center flex-1">
              <Loader2 className="h-6 w-6 animate-spin text-primary" />
            </div>
          ) : shipmentsError ? (
            <div className="p-4">
              <ErrorBanner error={shipmentsError} onRetry={() => refetchShipments()} />
            </div>
          ) : (
            <ShipmentSelector
              shipments={shipments}
              selected={selected}
              onSelect={handleSelectFromTable}
              onAssess={handleAssess}
              isAssessing={mutation.isPending}
            />
          )}
        </aside>

        <main className="flex-1 flex flex-col min-w-0">
          <div className="px-4 pt-4">
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
              {heroMetrics.map((item) => {
                const Icon = item.icon;
                return (
                  <div key={item.label} className="rounded-xl border border-border/70 bg-card px-4 py-3 shadow-sm">
                    <div className="flex items-center justify-between">
                      <div>
                        <p className="text-xs uppercase tracking-wide text-muted-foreground">{item.label}</p>
                        <p className="mt-2 text-2xl font-semibold text-foreground">{item.value}</p>
                      </div>
                      <div className="rounded-lg bg-primary/10 p-2 text-primary"><Icon className="h-5 w-5" /></div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
          {assessError && (
            <div className="px-4 pt-4">
              <ErrorBanner error={assessError} onRetry={() => selected && handleAssess(buildRetryQuery(selected))} />
            </div>
          )}

          <div className="flex flex-1 min-h-0">
            <div className="flex-1 p-4 min-w-0">
              <div className="rounded-lg border border-border overflow-hidden h-full bg-card">
                {mutation.isPending ? (
                  <div className="flex items-center justify-center h-full">
                    <div className="text-center">
                      <Loader2 className="h-8 w-8 animate-spin text-primary mx-auto mb-2" />
                      <p className="text-sm text-muted-foreground">Assessing shipment risk…</p>
                      <p className="text-xs text-muted-foreground mt-1">This may take several seconds</p>
                    </div>
                  </div>
                ) : (
                  <MapPanel assessment={assessment} selectedShipment={selected} />
                )}
              </div>
            </div>

            {assessment && (
              <aside className="w-64 border-l border-border bg-card flex-shrink-0 overflow-auto">
                <RiskGauge assessment={assessment} />
              </aside>
            )}
          </div>

          {assessment && (
            <div className="border-t border-border bg-card">
              <div className="grid grid-cols-3 divide-x divide-border max-h-72 overflow-auto">
                <SignalsPanel signals={assessment.signals_summary} mode={assessment.transport_mode} />
                <ExplanationPanel assessment={assessment} />
                <FreshnessPanel freshness={assessment.data_freshness} />
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
