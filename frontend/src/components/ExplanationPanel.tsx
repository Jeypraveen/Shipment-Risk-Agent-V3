import type { AssessmentResponse } from "@/types/shipment";
import { AlertCircle, ShieldCheck, Route, Anchor } from "lucide-react";

export default function ExplanationPanel({ assessment }: { assessment: AssessmentResponse }) {
  return (
    <div className="p-4 space-y-4">
      <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Intelligence</h3>

      {assessment.primary_issue && (
        <div className="bg-destructive/10 border border-destructive/20 rounded-lg p-3">
          <div className="flex items-center gap-2 mb-1">
            <AlertCircle className="h-4 w-4 text-destructive" />
            <span className="text-xs font-semibold uppercase text-destructive">Primary Issue</span>
          </div>
          <p className="text-sm text-foreground">{assessment.primary_issue}</p>
        </div>
      )}

      {assessment.root_cause && (
        <div>
          <div className="text-[10px] text-muted-foreground uppercase tracking-wide mb-1">Root Cause</div>
          <p className="text-sm text-foreground">{assessment.root_cause}</p>
        </div>
      )}

      {assessment.identified_risks && assessment.identified_risks.length > 0 && (
        <div>
          <div className="text-[10px] text-muted-foreground uppercase tracking-wide mb-1">Identified Risks</div>
          <ul className="space-y-1">
            {assessment.identified_risks.map((r, i) => (
              <li key={i} className="text-xs bg-secondary rounded px-2.5 py-1.5 text-foreground flex items-start gap-2">
                <AlertCircle className="h-3 w-3 mt-0.5 text-warning flex-shrink-0" />
                {r}
              </li>
            ))}
          </ul>
        </div>
      )}

      {assessment.proactive_mitigation_strategies && assessment.proactive_mitigation_strategies.length > 0 && (
        <div>
          <div className="text-[10px] text-muted-foreground uppercase tracking-wide mb-1">Mitigation Strategies</div>
          <ul className="space-y-1">
            {assessment.proactive_mitigation_strategies.map((s, i) => (
              <li key={i} className="text-xs bg-success/10 border border-success/20 rounded px-2.5 py-1.5 text-foreground flex items-start gap-2">
                <ShieldCheck className="h-3 w-3 mt-0.5 text-success flex-shrink-0" />
                {s}
              </li>
            ))}
          </ul>
        </div>
      )}

      {(assessment.alternative_port || assessment.alternate_route_note || assessment.route_distance_km || assessment.road_remaining_distance_km || assessment.sea_remaining_distance_nm || assessment.air_remaining_distance_km) && (
        <div className="bg-info/10 border border-info/20 rounded-lg p-3 space-y-1">
          <div className="flex items-center gap-2 mb-1">
            <Route className="h-4 w-4 text-info" />
            <span className="text-xs font-semibold uppercase text-info">Route / Alternatives</span>
          </div>
          {assessment.alternative_port && (
            <div className="text-xs text-foreground">
              <Anchor className="h-3 w-3 inline mr-1 text-info" />
              Alt Port: {assessment.alternative_port}
              {assessment.alternative_port_distance_nm != null && ` (${assessment.alternative_port_distance_nm} nm)`}
            </div>
          )}
          {assessment.transport_mode === "road" && assessment.road_remaining_distance_km != null && (
            <div className="text-xs text-foreground space-y-1">
              <div>Remaining Distance: {assessment.road_remaining_distance_km} km</div>
              {assessment.road_estimated_arrival_formatted && (
                <div>ETA: {assessment.road_estimated_arrival_formatted}</div>
              )}
              {assessment.road_delay_buffer_hours != null && assessment.road_delay_buffer_hours > 0 && (
                <div className="text-warning text-xs">+ {assessment.road_delay_buffer_hours}h delay (traffic/accidents)</div>
              )}
            </div>
          )}
          {assessment.transport_mode === "sea" && assessment.sea_remaining_distance_nm != null && (
            <div className="text-xs text-foreground space-y-1">
              <div>Remaining Distance: {assessment.sea_remaining_distance_nm} nm</div>
              {assessment.sea_estimated_arrival_formatted && (
                <div>ETA: {assessment.sea_estimated_arrival_formatted}</div>
              )}
              {assessment.sea_delay_buffer_hours != null && assessment.sea_delay_buffer_hours > 0 && (
                <div className="text-warning text-xs">+ {assessment.sea_delay_buffer_hours}h delay (port/blockade/weather)</div>
              )}
            </div>
          )}
          {assessment.transport_mode === "air" && assessment.air_remaining_distance_km != null && (
            <div className="text-xs text-foreground space-y-1">
              <div>Remaining Distance: {assessment.air_remaining_distance_km} km</div>
              {assessment.air_estimated_arrival_formatted && (
                <div>ETA: {assessment.air_estimated_arrival_formatted}</div>
              )}
              {assessment.air_delay_buffer_hours != null && assessment.air_delay_buffer_hours > 0 && (
                <div className="text-warning text-xs">+ {assessment.air_delay_buffer_hours}h delay (departure/arrival/congestion)</div>
              )}
            </div>
          )}
          {assessment.route_distance_km != null && !assessment.road_remaining_distance_km && !assessment.sea_remaining_distance_nm && !assessment.air_remaining_distance_km && (
            <div className="text-xs text-foreground">Route: {assessment.route_distance_km} km</div>
          )}
          {assessment.estimated_travel_time && !assessment.road_estimated_arrival_formatted && !assessment.sea_estimated_arrival_formatted && !assessment.air_estimated_arrival_formatted && (
            <div className="text-xs text-foreground">ETA: {assessment.estimated_travel_time}</div>
          )}
          {assessment.alternate_route_note && (
            <div className="text-xs text-foreground mt-1">{assessment.alternate_route_note}</div>
          )}
        </div>
      )}
    </div>
  );
}       