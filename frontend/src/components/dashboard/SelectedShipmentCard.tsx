import type { Shipment } from "@/types/shipment";

interface SelectedShipmentCardProps {
  shipment: Shipment | null;
  onAssess?: () => void;
  onClear?: () => void;
  isAssessing?: boolean;
}

export default function SelectedShipmentCard({
  shipment,
  onAssess,
  onClear,
  isAssessing = false,
}: SelectedShipmentCardProps) {
  if (!shipment) {
    return (
      <div className="rounded-xl border border-border/70 bg-card px-5 py-4 shadow-sm">
        <h2 className="text-lg font-semibold text-foreground">Selected Shipment</h2>
        <p className="mt-2 text-sm text-muted-foreground">
          Go to the Shipments page, click a shipment, and it will open here in the dashboard.
        </p>
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-border/70 bg-card px-5 py-4 shadow-sm">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <h2 className="text-lg font-semibold text-foreground">Selected Shipment</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Shipment ID: <span className="font-medium text-foreground">{shipment.shipment_id}</span>
          </p>
        </div>

        <div className="flex gap-2">
          {onClear ? (
            <button
              type="button"
              onClick={onClear}
              className="rounded-md border border-border px-4 py-2 text-sm font-medium text-foreground"
            >
              Clear
            </button>
          ) : null}

          {onAssess ? (
            <button
              type="button"
              onClick={onAssess}
              disabled={isAssessing}
              className="rounded-md border border-border bg-primary px-4 py-2 text-sm font-medium text-primary-foreground disabled:opacity-60"
            >
              {isAssessing ? "Assessing..." : "Assess Risk"}
            </button>
          ) : null}
        </div>
      </div>

      <div className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
        <div>
          <div className="text-xs text-muted-foreground">Transport Mode</div>
          <div className="text-sm font-medium text-foreground">
            {shipment.transport_mode?.toUpperCase() || "—"}
          </div>
        </div>

        <div>
          <div className="text-xs text-muted-foreground">Cargo Type</div>
          <div className="text-sm font-medium text-foreground">{shipment.cargo_type || "—"}</div>
        </div>

        <div>
          <div className="text-xs text-muted-foreground">Carrier</div>
          <div className="text-sm font-medium text-foreground">{shipment.carrier_name || "—"}</div>
        </div>

        <div>
          <div className="text-xs text-muted-foreground">Transit Days</div>
          <div className="text-sm font-medium text-foreground">
            {shipment.historical_avg_transit_days ?? "—"}
          </div>
        </div>

        <div>
          <div className="text-xs text-muted-foreground">Origin</div>
          <div className="text-sm font-medium text-foreground">
            {shipment.origin_port || shipment.origin_airport || "—"}
          </div>
        </div>

        <div>
          <div className="text-xs text-muted-foreground">Destination</div>
          <div className="text-sm font-medium text-foreground">
            {shipment.destination_port || shipment.destination_airport || "—"}
          </div>
        </div>

        <div>
          <div className="text-xs text-muted-foreground">Route Delay P95</div>
          <div className="text-sm font-medium text-foreground">{shipment.route_delay_p95 ?? "—"}</div>
        </div>

        <div>
          <div className="text-xs text-muted-foreground">Carrier Reliability</div>
          <div className="text-sm font-medium text-foreground">
            {shipment.carrier_reliability_index ?? "—"}
          </div>
        </div>
      </div>
    </div>
  );
}
