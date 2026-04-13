import type { SignalsSummary } from "@/types/shipment";
import { Wind, Waves, CloudLightning, AlertTriangle, Truck, Plane, Anchor } from "lucide-react";

interface Props {
  signals: SignalsSummary | undefined;
  mode: string;
}

function SignalCard({ icon, label, value }: { icon: React.ReactNode; label: string; value: string | number | boolean | undefined | null }) {
  if (value == null) return null;
  const display = typeof value === "boolean" ? (value ? "Yes" : "No") : String(value);
  return (
    <div className="flex items-center gap-2.5 bg-secondary rounded-md px-3 py-2">
      <span className="text-muted-foreground">{icon}</span>
      <div className="min-w-0">
        <div className="text-[10px] text-muted-foreground uppercase tracking-wide">{label}</div>
        <div className="text-sm font-semibold text-foreground truncate">{display}</div>
      </div>
    </div>
  );
}

export default function SignalsPanel({ signals, mode }: Props) {
  if (!signals) return <p className="text-muted-foreground text-sm p-4">No signal data</p>;

  const icon = <Wind className="h-3.5 w-3.5" />;

  return (
    <div className="p-4 space-y-2">
      <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-2">Signals Summary</h3>
      <div className="grid grid-cols-2 gap-2">
        {mode === "sea" && (
          <>
            <SignalCard icon={<Wind className="h-3.5 w-3.5" />} label="Wind" value={signals.wind_kn != null ? `${signals.wind_kn} kn` : undefined} />
            <SignalCard icon={<Waves className="h-3.5 w-3.5" />} label="Wave" value={signals.wave_m != null ? `${signals.wave_m} m` : undefined} />
            <SignalCard icon={<CloudLightning className="h-3.5 w-3.5" />} label="Cyclone Cat" value={signals.cyclone_cat} />
            <SignalCard icon={icon} label="Cyclone Dist" value={signals.cyclone_km != null ? `${signals.cyclone_km} km` : undefined} />
            <SignalCard icon={<AlertTriangle className="h-3.5 w-3.5" />} label="Strikes" value={signals.strike_mentions} />
            <SignalCard icon={<Anchor className="h-3.5 w-3.5" />} label="At Anchor" value={signals.vessels_at_anchor} />
            {signals.war_risk_score != null && signals.war_risk_score > 0 && (
              <SignalCard icon={<AlertTriangle className="h-3.5 w-3.5 text-destructive" />} label="War Risk" value={`${Math.round(signals.war_risk_score * 100)}%`} />
            )}
            {signals.conflict_threat_level != null && signals.conflict_threat_level > 0 && (
              <SignalCard icon={<AlertTriangle className="h-3.5 w-3.5 text-warning" />} label="Conflict Threat" value={`${Math.round(signals.conflict_threat_level * 100)}%`} />
            )}
            {signals.piracy_threat_level != null && signals.piracy_threat_level > 0 && (
              <SignalCard icon={<AlertTriangle className="h-3.5 w-3.5" />} label="Piracy" value={`${Math.round(signals.piracy_threat_level * 100)}%`} />
            )}
          </>
        )}
        {mode === "road" && (
          <>
            <SignalCard icon={<Truck className="h-3.5 w-3.5" />} label="Congestion" value={signals.traffic_congestion != null ? `${Math.round(signals.traffic_congestion * 100)}%` : undefined} />
            <SignalCard icon={icon} label="Delay" value={signals.congestion_delay_h != null ? `${signals.congestion_delay_h}h` : undefined} />
            <SignalCard icon={<AlertTriangle className="h-3.5 w-3.5" />} label="Road Closure" value={signals.road_closure} />
            <SignalCard icon={icon} label="Accidents" value={signals.accident_mentions} />
            <SignalCard icon={icon} label="Fog" value={signals.fog_probability != null ? `${Math.round(signals.fog_probability * 100)}%` : undefined} />
            <SignalCard icon={icon} label="Ice Risk" value={signals.ice_risk} />
          </>
        )}
        {mode === "air" && (
          <>
            <SignalCard icon={<Plane className="h-3.5 w-3.5" />} label="Dep Delay" value={signals.departure_delay_min != null ? `${signals.departure_delay_min} min` : undefined} />
            <SignalCard icon={icon} label="Arr Delay" value={signals.arrival_delay_min != null ? `${signals.arrival_delay_min} min` : undefined} />
            <SignalCard icon={icon} label="Airport Cong." value={signals.airport_congestion != null ? `${Math.round(signals.airport_congestion * 100)}%` : undefined} />
            <SignalCard icon={icon} label="Turbulence" value={signals.turbulence_risk != null ? `${Math.round(signals.turbulence_risk * 100)}%` : undefined} />
            <SignalCard icon={<AlertTriangle className="h-3.5 w-3.5" />} label="Ground Stop" value={signals.ground_stop} />
            <SignalCard icon={<CloudLightning className="h-3.5 w-3.5" />} label="T-Storm" value={signals.thunderstorm} />
            <SignalCard icon={icon} label="Fog" value={signals.fog_probability != null ? `${Math.round(signals.fog_probability * 100)}%` : undefined} />
            <SignalCard icon={icon} label="Strikes" value={signals.strike_mentions} />
          </>
        )}
      </div>
      {signals.score_adjustments && signals.score_adjustments.length > 0 && (
        <div className="mt-3">
          <div className="text-[10px] text-muted-foreground uppercase tracking-wide mb-1">Score Adjustments ({signals.score_adjustments.length})</div>
          <ul className="space-y-1">
            {signals.score_adjustments.map((a, i) => (
              <li key={i} className="text-xs text-foreground bg-accent rounded px-2 py-1">{a}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
