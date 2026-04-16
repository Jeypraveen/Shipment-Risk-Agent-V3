import type { SignalsSummary } from "@/types/shipment";
import {
  Wind,
  Waves,
  CloudLightning,
  AlertTriangle,
  Truck,
  Plane,
  Anchor,
  Route,
  Phone,
} from "lucide-react";

interface Props {
  signals: SignalsSummary | undefined;
  mode: string;
}

function SignalCard({
  icon,
  label,
  value,
}: {
  icon: React.ReactNode;
  label: string;
  value: string | number | boolean | undefined | null;
}) {
  if (value == null) return null;
  const display = typeof value === "boolean" ? (value ? "Yes" : "No") : String(value);

  return (
    <div className="flex items-center gap-2.5 bg-secondary rounded-md px-3 py-2">
      <span className="text-muted-foreground">{icon}</span>
      <div className="min-w-0">
        <div className="text-[10px] text-muted-foreground uppercase tracking-wide">
          {label}
        </div>
        <div className="text-sm font-semibold text-foreground break-words">
          {display}
        </div>
      </div>
    </div>
  );
}

export default function SignalsPanel({ signals, mode }: Props) {
  if (!signals) {
    return <p className="text-muted-foreground text-sm p-4">No signal data</p>;
  }

  return (
    <div className="p-4 space-y-2">
      <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-2">
        Signals Summary
      </h3>

      <div className="grid grid-cols-2 gap-2">
        {mode === "sea" && (
          <>
            <SignalCard icon={<Wind className="h-3.5 w-3.5" />} label="Wind" value={signals.wind_kn != null ? `${signals.wind_kn} kn` : undefined} />
            <SignalCard icon={<Waves className="h-3.5 w-3.5" />} label="Wave" value={signals.wave_m != null ? `${signals.wave_m} m` : undefined} />
            <SignalCard icon={<CloudLightning className="h-3.5 w-3.5" />} label="Cyclone Cat" value={signals.cyclone_cat} />
            <SignalCard icon={<Wind className="h-3.5 w-3.5" />} label="Cyclone Dist" value={signals.cyclone_km != null ? `${signals.cyclone_km} km` : undefined} />
            <SignalCard icon={<AlertTriangle className="h-3.5 w-3.5" />} label="Strikes" value={signals.strike_mentions} />
            <SignalCard icon={<Anchor className="h-3.5 w-3.5" />} label="At Anchor" value={signals.vessels_at_anchor} />
          </>
        )}

        {mode === "road" && (
          <>
            <SignalCard
              icon={<Truck className="h-3.5 w-3.5" />}
              label="Congestion"
              value={
                signals.congestion_percent != null
                  ? `${signals.congestion_percent}%`
                  : signals.traffic_congestion != null
                  ? `${Math.round(signals.traffic_congestion * 100)}%`
                  : undefined
              }
            />
            <SignalCard
              icon={<Route className="h-3.5 w-3.5" />}
              label="Reroute Needed"
              value={signals.reroute_required}
            />
            <SignalCard
              icon={<AlertTriangle className="h-3.5 w-3.5" />}
              label="Incident Type"
              value={signals.incident_type || undefined}
            />
            <SignalCard
              icon={<Truck className="h-3.5 w-3.5" />}
              label="Nearby Agencies"
              value={signals.nearby_agency_count}
            />
            <SignalCard
              icon={<Wind className="h-3.5 w-3.5" />}
              label="Delay"
              value={signals.congestion_delay_h != null ? `${signals.congestion_delay_h}h` : undefined}
            />
            <SignalCard
              icon={<AlertTriangle className="h-3.5 w-3.5" />}
              label="Accidents"
              value={signals.accident_mentions}
            />

            {Array.isArray(signals.agency_contacts_summary)
              ? signals.agency_contacts_summary.slice(0, 3).map((line, idx) => (
                  <div
                    key={idx}
                    className="col-span-2 flex items-center gap-2.5 bg-secondary rounded-md px-3 py-2"
                  >
                    <span className="text-muted-foreground">
                      <Phone className="h-3.5 w-3.5" />
                    </span>
                    <div className="min-w-0">
                      <div className="text-[10px] text-muted-foreground uppercase tracking-wide">
                        Agency Contact {idx + 1}
                      </div>
                      <div className="text-sm font-semibold text-foreground break-words">
                        {line}
                      </div>
                    </div>
                  </div>
                ))
              : null}
          </>
        )}

        {mode === "air" && (
          <>
            <SignalCard icon={<Plane className="h-3.5 w-3.5" />} label="Dep Delay" value={signals.departure_delay_min != null ? `${signals.departure_delay_min} min` : undefined} />
            <SignalCard icon={<Plane className="h-3.5 w-3.5" />} label="Arr Delay" value={signals.arrival_delay_min != null ? `${signals.arrival_delay_min} min` : undefined} />
            <SignalCard icon={<Plane className="h-3.5 w-3.5" />} label="Airport Congestion" value={signals.airport_congestion != null ? `${Math.round(signals.airport_congestion * 100)}%` : undefined} />
            <SignalCard icon={<AlertTriangle className="h-3.5 w-3.5" />} label="Ground Stop" value={signals.ground_stop} />
            <SignalCard icon={<CloudLightning className="h-3.5 w-3.5" />} label="Thunderstorm" value={signals.thunderstorm} />
          </>
        )}
      </div>
    </div>
  );
}