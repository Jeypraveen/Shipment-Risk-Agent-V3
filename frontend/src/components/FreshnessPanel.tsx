import type { DataFreshness } from "@/types/shipment";
import { Database } from "lucide-react";

function freshnessClass(status: string) {
  switch (status) {
    case "live": return "freshness-live";
    case "cache": return "freshness-cache";
    case "mock": return "freshness-mock";
    case "ors": return "freshness-ors";
    case "error": return "freshness-error";
    default: return "freshness-unknown";
  }
}

export default function FreshnessPanel({ freshness }: { freshness: DataFreshness | undefined }) {
  if (!freshness || Object.keys(freshness).length === 0) {
    return <p className="text-muted-foreground text-sm p-4">No freshness data</p>;
  }

  return (
    <div className="p-4 space-y-2">
      <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
        <Database className="h-3.5 w-3.5" /> Data Sources
      </h3>
      <div className="space-y-1.5">
        {Object.entries(freshness).map(([key, status]) => (
          <div key={key} className="flex items-center justify-between bg-secondary rounded-md px-3 py-2">
            <span className="text-xs font-medium text-foreground capitalize">{key.replace(/_/g, " ")}</span>
            <span className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-full ${freshnessClass(status)}`}>
              {status}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
