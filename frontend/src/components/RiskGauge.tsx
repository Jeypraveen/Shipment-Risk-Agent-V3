import type { AssessmentResponse } from "@/types/shipment";
import { Badge } from "@/components/ui/badge";
import { Clock, Cpu, Target, TrendingUp, TrendingDown } from "lucide-react";

function riskColor(level: string) {
  switch (level?.toUpperCase()) {
    case "LOW": return "text-success";
    case "MEDIUM": return "text-warning";
    case "HIGH": return "text-destructive";
    case "CRITICAL": return "text-critical";
    default: return "text-muted-foreground";
  }
}

function riskBg(level: string) {
  switch (level?.toUpperCase()) {
    case "LOW": return "bg-success/15 border-success/30";
    case "MEDIUM": return "bg-warning/15 border-warning/30";
    case "HIGH": return "bg-destructive/15 border-destructive/30";
    case "CRITICAL": return "bg-critical/15 border-critical/30";
    default: return "bg-muted border-border";
  }
}

export default function RiskGauge({ assessment }: { assessment: AssessmentResponse }) {
  const delta = assessment.final_risk_score - assessment.base_ml_score;

  return (
    <div className="p-4 space-y-4">
      {/* Score */}
      <div className={`rounded-lg border p-6 text-center ${riskBg(assessment.risk_level)}`}>
        <div className={`text-5xl font-black tabular-nums ${riskColor(assessment.risk_level)}`}>
          {assessment.final_risk_score}
        </div>
        <div className={`text-sm font-bold mt-1 uppercase tracking-wider ${riskColor(assessment.risk_level)}`}>
          {assessment.risk_level}
        </div>
      </div>

      {/* Meta */}
      <div className="grid grid-cols-2 gap-2 text-xs">
        <MetaCard icon={<Target className="h-3.5 w-3.5" />} label="Base ML" value={String(assessment.base_ml_score)} />
        <MetaCard
          icon={delta >= 0 ? <TrendingUp className="h-3.5 w-3.5" /> : <TrendingDown className="h-3.5 w-3.5" />}
          label="Adjustment"
          value={`${delta >= 0 ? "+" : ""}${delta}`}
        />
        <MetaCard icon={<Cpu className="h-3.5 w-3.5" />} label="Confidence" value={assessment.score_confidence} />
        <MetaCard icon={<Clock className="h-3.5 w-3.5" />} label="Latency" value={`${assessment.pipeline_latency_ms ?? "—"}ms`} />
      </div>

      {/* Badges */}
      <div className="flex flex-wrap gap-1.5 text-xs">
        <Badge variant="outline" className="capitalize">{assessment.transport_mode}</Badge>
        <Badge variant="outline">{assessment.shipment_id}</Badge>
        <Badge variant="outline">{new Date(assessment.timestamp).toLocaleTimeString()}</Badge>
      </div>
    </div>
  );
}

function MetaCard({ icon, label, value }: { icon: React.ReactNode; label: string; value: string }) {
  return (
    <div className="flex items-center gap-2 bg-secondary rounded-md px-3 py-2">
      <span className="text-muted-foreground">{icon}</span>
      <div>
        <div className="text-muted-foreground">{label}</div>
        <div className="font-semibold text-foreground">{value}</div>
      </div>
    </div>
  );
}
